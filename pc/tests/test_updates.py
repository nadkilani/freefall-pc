"""Check for updates (issue 35), offline, against a mock release feed on loopback.

Only a release whose manifest is signed by a pinned key, strictly newer than
this build, no larger than the bound, with an installer whose SHA-256 matches
and served from the feed's own hosts, is offered or kept. With no pinned key
the check says updates are not set up and makes no request at all."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts" / "ci"))

from fake_github import FakeGitHub, keygen, keys_json, manifest_for, sign, write_release  # noqa: E402
from freefall import update  # noqa: E402
from freefall_pc.features import updates  # noqa: E402

MSI = b"signed msi bytes " * 4096
WIN = {"windows-x64": MSI}
NAME = updates.INSTALLER


@pytest.fixture
def key(tmp_path):
    priv, pub = keygen()
    keys = tmp_path / "keys.json"
    keys.write_text(keys_json(pub))
    return priv, keys


@pytest.fixture
def feed_dir(tmp_path):
    d = tmp_path / "feed"
    d.mkdir()
    return d


@pytest.fixture
def gh(feed_dir):
    with FakeGitHub(feed_dir) as fake:
        yield fake


def feed(gh, keys):
    return update.Feed.loopback(gh.base, keys_file=keys)


def manifest(version, size=None, sha=None, name=NAME) -> dict:
    m = manifest_for(version, WIN)
    a = m["assets"]["windows-x64"]
    a["name"] = name
    if size is not None:
        a["size"] = size
    if sha is not None:
        a["sha256"] = sha
    return m


def publish(feed_dir, version, priv, m=None, raw=None, signature=None, files=None):
    """A release with the installer under the PC's name and a signed manifest."""
    raw = raw if raw is not None else (json.dumps(m or manifest(version)) + "\n").encode()
    d = write_release(feed_dir, version, {}, priv, manifest=raw, signature=signature)
    (d / NAME).write_bytes(MSI if files is None else files)
    listing = feed_dir / "releases.json"
    rows = json.loads(listing.read_text())
    rows[0]["assets"] = [{"name": p.name} for p in sorted(d.iterdir())]
    listing.write_text(json.dumps(rows))
    return d


def empty(tmp_path, name="dl"):
    d = tmp_path / name
    d.mkdir()
    return d


# ------------------------------------------------------ only the valid one
def test_valid_release_is_offered_and_downloaded(gh, feed_dir, key, tmp_path):
    priv, keys = key
    publish(feed_dir, "9.9.0", priv)
    out = updates.check(feed(gh, keys))
    assert out == {
        "status": "available",
        "current": updates.VERSION,
        "version": "9.9.0",
        "notes_url": "https://github.com/nadkilani/jump-master/releases/tag/v9.9.0",
        "size": len(MSI),
    }
    dl = empty(tmp_path)
    got = updates.download(dl, feed(gh, keys))
    assert got["status"] == "downloaded" and got["version"] == "9.9.0"
    assert Path(got["path"]) == dl / NAME and Path(got["path"]).read_bytes() == MSI
    assert got["sha256"] == hashlib.sha256(MSI).hexdigest() and got["size"] == len(MSI)
    assert sorted(p.name for p in dl.iterdir()) == [NAME]


def tampered(feed_dir, priv, tmp_path):
    good = (json.dumps(manifest("9.9.0")) + "\n").encode()
    publish(feed_dir, "9.9.0", priv, raw=good.replace(b'"size": ', b'"size":  '), signature=sign(priv, good))


def wrong_key(feed_dir, priv, tmp_path):
    publish(feed_dir, "9.9.0", keygen()[0])


def unsigned(feed_dir, priv, tmp_path):
    d = publish(feed_dir, "9.9.0", priv)
    (d / update.SIGNATURE_NAME).write_bytes(b"\n")


def downgrade_under_newer_tag(feed_dir, priv, tmp_path):
    publish(feed_dir, "9.9.0", priv, raw=(json.dumps(manifest("0.2.0")) + "\n").encode())


def oversized(feed_dir, priv, tmp_path):
    publish(feed_dir, "9.9.0", priv, m=manifest("9.9.0", size=updates.MAX_INSTALLER_BYTES + 1))


def duplicate_entry(feed_dir, priv, tmp_path):
    text = json.dumps(manifest("9.9.0"))
    publish(feed_dir, "9.9.0", priv, raw=(text[:-1] + ', "assets": {}}\n').encode())


