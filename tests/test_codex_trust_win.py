"""#19: the Windows trust check for the Codex CLI, with made-up security
descriptors (the decision is plain Python; only reading a real descriptor
needs Windows), plus the provider fixes that matter once Codex runs there."""

from __future__ import annotations

import asyncio
import struct
import sys
from pathlib import Path

import pytest

from freefall.providers import chatgpt
from freefall.providers import codex_trust_win as w
from freefall.providers.base import ProviderError

USER = "S-1-5-21-1111111111-2222222222-3333333333-1001"
OTHER = "S-1-5-21-1111111111-2222222222-3333333333-1002"
EVERYONE = "S-1-1-0"
AUTH_USERS = "S-1-5-11"
USERS = "S-1-5-32-545"
CREATOR_OWNER = "S-1-3-0"
FULL = 0x001F01FF
READ_EXECUTE = 0x001200A9


# ------------------------------------------------------------------ descriptor builder
def sid(text: str) -> bytes:
    parts = text.split("-")
    auth, subs = int(parts[2]), [int(x) for x in parts[3:]]
    return bytes([1, len(subs)]) + auth.to_bytes(6, "big") + struct.pack(f"<{len(subs)}I", *subs)


def ace(kind: int, mask: int, who: str, flags: int = 0, obj_flags: int | None = None) -> bytes:
    body = struct.pack("<I", mask)
    if obj_flags is not None:
        body += struct.pack("<I", obj_flags)
        body += b"\x11" * 16 * (bool(obj_flags & 1) + bool(obj_flags & 2))
    body += sid(who)
    return struct.pack("<BBH", kind, flags, 4 + len(body)) + body


def allow(mask: int, who: str, flags: int = 0) -> bytes:
    return ace(0, mask, who, flags)


def descriptor(owner: str, aces: list[bytes] | None, self_relative: bool = True) -> bytes:
    owner_b = sid(owner)
    control = (0x8000 if self_relative else 0) | (0x0004 if aces is not None else 0)
    head = 20
    if aces is None:
        return struct.pack("<BBHIIII", 1, 0, control, head, 0, 0, 0) + owner_b
    body = b"".join(aces)
    acl = struct.pack("<BBHHH", 2, 0, 8 + len(body), len(aces), 0) + body
    return struct.pack("<BBHIIII", 1, 0, control, head, 0, 0, head + len(owner_b)) + owner_b + acl


def profile(owner: str = USER) -> bytes:
    """What a folder under the user's profile normally carries."""
    return descriptor(owner, [allow(FULL, w.SYSTEM), allow(FULL, w.ADMINISTRATORS), allow(FULL, USER)])


def issue(sd: bytes, bad: int = w.DIRECT_BAD) -> str | None:
    return w.descriptor_issue(sd, USER, bad)


# ------------------------------------------------------------------ the decision
def test_a_user_or_admin_owned_binary_is_trusted():
    assert issue(profile()) is None
    assert issue(profile(w.ADMINISTRATORS)) is None
    program_files = descriptor(
        w.TRUSTED_INSTALLER,
        [
            allow(FULL, w.TRUSTED_INSTALLER),
            allow(FULL, w.SYSTEM),
            allow(FULL, w.ADMINISTRATORS),
            allow(READ_EXECUTE, USERS),
            allow(READ_EXECUTE, "S-1-15-2-1"),
            allow(0x10000000, CREATOR_OWNER, flags=w.INHERIT_ONLY | 0x3),  # inherit-only: not this object
        ],
    )
    assert issue(program_files) is None


def test_another_owner_is_refused():
    assert "owned by another account" in issue(profile(OTHER))


@pytest.mark.parametrize(
    "mask",
    [w.FILE_WRITE_DATA, w.FILE_APPEND_DATA, w.FILE_WRITE_EA, w.FILE_DELETE_CHILD, w.FILE_WRITE_ATTRIBUTES,
     w.DELETE, w.WRITE_DAC, w.WRITE_OWNER, w.GENERIC_ALL, w.GENERIC_WRITE, w.MAXIMUM_ALLOWED, FULL],
)
@pytest.mark.parametrize("who", [EVERYONE, AUTH_USERS, USERS, OTHER, CREATOR_OWNER])
def test_any_write_for_an_untrusted_account_is_refused(mask, who):
    sd = descriptor(USER, [allow(FULL, USER), allow(mask, who)])
    assert issue(sd) == "another account may change it"


def test_a_writable_untrusted_directory_is_refused_but_a_readable_one_is_not():
    writable = descriptor(USER, [allow(FULL, USER), allow(READ_EXECUTE | w.FILE_WRITE_DATA, AUTH_USERS)])
    assert issue(writable) is not None
    assert issue(descriptor(USER, [allow(FULL, USER), allow(READ_EXECUTE, EVERYONE)])) is None


