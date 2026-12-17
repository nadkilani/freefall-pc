"""The PC app's bundled Python (pc/engine.ps1) is a supported python.org build (#43).

python.org's last Windows binary release of 3.13 was 3.13.17 (PEP 719: later
3.13 security releases are source only). The engine now bundles the 3.14
embeddable package, pinned by the SHA-256 python.org lists on its release
page, and stops building once python.org's stated date for the last 3.14
Windows binary release has passed (PEP 745). These checks read the files only;
the engine itself is built on Windows in CI (.github/workflows/windows.yml).
"""

import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = (ROOT / "pc/engine.ps1").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github/workflows/windows.yml").read_text(encoding="utf-8")
PLAN = (ROOT / "PLAN.md").read_text(encoding="utf-8")


def engine_value(pattern: str) -> str:
    m = re.search(pattern, ENGINE)
    assert m, pattern
    return m.group(1)


VERSION = engine_value(r"\$pyVersion='(3\.\d+\.\d+)'")
MINOR = ".".join(VERSION.split(".")[:2])
END = datetime.date.fromisoformat(engine_value(r"ParseExact\('(\d{4}-\d{2}-\d{2})'"))


def test_the_engine_bundles_a_python_org_embeddable_zip_pinned_by_sha256():
    assert MINOR == "3.14" and VERSION == "3.14.11"
    assert "https://www.python.org/ftp/python/$pyVersion/python-$pyVersion-embed-amd64.zip" in ENGINE
    sha = engine_value(r"\(Get-FileHash \$pyZip\)\.Hash -ne '([0-9A-F]{64})'")
    # python.org's published SHA-256 for python-3.14.11-embed-amd64.zip.
    assert sha == "52B9775FE08EB7344068FB2EA161482CD78FDCCBBE921603271CD60AAAEC5964"
    # The archive is unpacked only after the hash check, under a versioned name,
    # so a cached archive of another version fails the check instead of being used.
    assert ENGINE.index("Get-FileHash $pyZip") < ENGINE.index("Expand-Archive $pyZip")
    assert "$pyZip=\".tools/python-$pyVersion-embed-amd64.zip\"" in ENGINE
    assert "python.zip" not in ENGINE.replace("-embed-amd64.zip", "")


def test_the_path_file_and_the_wheels_match_the_bundled_minor_version():
    tag = MINOR.replace(".", "")
    assert f'"$runtime\\python{tag}._pth"' in ENGINE
    assert f"@('python{tag}.zip','.','Lib\\site-packages','import site')" in ENGINE
    assert f"'--python-version','{MINOR}'" in ENGINE
    assert "'--require-hashes','--only-binary=:all:'" in ENGINE
    assert not re.search(r"3\.13|python313", ENGINE)


def test_the_build_stops_once_the_last_windows_binary_release_date_has_passed():
    # PEP 745: 3.14.16, the last 3.14 release with Windows binaries, is due on
    # 5 October 2027. After that date this test fails, and so does the engine.
    assert END == datetime.date(2027, 10, 5)
    assert datetime.datetime.now(datetime.timezone.utc).date() <= END, (
        f"Python {VERSION} stopped getting Windows builds after {END}: move pc/engine.ps1 to a supported minor version"
    )
    check = "if ([datetime]::UtcNow.Date -gt $pyBinariesEnd) {throw"
    assert check in ENGINE
    # Before anything is downloaded or unpacked.
    assert ENGINE.index(check) < ENGINE.index("Invoke-WebRequest") < ENGINE.index("Expand-Archive")


def test_the_windows_lock_serves_the_bundled_minor_version():
    # uv's --no-deps hash lock lists every file of each pinned version, so the
    # one lock serves the MSI's minor version and the engine's. The pins must
    # not depend on which of the two it is.
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import dmg_brain as dmg
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    pyproject = ROOT / "pyproject.toml"

    def pins(minor: str) -> dict[str, str]:
        kw = dict(platform="win32", extras=(), py_minor=minor)
        return dmg.pinned(pyproject, **kw) | dmg.pinned(pyproject, build=True, **kw)

    assert pins(MINOR) == pins(dmg.WINDOWS_PY_MINOR) == dmg.check_target_lock("windows")


def test_ci_builds_the_engine_with_the_bundled_minor_version():
    # The engine job's pip resolves wheels for the bundled minor version. The
    # brain-tests job stays on 3.13 for now: on 3.14 two lines-parity cases
    # differ from the Rust client (PLAN.md, bundled Python).
    engine_job = WORKFLOW[: WORKFLOW.index("./pc/engine.ps1")]
    assert engine_job.rsplit("python-version:", 1)[1].split("\n", 1)[0].strip() == f'"{MINOR}"'


def test_plan_states_the_bundled_version_and_its_end_date():
    assert f"Python {VERSION}" in PLAN and END.isoformat() in PLAN
