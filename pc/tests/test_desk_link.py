"""The parts of a desk the app owns (pc/features/DeskBrowser.cs): the rules, the
browser it starts and the link it keeps to that browser for the live picture
and a takeover. The same C# 5 source the app compiles is built for .NET 8 with
the scripted cases in pc/check/desk/Program.cs and run here, against a real
browser when one is installed (FREEFALL_DESK_E2E=1 requires one). The job
object that ends the browser with the app is Windows only: the app's own
self-test checks it on the Windows runner (features/Desks.cs, Check_Desks)."""
import itertools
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


def test_the_real_model_check_runs_the_first_example_a_new_person_is_offered():
    """pc/desk_real_test.py is worth most when it runs what a new person runs first."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("desk_real_test", PC / "desk_real_test.py")
    real = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(real)
    source = (PC / "features" / "DeskSheet.cs").read_text(encoding="utf-8")
    first = source[source.index("Examples={"):].split("new Example{")[1]
    assert 'Task="%s"' % real.TASK in first
    assert "Lines=new[]{%s}" % ",".join('"%s"' % line for line in real.LINES) in first
    assert 'Columns="%s"' % ", ".join(real.COLUMNS).lower() in first
    asked = real.task_for(real.TASK, "Portugal", real.COLUMNS)
    assert "Capital: ...; Population: ...; Currency: ...; Source: " in asked
    assert real.cells("capital: Lisbon; Population: 10.6 million; Currency : Euro; Source: https://x.example/a:b",
                      real.COLUMNS + ["Source"]) == {"Capital": "Lisbon", "Population": "10.6 million", "Currency": "Euro",
                                                     "Source": "https://x.example/a:b"}
    # As the table reads it: a name inside another value is not where that name's own value starts.
    assert real.cells("Capital: Lisbon, whose currency: the euro; Currency: Euro", ["Capital", "Currency"]) == {
        "Capital": "Lisbon, whose currency: the euro", "Currency": "Euro"}
    assert real.cells("Currency: USD, US | Price: $10; Price: $12; Source: https://example.com",
                      ["Currency", "US | Price", "Price", "Source"]) == {
        "Currency": "USD", "US | Price": "$10", "Price": "$12", "Source": "https://example.com"}
    assert real.cells("Currency: US | Price: $12; US | Price: $10; Source: https://example.com",
                      ["Currency", "Price", "US | Price", "Source"]) == {
        "Currency": "US", "Price": "$12", "US | Price": "$10", "Source": "https://example.com"}
    assert real.cells("Summary: The page labels it US | Price: $8; Price: $12; US | Price: $10",
                      ["Summary", "Price", "US | Price"]) == {
        "Summary": "The page labels it US | Price: $8", "Price": "$12", "US | Price": "$10"}
    # The asked form reads back as written, in any order of names that sit inside one another.
    nested = ["Price", "US | Price", "Plan", "Free plan", "Paid plan | price", "Source"]
    for order in itertools.permutations(range(len(nested))):
        for gap in ("; ", "\n", " | "):
            written = gap.join("%s: value %d" % (nested[n], n) for n in order)
            assert real.cells(written, nested) == {name: "value %d" % n for n, name in enumerate(nested)}, written


def test_a_step_that_failed_on_the_way_to_an_answer_is_not_the_desks_failure():
    """Seen with a real model: 3 of 16 desks had one step refused as stale (the page was still
    loading), went on and answered. The check had counted them as stopped."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("desk_real_test", PC / "desk_real_test.py")
    real = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(real)
    fault = "c_000000000003 ok=false stale_target"
    assert real.STEP_FAULT.match(fault) and not real.STEP_FAULT.match("Stopped after 30 turns without finishing")
    assert real.outcome(True, "", fault) == ("finished", "")
    assert real.outcome(False, "", fault) == ("stopped", fault)
    assert real.outcome(True, "Stopped at your usage limit.", fault) == ("stopped", "Stopped at your usage limit.")
    assert real.outcome(False, "", "") == ("ended early", "")


def test_the_real_model_check_never_runs_on_a_push():
    """Tests stay offline: only a run a person starts by hand, with the box ticked, gets the key."""
    workflow = (PC.parent / ".github" / "workflows" / "windows.yml").read_text(encoding="utf-8")
    line = next(l for l in workflow.splitlines() if l.strip().startswith("DESK_TEST_GEMINI_KEY:"))
    assert "github.event_name == 'workflow_dispatch' && inputs.desk_real && secrets.GEMINI_API_KEY || ''" in line
    assert "desk_real:" in workflow and "default: false" in workflow