def test_ancestors_may_let_others_add_folders_but_not_delete_or_take_over():
    drive_root = descriptor(w.SYSTEM, [allow(FULL, w.SYSTEM), allow(w.FILE_APPEND_DATA | READ_EXECUTE, AUTH_USERS)])
    assert issue(drive_root, w.ANCESTOR_BAD) is None
    assert issue(drive_root, w.DIRECT_BAD) is not None  # the binary's own folder: no
    for mask in (w.FILE_DELETE_CHILD, w.DELETE, w.WRITE_DAC, w.WRITE_OWNER, w.GENERIC_ALL, w.GENERIC_WRITE):
        sd = descriptor(w.SYSTEM, [allow(FULL, w.SYSTEM), allow(mask, AUTH_USERS)])
        assert issue(sd, w.ANCESTOR_BAD) is not None, hex(mask)


def test_inherit_only_entries_do_not_apply_but_inherited_ones_do():
    sd = descriptor(USER, [allow(FULL, USER), allow(FULL, EVERYONE, flags=w.INHERIT_ONLY | 0x3)])
    assert issue(sd) is None
    inherited = descriptor(USER, [allow(FULL, USER), allow(FULL, EVERYONE, flags=0x10)])
    assert issue(inherited) is not None


def test_a_deny_entry_is_not_credited():
    sd = descriptor(USER, [ace(1, w.FILE_WRITE_DATA, EVERYONE), allow(FULL, USER), allow(w.FILE_WRITE_DATA, EVERYONE)])
    assert issue(sd) is not None
    only_deny = descriptor(USER, [ace(1, FULL, EVERYONE), allow(FULL, USER)])
    assert issue(only_deny) is None


@pytest.mark.parametrize("obj_flags", [0, 1, 2, 3])
def test_object_and_callback_allow_entries_count(obj_flags):
    for kind in (0x5, 0xB):
        sd = descriptor(USER, [allow(FULL, USER), ace(kind, w.FILE_WRITE_DATA, EVERYONE, obj_flags=obj_flags)])
        assert issue(sd) == "another account may change it"
        fine = descriptor(USER, [allow(FULL, USER), ace(kind, READ_EXECUTE, EVERYONE, obj_flags=obj_flags)])
        assert issue(fine) is None
    sd = descriptor(USER, [allow(FULL, USER), ace(0x9, w.GENERIC_WRITE, USERS)])
    assert issue(sd) == "another account may change it"


@pytest.mark.parametrize("kind", [0x2, 0x3, 0x4, 0x7, 0x8, 0xD, 0x11, 0x12, 0x13, 0x14, 0xFF])
def test_unknown_entry_types_are_refused(kind):
    raw = struct.pack("<BBH", kind, 0, 8 + 12) + struct.pack("<I", 0) + sid(w.SYSTEM)
    assert "unknown ACE type" in issue(descriptor(USER, [allow(FULL, USER), raw]))


def test_null_dacl_malformed_and_truncated_descriptors_are_refused():
    assert issue(descriptor(USER, None)) == "anyone may change it"
    assert issue(descriptor(USER, [allow(FULL, USER)], self_relative=False)) is not None
    good = profile()
    for cut in (0, 10, 19, 25, len(good) - 1):
        assert issue(good[:cut]) is not None, cut
    first_ace = 20 + len(sid(USER)) + 8
    bad_size = bytearray(good)
    bad_size[first_ace + 2 : first_ace + 4] = b"\xff\xff"  # an ACE size past the ACL's end
    assert issue(bytes(bad_size)) is not None


def test_an_empty_dacl_gives_nobody_else_access():
    assert issue(descriptor(USER, [])) is None


def test_the_whole_path_is_checked_up_to_the_root(tmp_path):
    exe = Path("/c/Users/me/AppData/Local/OpenAI/Codex/bin/codex.exe")
    sds = {str(p): profile() for p in [exe, *exe.parents]}
    read = sds.__getitem__
    assert w.path_issue(exe, read, USER) is None
    users = str(Path("/c/Users"))  # as this OS writes it: the keys above are str(Path)
    sds[users] = descriptor(w.SYSTEM, [allow(FULL, w.SYSTEM), allow(w.FILE_DELETE_CHILD, USERS)])
    assert users in w.path_issue(exe, read, USER)
    sds[users] = profile(w.SYSTEM)
    sds[str(exe.parent)] = descriptor(USER, [allow(FULL, USER), allow(w.FILE_WRITE_DATA, AUTH_USERS)])
    assert w.path_issue(exe, read, USER) is not None  # a DLL next to codex.exe would load first
    sds[str(exe.parent)] = profile()
    sds[str(exe.parent.parent)] = descriptor(USER, [allow(FULL, USER), allow(w.FILE_APPEND_DATA, AUTH_USERS)])
    assert w.path_issue(exe, read, USER) is None  # further up, adding a folder replaces nothing
    del sds[str(exe.parent)]  # unreadable: refuse
    assert "could not read" in w.path_issue(exe, read, USER)


