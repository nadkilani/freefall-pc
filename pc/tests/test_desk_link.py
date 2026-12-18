"""The parts of a desk the app owns (pc/features/DeskBrowser.cs): the rules, the
browser it starts and the link it keeps to that browser for the live picture
and a takeover. The same C# 5 source the app compiles is built for .NET 8 with
the scripted cases in pc/check/desk/Program.cs and run here, against a real
browser when one is installed (FREEFALL_DESK_E2E=1 requires one). The job
object that ends the browser with the app is Windows only: the app's own
self-test checks it on the Windows runner (features/Desks.cs, Check_Desks)."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from test_desk import find_browser

PC = Path(__file__).resolve().parents[1]
ROOT = PC.parent


def dotnet():
    found = os.environ.get("DOTNET") or shutil.which("dotnet")
    if not found and Path("/opt/dotnet/dotnet").exists():
        found = "/opt/dotnet/dotnet"
    return found


@pytest.fixture(scope="module")
def check():
    exe = dotnet()
    if not exe:
        pytest.skip("no dotnet")
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
    out = ROOT / ".tools" / "desk"
    build = subprocess.run([exe, "build", str(PC / "check" / "desk" / "desk.csproj"), "-v", "q",
                            "--artifacts-path", str(out)], capture_output=True, text=True, env=env, timeout=300)
    assert build.returncode == 0, build.stdout + build.stderr

    def run(*args):
        done = subprocess.run([exe, str(out / "bin" / "desk" / "debug" / "DeskLinkCheck.dll"), *args],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env, timeout=180)
        return done.returncode, done.stdout
    return run


def test_the_rules(check):
    code, out = check()
    assert code == 0 and "checks passed" in out, out


def test_the_app_starts_a_browser_and_drives_it_through_its_link(check):
    browser = find_browser()
    if not browser:
        if os.environ.get("FREEFALL_DESK_E2E"):
            pytest.fail("FREEFALL_DESK_E2E is set and no browser was found")
        pytest.skip("no Edge or Chrome on this computer")
    # A browser run by root on Linux needs this flag; the app on Windows never adds it.
    extra = ["--no-sandbox"] if sys.platform.startswith("linux") and os.geteuid() == 0 else []
    code, out = check(browser, *extra)
    assert code == 0 and "checks passed" in out, out
    assert "no browser given" not in out
