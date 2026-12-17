"""Freefall PC release: the signed update manifest and the release folder (issue 35).

pc/release.ps1 runs this on Windows after it has signed FreefallPC.exe,
freefall-windows.exe and the MSI with signtool and verified them. The steps
that need no Windows API are here so they are tested on any OS
(pc/tests/test_updates.py). See pc/RELEASING.md.

    python scripts/ci/pc_release.py public-key --key-file KEY
    python scripts/ci/pc_release.py finish --dist dist --version X.Y.Z --key-file KEY --out dist/release [--publisher NAME]
    python scripts/ci/pc_release.py check DIR

KEY is the Ed25519 update signing key: a PEM file (`openssl genpkey -algorithm
ed25519`) or the base64 of the raw 32-byte private key. It must live outside
this repository; it is read once and never written anywhere. `finish` refuses
a key whose public half is not pinned in src/freefall/update_keys.json, so a
release can never be signed with a key the app does not trust.

`finish` refuses to produce a release when a shipped binary carries no
Authenticode signature (a presence check; signtool in pc/release.ps1 is the
real verification), when the versions disagree, when the installer is over
the app's bound, or when SHA256SUMS.txt would list a file twice.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import json
import re
import shutil
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "pc")]

from freefall import update  # noqa: E402
from freefall_pc.features import updates  # noqa: E402

_spec = importlib.util.spec_from_file_location("release_files", Path(__file__).with_name("release_files.py"))
release_files = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_files)

MSI = updates.INSTALLER
ZIP = "FreefallPC-Portable-x64.zip"
SUMS = "SHA256SUMS.txt"
STAGED = ("FreefallPC.exe", "freefall-windows.exe")  # in dist/FreefallPC, and inside the MSI and the zip
RELEASE = frozenset({MSI, ZIP, SUMS, update.MANIFEST_NAME, update.SIGNATURE_NAME})


class ReleaseError(Exception):
    pass


# ------------------------------------------------------------ signatures
def pe_signed(path: Path) -> bool:
    """True when a PE file carries an Authenticode signature block (the
    security data directory is not empty). Presence only: signtool verifies."""
    data = path.read_bytes()
    if len(data) < 0x40 or data[:2] != b"MZ":
        return False
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe : pe + 4] != b"PE\0\0":
        return False
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    dirs = opt + (112 if magic == 0x20B else 96 if magic == 0x10B else -1)
    if dirs < opt or len(data) < dirs + 5 * 8:
        return False
    offset, size = struct.unpack_from("<II", data, dirs + 4 * 8)
    return size > 0 and offset > 0 and offset + size <= len(data)


def msi_signed(path: Path) -> bool:
    """True when an MSI (an OLE compound file) has its DigitalSignature stream.
    Presence only: signtool verifies."""
    data = path.read_bytes()
    return data[:8] == bytes.fromhex("d0cf11e0a1b11ae1") and "\x05DigitalSignature".encode("utf-16-le") in data


# ------------------------------------------------------------------ keys
def load_private_key(path: Path):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    path = Path(path).resolve()
    if not path.is_file():
        raise ReleaseError(f"No update signing key at {path}.")
    if path.is_relative_to(ROOT):
        raise ReleaseError("The update signing key must be kept outside this repository.")
    raw = path.read_bytes()
    if b"PRIVATE KEY" in raw:
        key = serialization.load_pem_private_key(raw, password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ReleaseError("The update signing key is not an Ed25519 key.")
        return key
    try:
        seed = base64.b64decode(b"".join(raw.split()), validate=True)
    except ValueError:
        seed = b""
    if len(seed) != 32:
        raise ReleaseError("The update signing key is neither a PEM file nor the base64 of 32 bytes.")
    return Ed25519PrivateKey.from_private_bytes(seed)


def public_raw(key) -> bytes:
    from cryptography.hazmat.primitives import serialization

    raw = serialization.Encoding.Raw
    return key.public_key().public_bytes(raw, serialization.PublicFormat.Raw)


# -------------------------------------------------------------- versions
def installer_version() -> str:
    """The release number the MSI and the desktop's file properties take (pc/VERSION)."""
    m = re.fullmatch(r"\d+\.\d+\.\d+", (ROOT / "pc" / "VERSION").read_text(encoding="ascii").strip())
    return m.group(0) if m else ""


def app_version() -> str:
    m = re.search(r'const string AppVersion="(\d+\.\d+\.\d+)"', (ROOT / "pc" / "features" / "Updates.cs").read_text())
    return m.group(1) if m else ""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ---------------------------------------------------------------- finish
def manifest_bytes(version: str, msi: Path, publisher: str | None) -> bytes:
    size = msi.stat().st_size
    if not 0 < size <= updates.MAX_INSTALLER_BYTES:
        raise ReleaseError(f"{MSI} is {size} bytes; the app accepts at most {updates.MAX_INSTALLER_BYTES}.")
    doc = {
        "schema": 1,
        "version": version,
        "tag": f"v{version}",
        "published": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "notes_url": updates.notes_url(version),
        "assets": {"windows-x64": {"name": MSI, "sha256": sha256(msi), "size": size, "publisher": publisher}},
    }
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()


