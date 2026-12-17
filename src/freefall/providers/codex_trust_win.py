"""Windows trust check for the Codex CLI (`chatgpt:` provider).

POSIX trusts a binary by owner and mode bits. Windows has neither: who may
replace `codex.exe` is decided by owners and access control lists. This module
decides, from the file's and its folders' security descriptors, whether
anyone other than SYSTEM, Administrators, TrustedInstaller or the signed-in
user can change what runs.

The decision is plain Python over the raw self-relative security descriptor
bytes, so it is the same code on every OS and is unit tested with made-up
descriptors. Only `read_descriptor` and `current_user_sid` call Windows
(advapi32 through ctypes, no extra dependency); everywhere else they raise.

Rules (fail closed: anything not understood refuses):

- The owner of the file, its folder and every folder above it must be trusted.
- A NULL DACL (everyone has full access) refuses.
- Inherit-only ACEs do not apply to the object itself and are skipped.
- Deny ACEs are not credited: an allow ACE counts even if a deny would mask it.
- Allow ACEs of every known kind (plain, object, callback) count as granting.
  An ACE type this module does not know refuses.
- The file and its own folder (a DLL added next to codex.exe would load
  first): no untrusted SID may write, append, add files or
  folders, delete, delete children, change extended attributes or attributes,
  change the ACL or owner, or hold GENERIC_ALL, GENERIC_WRITE or
  MAXIMUM_ALLOWED.
- Every folder above: no untrusted SID may delete it, delete its children,
  change its ACL or owner, or hold GENERIC_ALL, GENERIC_WRITE or
  MAXIMUM_ALLOWED. (Creating a new folder next to the path, as Authenticated
  Users may at C:\\, cannot replace anything on it.)

It never reads Codex's own files beyond their descriptors and never touches
its credentials.
"""

from __future__ import annotations

import os
import struct
from pathlib import Path, PureWindowsPath
from typing import Callable

SYSTEM = "S-1-5-18"
ADMINISTRATORS = "S-1-5-32-544"
TRUSTED_INSTALLER = "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"

# ACE types (winnt.h). Allow kinds count as granting; deny kinds are skipped.
ALLOW_TYPES = {0x0, 0x5, 0x9, 0xB}  # ALLOWED, ALLOWED_OBJECT, ALLOWED_CALLBACK, ALLOWED_CALLBACK_OBJECT
DENY_TYPES = {0x1, 0x6, 0xA, 0xC}  # DENIED, DENIED_OBJECT, DENIED_CALLBACK, DENIED_CALLBACK_OBJECT
OBJECT_TYPES = {0x5, 0x6, 0xB, 0xC}
INHERIT_ONLY = 0x08
SE_DACL_PRESENT = 0x0004
SE_SELF_RELATIVE = 0x8000

# Access mask bits.
FILE_WRITE_DATA = 0x0002  # ADD_FILE on a folder
FILE_APPEND_DATA = 0x0004  # ADD_SUBDIRECTORY on a folder
FILE_WRITE_EA = 0x0010
FILE_DELETE_CHILD = 0x0040
FILE_WRITE_ATTRIBUTES = 0x0100
DELETE = 0x00010000
WRITE_DAC = 0x00040000
WRITE_OWNER = 0x00080000
MAXIMUM_ALLOWED = 0x02000000
GENERIC_ALL = 0x10000000
GENERIC_WRITE = 0x40000000

TAKE_OVER = DELETE | WRITE_DAC | WRITE_OWNER | MAXIMUM_ALLOWED | GENERIC_ALL | GENERIC_WRITE
ANCESTOR_BAD = TAKE_OVER | FILE_DELETE_CHILD
DIRECT_BAD = (
    TAKE_OVER | FILE_WRITE_DATA | FILE_APPEND_DATA | FILE_WRITE_EA | FILE_DELETE_CHILD | FILE_WRITE_ATTRIBUTES
)


class DescriptorError(ValueError):
    """A security descriptor this module cannot read with certainty."""


def trusted_sids(user_sid: str) -> set[str]:
    return {SYSTEM, ADMINISTRATORS, TRUSTED_INSTALLER, user_sid}


def _sid(buf: bytes, offset: int) -> tuple[str, int]:
    """(string SID, its length in bytes) at `offset`."""
    if offset < 0 or offset + 8 > len(buf):
        raise DescriptorError("SID outside the descriptor")
    revision, count = buf[offset], buf[offset + 1]
    if revision != 1 or count > 15:
        raise DescriptorError("unknown SID format")
    size = 8 + 4 * count
    if offset + size > len(buf):
        raise DescriptorError("SID outside the descriptor")
    authority = int.from_bytes(buf[offset + 2 : offset + 8], "big")
    subs = struct.unpack_from(f"<{count}I", buf, offset + 8)
    return "S-1-" + str(authority) + "".join(f"-{s}" for s in subs), size


