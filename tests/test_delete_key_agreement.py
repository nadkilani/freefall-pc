"""Backspace and Delete: the key the gate checks is the key the Windows client presses.

The brain's internal "delete" is Backspace (the macOS name). A brain on
Windows reads a written "delete" as forward Delete (act/keys.py); a brain
on Linux or macOS reads it as Backspace. The Windows client
(clients/windows/src/keys.rs) presses Backspace for "delete" and
"backspace", and Delete for "forwarddelete" and "del", whatever the brain's
OS. Sent as written, `press shift+delete` from a Windows brain was checked
as Shift+Delete (asks: deletes without the Recycle Bin) and pressed as
Shift+Backspace, and `press delete` was pressed as Backspace while the
gate's record of the typed line kept the character (gate.track_line).

The brain now sends these keys spelled out (dispatch.client_line). This
test renders, for each brain OS, the line the client gets and the keys the
gate checked into clients/windows/tests/fixtures/delete_keys.tsv;
clients/windows/tests/delete_keys.rs parses each line with the client's
own parser and key table and requires the same keys. Regenerate with

    .venv/bin/python tests/test_delete_key_agreement.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from freefall.commands import Command, parse_line
from freefall.safety.gate import SafetyGate
from freefall.server.dispatch import client_line

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "clients/windows/tests/fixtures/delete_keys.tsv"
HOSTS = ("windows", "linux", "macos")
LINES = [
    f"press {k}"
    for k in (
        "delete",
        "Delete",
        "DELETE",
        "backspace",
        "bksp",
        "del",
        "forwarddelete",
        "shift+delete",
        "shift+Delete",
        "shift+del",
        "shift+backspace",
        "shift+forwarddelete",
        "ctrl+delete",
        "ctrl+backspace",
        "ctrl+shift+delete",
        "alt+delete",
    )
] + ["hold delete", "release delete", "hold del", "hold backspace", "release forwarddelete"]


def gate_keys(cmd: Command) -> list[str]:
    return list(cmd.args["keys"]) if cmd.verb == "press" else [cmd.args["key"]]


def rows(monkeypatch) -> list[tuple[str, str, str, str]]:
    from brain_host import as_brain_host

    out = []
    for host in HOSTS:
        as_brain_host(monkeypatch, host)
        for line in LINES:
            cmd = parse_line(line)
            assert isinstance(cmd, Command), line
            out.append((host, line, client_line(cmd, "windows"), ",".join(gate_keys(cmd))))
    return out


def dump(table) -> str:
    head = "# brain OS\tline as written\tline the client gets\tkeys the gate checked\n"
    return head + "".join("\t".join(r) + "\n" for r in table)


def test_the_windows_client_fixture_is_what_the_brain_sends(monkeypatch):
    assert FIXTURE.read_text(encoding="utf-8") == dump(rows(monkeypatch)), (
        "regenerate: python tests/test_delete_key_agreement.py"
    )


def test_no_line_the_client_gets_says_delete(monkeypatch):
    # "delete" is the one name the two sides read differently.
    for host, line, sent, _ in rows(monkeypatch):
        assert "delete" not in sent.replace("forwarddelete", "").split(" ", 1)[1].split("+"), (host, line, sent)


def test_shift_delete_asks_on_a_windows_brain_exactly_when_the_client_presses_shift_and_delete(monkeypatch):
    from brain_host import as_brain_host

    as_brain_host(monkeypatch, "windows")
    gate = SafetyGate(platform="windows")
    for line in LINES:
        cmd = parse_line(line)
        if cmd.verb != "press":
            continue
        v = gate.rule_check(cmd)
        sent = client_line(cmd, "windows").split(" ", 1)[1].split("+")
        permanent = "forwarddelete" in sent and "shift" in sent
        assert (v is not None and v.action == "confirm") == permanent, (line, v)


@pytest.mark.parametrize("host", ["linux", "macos"])
def test_a_brain_on_another_os_names_the_combo_the_client_presses(monkeypatch, host):
    # A brain on Linux or macOS serving a Windows client (not how Freefall PC
    # runs; tests/conftest.py builds no such gate) checks the keys it read
    # against WINDOWS_CONFIRM_COMBOS; those keys are the ones it sends.
    from brain_host import as_brain_host

    from freefall.safety import gate as g

    as_brain_host(monkeypatch, host)
    for line in LINES:
        cmd = parse_line(line)
        if cmd.verb != "press":
            continue
        asks = any(c <= set(cmd.args["keys"]) for c in g.WINDOWS_CONFIRM_COMBOS)
        sent = client_line(cmd, "windows").split(" ", 1)[1].split("+")
        assert asks == ("forwarddelete" in sent and "shift" in sent), (host, line)


def test_a_windows_brain_reads_delete_as_forward_delete_and_sends_it_that_way(monkeypatch):
    from brain_host import as_brain_host

    as_brain_host(monkeypatch, "windows")
    assert client_line(parse_line("press shift+delete"), "windows") == "press shift+forwarddelete"
    assert client_line(parse_line("press delete"), "windows") == "press forwarddelete"
    assert client_line(parse_line("press backspace"), "windows") == "press backspace"
    as_brain_host(monkeypatch, "linux")
    assert client_line(parse_line("press delete"), "windows") == "press backspace"
    assert client_line(parse_line("press return"), "windows") == "press return"  # other lines go as written


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    from _pytest.monkeypatch import MonkeyPatch

    mp = MonkeyPatch()
    try:
        FIXTURE.write_text(dump(rows(mp)), encoding="utf-8")
    finally:
        mp.undo()
    print(f"wrote {FIXTURE}")


def test_the_session_sends_a_windows_client_the_key_names_the_gate_read(monkeypatch):
    from test_gate_bypasses import run

    ran, asked = run(monkeypatch, [], 'press delete\npress backspace\ndone "x"\n', platform="windows")
    assert asked == [] and ran[:2] == ["press forwarddelete", "press backspace"]
    ran, asked = run(monkeypatch, [], 'press shift+delete\ndone "x"\n', platform="windows")
    assert len(asked) == 1 and not any("delete" in r for r in ran)  # asked, refused, never sent


def test_a_macos_client_gets_the_line_as_written(monkeypatch):
    from test_gate_bypasses import run

    ran, _ = run(monkeypatch, [], 'press delete\ndone "x"\n', platform="macos")
    assert ran[0] == "press delete"