def finish(dist: Path, version: str, key_file: Path, out: Path, publisher: str | None = None) -> list[str]:
    """Build the release folder `out`. Returns its file names."""
    if not update.SEMVER.fullmatch(version):
        raise ReleaseError(f"{version!r} is not a version like 1.2.3.")
    found = {"requested": version, "freefall_pc updates.VERSION": updates.VERSION}
    found |= {"pc/VERSION": installer_version(), "pc/features/Updates.cs AppVersion": app_version()}
    if len(set(found.values())) != 1:
        raise ReleaseError("The versions disagree: " + ", ".join(f"{k} {v or '?'}" for k, v in found.items()))
    pinned = update.load_keys()
    if not pinned:
        raise ReleaseError("src/freefall/update_keys.json pins no key, so the app could not verify this release.")
    key = load_private_key(key_file)
    if public_raw(key) not in pinned:
        raise ReleaseError("This signing key is not pinned in src/freefall/update_keys.json.")
    unsigned = [n for n in STAGED if not pe_signed(dist / "FreefallPC" / n)]
    msi = dist / MSI
    if not msi.is_file() or not msi_signed(msi):
        unsigned.append(MSI)
    if unsigned:
        raise ReleaseError("Not signed, so no release: " + ", ".join(unsigned))
    if not (dist / ZIP).is_file():
        raise ReleaseError(f"{ZIP} is missing.")
    if publisher is not None and not 0 < len(publisher) <= 200:
        raise ReleaseError("The publisher name must be 1 to 200 characters.")

    manifest = manifest_bytes(version, msi, publisher)
    signature = base64.b64encode(key.sign(manifest)) + b"\n"
    update.verify_signature(manifest, signature, pinned)  # against the pinned keys, as the app will
    parsed = update.parse_manifest(manifest)
    if parsed.assets["windows-x64"].sha256 != sha256(msi):
        raise ReleaseError("The manifest does not match the installer.")

    if out.exists():
        if any(out.iterdir()):
            raise ReleaseError(f"{out} is not empty.")
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(msi, out / MSI)
    shutil.copyfile(dist / ZIP, out / ZIP)
    (out / update.MANIFEST_NAME).write_bytes(manifest)
    (out / update.SIGNATURE_NAME).write_bytes(signature)
    names = sorted(p.name for p in out.iterdir())
    (out / SUMS).write_text("".join(f"{sha256(out / n)}  {n}\n" for n in names), encoding="ascii", newline="\n")
    problems = check(out)
    if problems:
        raise ReleaseError("; ".join(problems))
    return sorted(p.name for p in out.iterdir())


def check(out: Path) -> list[str]:
    """The release folder holds exactly the release files, the MSI is signed,
    SHA256SUMS.txt lists every other file once with its SHA-256, and the
    manifest is signed by a pinned key and matches the MSI."""
    if not out.is_dir():
        return [f"{out} is not a folder"]
    names = {p.name for p in out.iterdir()}
    problems = [f"not a release file: {n}" for n in sorted(names - RELEASE)]
    problems += [f"missing: {n}" for n in sorted(RELEASE - names)]
    if problems:
        return problems
    if not msi_signed(out / MSI):
        problems.append(f"{MSI} is not signed")
    listed, dupes = release_files.read_sums((out / SUMS).read_text(encoding="ascii"), SUMS)
    problems += dupes
    for n in sorted((names - {SUMS}) | set(listed)):
        if n not in listed:
            problems.append(f"{SUMS} does not list {n}")
        elif n not in names or n == SUMS:
            problems.append(f"{SUMS} lists {n}, which is not a release file")
        elif listed[n] != sha256(out / n):
            problems.append(f"{SUMS} has the wrong SHA-256 for {n}")
    try:
        manifest = (out / update.MANIFEST_NAME).read_bytes()
        update.verify_signature(manifest, (out / update.SIGNATURE_NAME).read_bytes(), update.load_keys())
        asset = update.parse_manifest(manifest).assets.get("windows-x64")
        if asset is None or asset.name != MSI or asset.sha256 != sha256(out / MSI) or asset.size != (out / MSI).stat().st_size:
            problems.append(f"the manifest does not match {MSI}")
    except update.UpdateError as exc:
        problems.append(str(exc))
    return problems


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pc_release")
    sub = p.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("public-key", help="print the update_keys.json entry for a signing key")
    k.add_argument("--key-file", required=True, type=Path)
    k.add_argument("--id", default="pc-1")
    f = sub.add_parser("finish", help="sign the manifest and build the release folder")
    f.add_argument("--dist", required=True, type=Path)
    f.add_argument("--version", required=True)
    f.add_argument("--key-file", required=True, type=Path)
    f.add_argument("--out", required=True, type=Path)
    f.add_argument("--publisher")
    c = sub.add_parser("check", help="check a release folder")
    c.add_argument("dir", type=Path)
    a = p.parse_args(argv)
    try:
        if a.cmd == "public-key":
            pub = base64.b64encode(public_raw(load_private_key(a.key_file))).decode()
            print(json.dumps({"id": a.id, "ed25519": pub}))
            return 0
        if a.cmd == "finish":
            for name in finish(a.dist, a.version, a.key_file, a.out, a.publisher):
                print(name)
            print("release: ok")
            return 0
        problems = check(a.dir)
    except (ReleaseError, update.UpdateError) as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1
    for line in problems:
        print(f"::error::{line}", file=sys.stderr)
    print("release: ok" if not problems else "release: refused")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