def duplicate_asset_field(feed_dir, priv, tmp_path):
    a = manifest("9.9.0")["assets"]["windows-x64"]
    evil = hashlib.sha256(b"other").hexdigest()
    text = json.dumps(manifest("9.9.0")).replace(f'"sha256": "{a["sha256"]}"', f'"sha256": "{a["sha256"]}", "sha256": "{evil}"')
    publish(feed_dir, "9.9.0", priv, raw=text.encode())


def not_an_msi(feed_dir, priv, tmp_path):
    publish(feed_dir, "9.9.0", priv, m=manifest("9.9.0", name="JumpMaster-Setup-x64.exe"))


@pytest.mark.parametrize(
    "make, words",
    [
        (tampered, "not signed"),
        (wrong_key, "not signed"),
        (unsigned, "signature is not readable"),
        (downgrade_under_newer_tag, "v0.2.0, not v9.9.0"),
        (oversized, "larger than allowed"),
        (duplicate_entry, "given twice"),
        (duplicate_asset_field, "given twice"),
        (not_an_msi, "not JumpMaster-Setup-x64.msi"),
    ],
)
def test_bad_release_is_refused_and_nothing_downloaded(gh, feed_dir, key, tmp_path, make, words):
    priv, keys = key
    make(feed_dir, priv, tmp_path)
    out = updates.check(feed(gh, keys))
    assert out["status"] == "error" and words in out["error"], out
    dl = empty(tmp_path)
    got = updates.download(dl, feed(gh, keys))
    assert got["status"] == "error" and words in got["error"], got
    assert list(dl.iterdir()) == []
    assert not any(path.endswith((NAME, ".exe")) for _, path, _, _ in gh.requests)


@pytest.mark.parametrize("version", [updates.VERSION, "0.2.9", "0.1.0"])
def test_equal_or_older_release_is_not_offered(gh, feed_dir, key, tmp_path, version):
    priv, keys = key
    publish(feed_dir, version, priv)
    assert updates.check(feed(gh, keys)) == {"status": "up_to_date", "current": updates.VERSION}
    got = updates.download(empty(tmp_path), feed(gh, keys))
    assert got["status"] == "error" and "up to date" in got["error"]
    assert len(gh.requests) == 2  # the releases list each time; no manifest, no installer


def test_hash_mismatch_is_refused_and_deleted(gh, feed_dir, key, tmp_path):
    priv, keys = key
    publish(feed_dir, "9.9.0", priv, files=MSI[:-1] + b"X")  # same size, other bytes
    assert updates.check(feed(gh, keys))["status"] == "available"  # the check alone does not fetch the installer
    dl = empty(tmp_path)
    got = updates.download(dl, feed(gh, keys))
    assert got["status"] == "error" and "SHA-256" in got["error"]
    assert list(dl.iterdir()) == []


def test_installer_larger_than_its_manifest_is_cut_off(gh, feed_dir, key, tmp_path):
    priv, keys = key
    publish(feed_dir, "9.9.0", priv, files=MSI + b"more")
    dl = empty(tmp_path)
    got = updates.download(dl, feed(gh, keys))
    assert got["status"] == "error" and "larger than the signed manifest" in got["error"]
    assert list(dl.iterdir()) == []


def test_redirect_to_a_foreign_host_is_refused(gh, feed_dir, key, tmp_path):
    priv, keys = key
    publish(feed_dir, "9.9.0", priv)
    gh.redirects[NAME] = "https://downloads.example.com/" + NAME
    dl = empty(tmp_path)
    got = updates.download(dl, feed(gh, keys))
    assert got["status"] == "error" and "Refused a download from https://downloads.example.com" in got["error"]
    assert list(dl.iterdir()) == []


def test_redirect_of_the_manifest_to_a_foreign_host_is_refused(gh, feed_dir, key):
    priv, keys = key
    publish(feed_dir, "9.9.0", priv)
    gh.redirects[update.MANIFEST_NAME] = "http://127.0.0.2:9/" + update.MANIFEST_NAME
    out = updates.check(feed(gh, keys))
    assert out["status"] == "error" and "Refused" in out["error"]


def test_real_feed_follows_redirects_only_to_github_hosts():
    f = update.Feed()
    for ok in ("https://github.com/x", "https://release-assets.githubusercontent.com/x",
               "https://objects.githubusercontent.com/x", "https://api.github.com/x"):
        f.check_url(ok)
    for bad in ("https://example.com/x", "http://github.com/x", "https://github.com.example.com/x",
                "https://raw.githubusercontent.com/x", "https://github.com:8443/x"):
        with pytest.raises(update.UpdateError):
            f.check_url(bad)


