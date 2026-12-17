"""Full access (pc/features/FullAccess.cs): the rules in pc/features/FullAccessRules.cs,
built for .NET 8 with the scripted cases in pc/check/fullaccess/Program.cs and run here.
They cover the schtasks command lines for install, remove, run and query (paths with
spaces), the task definition and reading its state back, the start hand-off decision,
remembering and restoring the Windows prompt setting against a fake store, the microphone
consent, and the order and report of "Turn everything on". The Windows calls themselves
(Task Scheduler, the registry, the elevation prompt) run only on Windows."""
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest

PC = Path(__file__).resolve().parents[1]
ROOT = PC.parent


def dotnet():
    found = os.environ.get("DOTNET") or shutil.which("dotnet")
    if not found and Path("/opt/dotnet/dotnet").exists():
        found = "/opt/dotnet/dotnet"
    return found


@pytest.fixture(scope="module")
def rules_output():
    exe = dotnet()
    if not exe:
        pytest.skip("no dotnet")
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
    out = ROOT / ".tools" / "fullaccess"
    build = subprocess.run([exe, "build", str(PC / "check" / "fullaccess" / "fullaccess.csproj"), "-v", "q",
                            "--artifacts-path", str(out)], capture_output=True, text=True, env=env, timeout=300)
    assert build.returncode == 0, build.stdout + build.stderr
    run = subprocess.run([exe, str(out / "bin" / "fullaccess" / "debug" / "FullAccessRules.dll")],
                         capture_output=True, text=True, env=env, timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
    return run.stdout


def test_rules_run(rules_output):
    m = re.search(r"full access rules: (\d+) checks passed", rules_output)
    assert m and int(m.group(1)) >= 80, rules_output


def test_main_hands_over_before_the_single_instance():
    """The start hand-off runs before App.cs takes the single instance mutex, and never in a self-test."""
    app = (PC / "App.cs").read_text(encoding="utf-8")
    hand = app.index("FullAccessStart(args,out handed)")
    assert app.index("bool test = ") < hand < app.index("unique=new Mutex(")
    # The side-by-side preview build (DESKTOP_PREVIEW) never hands over to the installed copy.
    assert "if(!test && !DesktopPreview && FullAccessStart(args,out handed))return handed;" in app


def test_instance_names_match_app():
    """FullAccess.cs rebuilds the names App.cs gives its mutex and wake event."""
    app = (PC / "App.cs").read_text(encoding="utf-8")
    full = (PC / "features" / "FullAccess.cs").read_text(encoding="utf-8")
    assert '@"Local\\FreefallPC.Instance."+suffix' in app and '@"Local\\FreefallPC.Open."+suffix' in app
    assert 'return @"Local\\FreefallPC."+kind+"."+AccountSid;' in full
    assert 'InstanceName("Instance")' in full and 'InstanceName("Open")' in full


def test_no_refusal_when_elevated():
    """An elevated Jump Master is ready for administrator apps; a normal one points to Full access."""
    setup = (PC / "features" / "SetupCheck.cs").read_text(encoding="utf-8")
    assert "which it never needs" not in setup
    assert "turn on run as administrator in settings, under full access" in setup.lower()