def parse(sd: bytes) -> tuple[str, list[tuple[int, int, int, str]] | None]:
    """(owner SID, DACL) from a self-relative security descriptor. The DACL is
    a list of (type, flags, mask, SID), or None for a NULL DACL."""
    if len(sd) < 20:
        raise DescriptorError("descriptor too short")
    revision, _sbz, control, owner_at, _group_at, _sacl_at, dacl_at = struct.unpack_from("<BBHIIII", sd, 0)
    if revision != 1 or not control & SE_SELF_RELATIVE:
        raise DescriptorError("not a self-relative descriptor")
    if not owner_at:
        raise DescriptorError("no owner")
    owner, _ = _sid(sd, owner_at)
    if not control & SE_DACL_PRESENT or not dacl_at:
        return owner, None
    if dacl_at + 8 > len(sd):
        raise DescriptorError("DACL outside the descriptor")
    acl_rev, _s1, acl_size, count, _s2 = struct.unpack_from("<BBHHH", sd, dacl_at)
    if acl_rev not in (2, 4) or dacl_at + acl_size > len(sd):
        raise DescriptorError("unknown DACL format")
    end = dacl_at + acl_size
    at = dacl_at + 8
    aces = []
    for _ in range(count):
        if at + 8 > end:
            raise DescriptorError("ACE outside the DACL")
        kind, flags, size = struct.unpack_from("<BBH", sd, at)
        if size < 8 or at + size > end:
            raise DescriptorError("ACE outside the DACL")
        (mask,) = struct.unpack_from("<I", sd, at + 4)
        if kind in OBJECT_TYPES:
            (obj_flags,) = struct.unpack_from("<I", sd, at + 8)
            sid_at = at + 12 + (16 if obj_flags & 1 else 0) + (16 if obj_flags & 2 else 0)
        elif kind in ALLOW_TYPES | DENY_TYPES:
            sid_at = at + 8
        else:
            raise DescriptorError(f"unknown ACE type {kind}")
        sid, sid_size = _sid(sd, sid_at)
        if sid_at + sid_size > at + size:
            raise DescriptorError("SID outside its ACE")
        aces.append((kind, flags, mask, sid))
        at += size
    return owner, aces


def descriptor_issue(sd: bytes, user_sid: str, bad: int) -> str | None:
    """Why this object is not trusted, or None. `bad` is the access an
    untrusted SID must not hold (DIRECT_BAD or ANCESTOR_BAD)."""
    try:
        owner, dacl = parse(sd)
    except DescriptorError as exc:
        return str(exc)
    trusted = trusted_sids(user_sid)
    if owner not in trusted:
        return "owned by another account"
    if dacl is None:
        return "anyone may change it"
    for kind, flags, mask, sid in dacl:
        if flags & INHERIT_ONLY or kind in DENY_TYPES:
            continue
        if sid not in trusted and mask & bad:
            return "another account may change it"
    return None


Reader = Callable[[str], bytes]


def path_issue(path: str | Path, read: Reader, user_sid: str) -> str | None:
    """Why `path` (a file or folder) is not trusted, or None: the object and
    its own folder with the direct rules (a file another account may add next
    to codex.exe, such as a DLL, would load first), then every folder above up
    to the drive root with the ancestor rules. Any read error refuses."""
    p = PureWindowsPath(str(path)) if os.name == "nt" else Path(str(path))
    parents = list(p.parents)
    chain = [(p, DIRECT_BAD)] + [(a, DIRECT_BAD if i == 0 else ANCESTOR_BAD) for i, a in enumerate(parents)]
    for item, bad in chain:
        try:
            sd = read(str(item))
        except Exception as exc:  # noqa: BLE001 - any failure to read refuses
            return f"could not read the permissions of {item} ({exc})"
        why = descriptor_issue(sd, user_sid, bad)
        if why:
            return f"{item}: {why}"
    return None


# ---------------------------------------------------------------- Windows only
# Compile-checked off Windows; the decision above is what the tests cover.
OWNER_SECURITY_INFORMATION = 0x1
DACL_SECURITY_INFORMATION = 0x4
TOKEN_QUERY = 0x0008
TOKEN_USER_CLASS = 1


def read_descriptor(path: str) -> bytes:
    """The self-relative owner and DACL descriptor of `path` (GetFileSecurityW)."""
    if os.name != "nt":
        raise OSError("Windows permissions are only readable on Windows")
    import ctypes
    from ctypes import wintypes

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    fn = advapi.GetFileSecurityW
    fn.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    fn.restype = wintypes.BOOL
    what = OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
    need = wintypes.DWORD(0)
    fn(path, what, None, 0, ctypes.byref(need))
    if not need.value or need.value > 1 << 20:
        raise OSError(ctypes.get_last_error(), "GetFileSecurityW failed")
    buf = ctypes.create_string_buffer(need.value)
    if not fn(path, what, buf, need.value, ctypes.byref(need)):
        raise OSError(ctypes.get_last_error(), "GetFileSecurityW failed")
    return buf.raw[: need.value]


def current_user_sid() -> str:
    """The string SID of the account this process runs as."""
    if os.name != "nt":
        raise OSError("Windows accounts are only readable on Windows")
    import ctypes
    from ctypes import wintypes

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi.OpenProcessToken.restype = wintypes.BOOL
    advapi.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi.GetTokenInformation.restype = wintypes.BOOL
    advapi.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    advapi.ConvertSidToStringSidW.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
        raise OSError(ctypes.get_last_error(), "OpenProcessToken failed")
    try:
        need = wintypes.DWORD(0)
        advapi.GetTokenInformation(token, TOKEN_USER_CLASS, None, 0, ctypes.byref(need))
        if not need.value or need.value > 1 << 16:
            raise OSError(ctypes.get_last_error(), "GetTokenInformation failed")
        buf = ctypes.create_string_buffer(need.value)
        if not advapi.GetTokenInformation(token, TOKEN_USER_CLASS, buf, need.value, ctypes.byref(need)):
            raise OSError(ctypes.get_last_error(), "GetTokenInformation failed")
        psid = ctypes.c_void_p.from_buffer(buf).value  # TOKEN_USER.User.Sid
        text = wintypes.LPWSTR()
        if not advapi.ConvertSidToStringSidW(psid, ctypes.byref(text)):
            raise OSError(ctypes.get_last_error(), "ConvertSidToStringSidW failed")
        try:
            return str(text.value)
        finally:
            kernel.LocalFree(ctypes.cast(text, ctypes.c_void_p))
    finally:
        kernel.CloseHandle(token)