# ------------------------------------------------------------ fail closed
def test_no_pinned_key_means_not_set_up_and_no_request(gh, feed_dir, key, tmp_path):
    priv, _ = key
    publish(feed_dir, "9.9.0", priv)
    none = tmp_path / "none.json"
    none.write_text('{"schema": 1, "keys": []}')
    assert updates.check(feed(gh, none)) == {"status": "not_set_up", "current": updates.VERSION}
    dl = empty(tmp_path)
    assert updates.download(dl, feed(gh, none)) == {"status": "not_set_up", "current": updates.VERSION}
    assert gh.requests == [] and list(dl.iterdir()) == []


def test_this_build_pins_no_key_yet_so_the_real_check_is_closed(monkeypatch):
    """The owner has no update key yet: the shipped check says so and never connects."""
    calls = []
    monkeypatch.setattr(update.http.client.HTTPSConnection, "connect", lambda self: calls.append(self.host))
    monkeypatch.setattr(update.http.client.HTTPConnection, "connect", lambda self: calls.append(self.host))
    if update.load_keys():
        pytest.skip("a key is pinned now; the loopback tests cover the open path")
    assert updates.check() == {"status": "not_set_up", "current": updates.VERSION}
    assert calls == []


def test_command_line_takes_no_feed_key_or_version(tmp_path):
    """The app's entry point, run as the app runs it. Arguments and the environment
    that once could move the feed or the keys change nothing."""
    env = {"PATH": "/usr/bin:/bin", "FREEFALL_UPDATE_TEST_FEED": "http://127.0.0.1:9",
           "FREEFALL_UPDATE_TEST_KEYS": str(tmp_path / "k.json"), "PYTHONPATH": str(ROOT / "src")}
    (tmp_path / "k.json").write_text(keys_json(keygen()[1]))
    run = subprocess.run([sys.executable, "-B", "-m", "freefall_pc.features.updates", "check"],
                         cwd=ROOT / "pc", env=env, capture_output=True, text=True, timeout=60)
    if update.load_keys():
        pytest.skip("a key is pinned now")
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout) == {"current": updates.VERSION, "status": "not_set_up"}
    run = subprocess.run([sys.executable, "-B", "-m", "freefall_pc.features.updates", "keys"],
                         cwd=ROOT / "pc", env=env, capture_output=True, text=True, timeout=60)
    assert json.loads(run.stdout)["keys"] == 0
    for extra in (["check", "--feed", "x"], ["check", "--current", "0.0.1"], ["download"]):
        run = subprocess.run([sys.executable, "-B", "-m", "freefall_pc.features.updates", *extra],
                             cwd=ROOT / "pc", env=env, capture_output=True, text=True, timeout=60)
        assert run.returncode == 2 and run.stdout == ""


def test_download_needs_an_empty_folder_of_its_own(gh, feed_dir, key, tmp_path):
    priv, keys = key
    publish(feed_dir, "9.9.0", priv)
    used = empty(tmp_path, "used")
    (used / "other").write_text("x")
    for to in (used, tmp_path / "missing", Path("relative")):
        got = updates.download(to, feed(gh, keys))
        assert got["status"] == "error" and "empty folder" in got["error"]
    link = tmp_path / "link"
    target = empty(tmp_path, "target")
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        if sys.platform != "win32" or getattr(exc, "winerror", None) != 1314:
            raise
    else:
        assert updates.download(link, feed(gh, keys))["status"] == "error"
    if sys.platform == "win32":
        import _winapi
        junction = tmp_path / "junction"
        _winapi.CreateJunction(str(target), str(junction))
        try:
            assert updates.download(junction, feed(gh, keys))["status"] == "error"
        finally:
            junction.rmdir()
    assert gh.requests == []


# ------------------------------------------------------- what a check sends
def test_a_check_sends_only_the_feed_requests(gh, feed_dir, key, tmp_path, monkeypatch):
    priv, keys = key
    publish(feed_dir, "9.9.0", priv)
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_never_sent")
    updates.check(feed(gh, keys))
    paths = [p for _, p, _, _ in gh.requests]
    repo = update.FEED_REPO
    assert paths == [
        f"/api/repos/{repo}/releases?per_page=20",
        f"/{repo}/releases/download/v9.9.0/{update.MANIFEST_NAME}",
        f"/{repo}/releases/download/v9.9.0/{update.SIGNATURE_NAME}",
    ]
    for method, _p, headers, body in gh.requests:
        assert method == "GET" and body == 0
        assert {h.lower() for h in headers} == {"host", "accept", "user-agent"}
        assert headers["User-Agent"] == "Freefall-update-check"
        assert updates.VERSION not in json.dumps(headers)