def test_reading_real_permissions_needs_windows():
    if sys.platform == "win32":
        pytest.skip("covered by the Windows build")
    with pytest.raises(OSError):
        w.read_descriptor(__file__)
    with pytest.raises(OSError):
        w.current_user_sid()


# ------------------------------------------------------------------ finding codex.exe
@pytest.fixture
def windows(tmp_path, monkeypatch):
    """Run chatgpt.py's Windows branch here, with every path's descriptor
    made up (trusted unless a test changes it)."""
    sds: dict[str, bytes] = {}

    def read(path):
        return sds.get(path, profile())

    monkeypatch.setattr(chatgpt, "_WINDOWS", True)
    monkeypatch.setattr(chatgpt, "_win_read", read)
    monkeypatch.setattr(chatgpt, "_win_user", lambda: USER)
    home = tmp_path / "home"
    real = chatgpt._candidate_dirs
    monkeypatch.setattr(chatgpt, "_candidate_dirs", lambda h: [d for d in real(h) if d.startswith(str(home))])
    return home, sds


def put(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ")
    return path


def test_the_standalone_install_is_found(windows):
    home, _ = windows
    exe = put(home / "AppData/Local/OpenAI/Codex/bin/codex.exe")
    assert chatgpt.find_codex(env={"PATH": ""}, home=home) == str(exe)
    assert chatgpt.ownership_issue() is None


def test_the_native_binary_inside_an_npm_install_is_found_never_the_cmd_wrapper(windows):
    home, _ = windows
    put(home / "AppData/Roaming/npm/codex.cmd")
    assert chatgpt.find_codex(env={"PATH": str(home / "AppData/Roaming/npm")}, home=home) is None
    exe = put(home / "AppData/Roaming/npm/node_modules/@openai/codex/vendor/x86_64-pc-windows-msvc/codex/codex.exe")
    assert chatgpt.find_codex(env={"PATH": ""}, home=home) == str(exe)


def test_a_binary_others_can_replace_is_refused(windows):
    home, sds = windows
    exe = put(home / "AppData/Local/OpenAI/Codex/bin/codex.exe")
    sds[str(exe.parent)] = descriptor(USER, [allow(FULL, USER), allow(w.FILE_WRITE_DATA, USERS)])
    assert chatgpt.find_codex(env={"PATH": ""}, home=home) is None
    del sds[str(exe.parent)]
    sds[str(exe)] = descriptor(OTHER, [allow(FULL, OTHER)])
    assert chatgpt.find_codex(env={"PATH": ""}, home=home) is None


def test_path_entries_must_be_trusted_and_cannot_be_the_current_folder(windows, tmp_path, monkeypatch):
    home, sds = windows
    shared = put(tmp_path / "shared/codex.exe").parent
    sds[str(shared)] = descriptor(USER, [allow(FULL, USER), allow(FULL, EVERYONE)])
    assert chatgpt.find_codex(env={"PATH": str(shared)}, home=home) is None
    own = put(tmp_path / "tools/codex.exe")
    monkeypatch.chdir(own.parent)
    assert chatgpt.find_codex(env={"PATH": str(own.parent)}, home=home) is None
    monkeypatch.chdir(tmp_path)
    assert chatgpt.find_codex(env={"PATH": str(own.parent)}, home=home) == str(own)


def test_an_explicit_path_must_be_an_absolute_trusted_exe(windows, tmp_path):
    home, _ = windows
    cmd = put(tmp_path / "x/codex.cmd")
    exe = put(tmp_path / "x/codex.exe")

    class Cfg:
        codex_bin = str(cmd)

    assert chatgpt.find_codex(Cfg(), env={}, home=home) is None
    Cfg.codex_bin = "codex.exe"
    assert chatgpt.find_codex(Cfg(), env={}, home=home) is None
    Cfg.codex_bin = str(exe)
    assert chatgpt.find_codex(Cfg(), env={}, home=home) == str(exe)


def test_an_unreadable_account_fails_closed(windows):
    home, _ = windows
    put(home / "AppData/Local/OpenAI/Codex/bin/codex.exe")

    def no_account():
        raise OSError("no token")

    chatgpt._win_user = no_account  # monkeypatch restores it
    assert chatgpt.ownership_issue()
    assert chatgpt.find_codex(env={"PATH": ""}, home=home) is None


def test_codex_gets_what_windows_needs_and_no_keys(windows):
    home, _ = windows
    exe = put(home / "AppData/Local/OpenAI/Codex/bin/codex.exe")
    env = {
        "SYSTEMROOT": "C:\\Windows",
        "USERPROFILE": "C:\\Users\\me",
        "LOCALAPPDATA": "C:\\Users\\me\\AppData\\Local",
        "APPDATA": "C:\\Users\\me\\AppData\\Roaming",
        "TEMP": "C:\\Temp",
        "OPENAI_API_KEY": "sk-secret",
        "ANTHROPIC_API_KEY": "sk-ant",
        "FREEFALL_PC_TASK": "x",
        "COMSPEC": "C:\\Windows\\system32\\cmd.exe",
        "PATHEXT": ".COM;.EXE;.BAT;.CMD",
    }
    out = chatgpt.child_env(str(exe), env, home)
    assert {"SYSTEMROOT", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP"} <= set(out)
    assert not {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "FREEFALL_PC_TASK", "COMSPEC", "PATHEXT"} & set(out)
    assert str(exe.parent) in out["PATH"]


# ------------------------------------------------------------------ provider fixes
def test_status_output_is_read_as_utf8_with_replacement():
    if sys.platform == "win32":
        pytest.skip("POSIX interpreter path")
    r = chatgpt._run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'Logged in \\xff\\x81 ok')"])
    assert r is not None and r.returncode == 0
    assert "\ufffd" in r.stdout and r.stdout.endswith("ok")


def test_an_over_long_line_is_dropped_never_cut():
    long_type = 'type "' + "a" * chatgpt.MAX_LINE_CHARS + '"'
    assert chatgpt.split_lines({"lines": [long_type, "press enter"]}) == ["press enter"]


class Stuck(chatgpt.Transport):
    def __init__(self, fail=False):
        self.fail = fail

    async def send(self, msg):
        if self.fail:
            raise ProviderError("the Codex CLI closed its input")
        await asyncio.sleep(3600)

    async def recv(self):
        await asyncio.sleep(3600)

    async def close(self):
        pass


@pytest.mark.parametrize("fail", [False, True])
def test_one_deadline_covers_the_write_and_nothing_is_left_pending(fail):
    async def go():
        client = chatgpt.CodexClient(Stuck(fail))
        with pytest.raises(ProviderError):
            await client.request("thread/start", {}, timeout=0.05)
        assert client._pending == {}
        task = asyncio.ensure_future(client.request("turn/start", {}, timeout=30))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises((asyncio.CancelledError, ProviderError)):
            await task
        assert client._pending == {}

    asyncio.run(go())


class Scripted(chatgpt.Transport):
    """A Codex app-server that answers the start-up calls, then plays `turn`."""

    def __init__(self, turn):
        self.turn = turn
        self.inbox: asyncio.Queue = asyncio.Queue()

    async def send(self, msg):
        rid, method = msg.get("id"), msg.get("method")
        if rid is None or method is None:
            return
        result = {
            "initialize": {},
            "account/read": {"account": {"type": "chatgpt"}},
            "mcpServerStatus/list": {"data": [], "nextCursor": None},
            "thread/start": {"thread": {"id": "t1"}},
            "turn/start": {"turn": {"id": "u1"}},
        }.get(method, {})
        await self.inbox.put({"id": rid, "result": result})
        if method == "turn/start":
            for m in self.turn:
                await self.inbox.put({**m, "params": {"threadId": "t1", "turnId": "u1", **m.get("params", {})}})

    async def recv(self):
        return await self.inbox.get()

    async def close(self):
        pass


@pytest.mark.parametrize("status", ["interrupted", None, "inProgress"])
def test_only_a_completed_turn_releases_its_chat_text(status):
    turn = [
        {"method": "item/agentMessage/delta", "params": {"delta": "press cmd+q"}},
        {"method": "turn/completed", "params": {"turn": {"status": status}}},
    ]
    p = chatgpt.ChatGPTProvider(argv=["codex-test", status or "none"], transport_factory=lambda a, c: Scripted(turn))

    async def go():
        got = []
        try:
            with pytest.raises(ProviderError, match="ended as"):
                async for chunk in p.stream([chatgpt.Message("user", "x")]):
                    got.append(chunk)
        finally:
            await chatgpt.close_all()
        return got

    assert asyncio.run(go()) == []


def test_a_completed_turn_still_releases_its_chat_text():
    turn = [
        {"method": "item/agentMessage/delta", "params": {"delta": "wait 1"}},
        {"method": "turn/completed", "params": {"turn": {"status": "completed"}}},
    ]
    p = chatgpt.ChatGPTProvider(argv=["codex-test", "ok"], transport_factory=lambda a, c: Scripted(turn))

    async def go():
        try:
            return "".join([str(c) async for c in p.stream([chatgpt.Message("user", "x")])])
        finally:
            await chatgpt.close_all()

    assert asyncio.run(go()).strip() == "wait 1"