# --------------------------------------------------------------- pinning
def test_versions_agree():
    installer = (ROOT / "pc" / "installer.py").read_text(encoding="utf-8")
    cs = (ROOT / "pc" / "features" / "Updates.cs").read_text(encoding="utf-8")
    # The MSI and the desktop's file properties take pc/VERSION (pc/ui.ps1).
    assert (ROOT / "pc" / "VERSION").read_text(encoding="ascii").strip() == updates.VERSION
    assert 'Version=version' in installer and '(root / "pc" / "VERSION")' in installer
    assert not re.search(r'(?<![A-Za-z])Version="[\d.]+"', installer)
    assert "Get-Content pc/VERSION" in (ROOT / "pc" / "ui.ps1").read_text(encoding="utf-8")
    assert re.search(r'const string AppVersion="([\d.]+)"', cs)[1] == updates.VERSION
    assert f'UpdateInstaller="{updates.INSTALLER}"' in cs


def test_feed_and_keys_are_written_only_where_expected():
    """The feed address is written in freefall/update.py (FEED_REPO) and in the release
    notes link prefix in Updates.cs; keys only in update_keys.json."""
    cs = (ROOT / "pc" / "features" / "Updates.cs").read_text(encoding="utf-8")
    assert f'UpdateNotesPrefix="https://github.com/{update.FEED_REPO}/releases/tag/v"' in cs
    assert updates.notes_url("1.2.3") == "https://github.com/nadkilani/jump-master/releases/tag/v1.2.3"
    assert update.KEYS_FILE == ROOT / "src" / "freefall" / "update_keys.json"
    data = json.loads(update.KEYS_FILE.read_text())
    assert set(data) == {"schema", "keys"} and data["schema"] == 1
    for entry in data["keys"]:
        assert len(base64.b64decode(entry["ed25519"], validate=True)) == 32
    for path in (ROOT / "pc").rglob("*"):
        if path.suffix in {".py", ".cs", ".ps1", ".xaml"} and "tests" not in path.parts:
            text = path.read_text(encoding="utf-8", errors="replace")
            assert "walidboulanouar" not in text, path
            assert "FREEFALL_UPDATE" not in text, path


# ------------------------------------------------------- the release side
import importlib.util  # noqa: E402
import struct  # noqa: E402

_spec = importlib.util.spec_from_file_location("pc_release", ROOT / "scripts" / "ci" / "pc_release.py")
pc_release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pc_release)


def pe(signed: bool) -> bytes:
    """A minimal PE32+ image, with or without an Authenticode block."""
    data = bytearray(1024)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x40)
    data[0x40:0x44] = b"PE\0\0"
    opt = 0x40 + 24
    struct.pack_into("<H", data, opt, 0x20B)
    if signed:
        struct.pack_into("<II", data, opt + 112 + 4 * 8, 512, 256)
    return bytes(data)


def msi(signed: bool) -> bytes:
    body = bytes.fromhex("d0cf11e0a1b11ae1") + bytes(256)
    return body + ("\x05DigitalSignature".encode("utf-16-le") if signed else b"") + b"cab" * 100


@pytest.fixture
def dist(tmp_path):
    d = tmp_path / "dist"
    (d / "JumpMaster").mkdir(parents=True)
    for n in pc_release.STAGED:
        (d / "JumpMaster" / n).write_bytes(pe(True))
    (d / NAME).write_bytes(msi(True))
    (d / pc_release.ZIP).write_bytes(b"zip")
    return d


@pytest.fixture
def signing(tmp_path, monkeypatch):
    """A test key, pinned for this test only by pointing the module at a temporary
    key file, as a real release pins the owner's key in update_keys.json."""
    priv, pub = keygen()
    key_file = tmp_path / "outside" / "update-key.b64"
    key_file.parent.mkdir()
    key_file.write_bytes(base64.b64encode(priv))
    pinned = tmp_path / "update_keys.json"
    pinned.write_text(keys_json(pub))
    monkeypatch.setattr(update, "KEYS_FILE", pinned)
    return key_file, pinned


def test_signature_presence_checks(tmp_path):
    tmp = tmp_path
    for name, data, want in (("a.exe", pe(True), True), ("b.exe", pe(False), False), ("c.exe", b"MZ" + bytes(10), False)):
        (tmp / name).write_bytes(data)
        assert pc_release.pe_signed(tmp / name) is want
    (tmp / "a.msi").write_bytes(msi(True))
    (tmp / "b.msi").write_bytes(msi(False))
    assert pc_release.msi_signed(tmp / "a.msi") and not pc_release.msi_signed(tmp / "b.msi")


def test_release_is_built_signed_and_offered_by_the_app(dist, signing, tmp_path, monkeypatch):
    key_file, pinned = signing
    out = tmp_path / "release"
    names = pc_release.finish(dist, updates.VERSION, key_file, out, publisher="Test publisher")
    assert names == sorted(pc_release.RELEASE)
    assert pc_release.check(out) == []
    sums = (out / pc_release.SUMS).read_text().splitlines()
    assert len(sums) == 4 and all(re.fullmatch(r"[0-9a-f]{64}  \S+", line) for line in sums)
    m = json.loads((out / update.MANIFEST_NAME).read_bytes())
    assert m["assets"]["windows-x64"]["publisher"] == "Test publisher" and m["tag"] == f"v{updates.VERSION}"
    # Served as a release, an older build of the app offers it and keeps the installer.
    feed_dir = tmp_path / "feed"
    publish(feed_dir, updates.VERSION, None, raw=(out / update.MANIFEST_NAME).read_bytes(),
            signature=(out / update.SIGNATURE_NAME).read_bytes(), files=(out / NAME).read_bytes())
    monkeypatch.setattr(updates, "VERSION", "0.2.0")
    with FakeGitHub(feed_dir) as fake:
        f = update.Feed.loopback(fake.base, keys_file=pinned)
        assert updates.check(f)["status"] == "available"
        got = updates.download(empty(tmp_path), f)
        assert got["status"] == "downloaded" and Path(got["path"]).read_bytes() == (out / NAME).read_bytes()


@pytest.mark.parametrize("unsigned", ["JumpMaster.exe", "freefall-windows.exe", NAME])
def test_release_refused_when_a_binary_is_unsigned(dist, signing, tmp_path, unsigned):
    key_file, _ = signing
    if unsigned == NAME:
        (dist / NAME).write_bytes(msi(False))
    else:
        (dist / "JumpMaster" / unsigned).write_bytes(pe(False))
    with pytest.raises(pc_release.ReleaseError, match=f"Not signed, so no release: {re.escape(unsigned)}"):
        pc_release.finish(dist, updates.VERSION, key_file, tmp_path / "release")
    assert not (tmp_path / "release").exists()


def test_release_refused_without_a_pinned_key(dist, signing, tmp_path, monkeypatch):
    key_file, pinned = signing
    pinned.write_text('{"schema": 1, "keys": []}')
    with pytest.raises(pc_release.ReleaseError, match="pins no key"):
        pc_release.finish(dist, updates.VERSION, key_file, tmp_path / "release")
    pinned.write_text(keys_json(keygen()[1]))
    with pytest.raises(pc_release.ReleaseError, match="not pinned"):
        pc_release.finish(dist, updates.VERSION, key_file, tmp_path / "release")


def test_release_key_must_live_outside_the_repository(dist, signing, tmp_path):
    with pytest.raises(pc_release.ReleaseError, match="outside this repository"):
        pc_release.load_private_key(ROOT / "LICENSE")


def test_release_refused_when_versions_disagree(dist, signing, tmp_path):
    key_file, _ = signing
    with pytest.raises(pc_release.ReleaseError, match="versions disagree"):
        pc_release.finish(dist, "9.9.9", key_file, tmp_path / "release")


def test_release_check_refuses_a_file_listed_twice_or_extra(dist, signing, tmp_path):
    key_file, _ = signing
    out = tmp_path / "release"
    pc_release.finish(dist, updates.VERSION, key_file, out)
    sums = out / pc_release.SUMS
    first = sums.read_text().splitlines()[0]
    sums.write_text(sums.read_text() + first + "\n")
    assert f"{pc_release.SUMS} lists {first.split()[1]} more than once" in pc_release.check(out)
    sums.write_text(sums.read_text().replace(first + "\n", "", 1).replace(first + "\n", "", 1))
    assert any("does not list" in p for p in pc_release.check(out))
    (out / "notes.txt").write_text("x")
    assert "not a release file: notes.txt" in pc_release.check(out)


def test_release_check_refuses_a_manifest_that_does_not_match(dist, signing, tmp_path):
    key_file, _ = signing
    out = tmp_path / "release"
    pc_release.finish(dist, updates.VERSION, key_file, out)
    (out / NAME).write_bytes(msi(True) + b"changed")
    problems = pc_release.check(out)
    assert any("wrong SHA-256" in p for p in problems) and any("does not match" in p for p in problems)


def test_public_key_entry_and_pem_keys(tmp_path, capsys):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    k = Ed25519PrivateKey.generate()
    pem = tmp_path / "key.pem"
    pem.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    assert pc_release.main(["public-key", "--key-file", str(pem)]) == 0
    entry = json.loads(capsys.readouterr().out)
    assert base64.b64decode(entry["ed25519"]) == pc_release.public_raw(k)
