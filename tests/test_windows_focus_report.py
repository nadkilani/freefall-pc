"""The Windows client's `client.state` `ax_focus` through the real gate.

The Windows client now reports the focused element of the bound app (role,
title and the text of the dialog around it; a password field as
`securefield`, never a value), as the macOS client does. The gate's rules
are unchanged: these replays, with the fake planner and a decider that
scores every action low, show what the report relaxes and what still asks.
Roles are the ones the Windows client sends (clients/windows/src/uia.rs).
"""

import asyncio

import pytest

from test_elements import client
from test_gate_bypasses import el, run
from test_server import send

NAME = el(1, "field", "Name", 2, 2, w=60)
OK = el(2, "button", "OK", 60, 70, w=40)
TABLE = [NAME, OK]


def replay(monkeypatch, script, focus):
    return run(monkeypatch, TABLE, f'{script}\ndone "x"\n', focus=focus, platform="windows")


# ------------------------------------------------------------ relaxed
@pytest.mark.parametrize("line", ['type "hello world"', "press space"])
def test_a_space_in_the_bound_apps_named_text_field_runs_without_asking(monkeypatch, line):
    ran, asked = replay(monkeypatch, line, dict(role="field", title="Name"))
    assert asked == [] and line in ran


def test_return_in_a_browser_address_bar_runs_without_asking(monkeypatch):
    # The single-line field the gate lets Return run in on Windows: a
    # browser's address bar, by its exact accessible name.
    ran, asked = replay(monkeypatch, "press return", dict(role="field", title="Address and search bar"))
    assert asked == [] and "press return" in ran


@pytest.mark.parametrize("title", ["Search", "Search box", "Type here to search"])
def test_return_in_a_windows_search_box_runs_without_asking(monkeypatch, title):
    # Windows has no search role: a single-line field named as a search box
    # (Start, File Explorer, Settings, an app's own) searches on Return
    # (gate.windows_search_field, tests/test_gate_windows.py).
    ran, asked = replay(monkeypatch, "press return", dict(role="field", title=title))
    assert asked == [] and "press return" in ran


# ------------------------------------------------------------ still asks
@pytest.mark.parametrize("name", ["Send", "Delete", "Pay now", "Submit", "Buy", "Sign in"])
@pytest.mark.parametrize("key", ["space", "return"])
def test_space_or_return_on_a_focused_risky_button_asks(monkeypatch, name, key):
    ran, asked = replay(monkeypatch, f"press {key}", dict(role="button", title=name))
    assert asked == [f'press {key} (button "{name}")'] and f"press {key}" not in ran


def test_return_on_ok_in_a_delete_dialog_asks(monkeypatch):
    focus = dict(role="button", title="OK", context="Confirm delete Delete 3 files?")
    ran, asked = replay(monkeypatch, "press return", focus)
    assert len(asked) == 1 and "press return" not in ran


@pytest.mark.parametrize(
    "focus",
    [
        dict(role="field", title="Message"),  # a chat composer: Windows reports every Edit as field
        dict(role="document", title="Message"),  # a rich text area, Windows Terminal
        dict(role="field", title="Email address"),  # a form field named with an address
    ],
)
def test_return_in_a_focused_text_field_still_asks(monkeypatch, focus):
    ran, asked = replay(monkeypatch, "press return", focus)
    assert len(asked) == 1 and "where Return may send" in asked[0] and "press return" not in ran


def test_typed_text_with_a_space_into_a_secure_field_asks(monkeypatch):
    ran, asked = replay(monkeypatch, 'type "hunter2 now"', dict(role="securefield", title="Password"))
    assert asked == ['type "hunter2 now" (securefield "Password")'] and not any("hunter2" in r for r in ran)


def test_a_secure_focus_never_lets_through_what_unknown_focus_would_stop(monkeypatch):
    # Text with no space or line break presses nothing, so with no report it
    # runs as before. A securefield report makes it ask, whatever the text:
    # the report only ever asks more.
    ran, asked = replay(monkeypatch, 'type "hunter2"', None)
    assert (asked, 'type "hunter2"' in ran) == ([], True)
    ran, asked = replay(monkeypatch, 'type "hunter2"', dict(role="securefield", title="Password"))
    assert asked == ['type "hunter2" (securefield "Password")'] and not any("hunter2" in r for r in ran)


@pytest.mark.parametrize("title", ["Password", "PIN", "Code", None])
@pytest.mark.parametrize("text", ["hunter2", "x", "1234", "a b"])
def test_any_text_typed_into_a_focused_secure_field_asks(monkeypatch, title, text):
    # The name does not matter: an unnamed secure field, or one named like
    # nothing risky ("Code"), asks the same as "Password".
    focus = dict(role="securefield") if title is None else dict(role="securefield", title=title)
    ran, asked = replay(monkeypatch, f'type "{text}"', focus)
    assert len(asked) == 1 and not any(r.startswith("type") for r in ran), (asked, ran)


@pytest.mark.parametrize("focus", [dict(role="field", title="Name"), dict(role="document", title="Notes")])
def test_text_with_no_space_into_an_ordinary_field_still_runs(monkeypatch, focus):
    ran, asked = replay(monkeypatch, 'type "hunter2"', focus)
    assert asked == [] and 'type "hunter2"' in ran


# ---------------------------------- no usable report: today's "unknown"
UNKNOWN = "(the focused element is unknown)"


@pytest.mark.parametrize(
    "focus",
    [
        None,  # no report: Windows sends none for another app, or full screen
        dict(role="", title="Name"),  # no role
        dict(title="Name"),
        dict(role=5, title="Name"),
        "field",  # not an object
    ],
)
@pytest.mark.parametrize("line", ['type "hello world"', "press space"])
def test_a_missing_or_malformed_focus_asks_as_unknown(monkeypatch, focus, line):
    ran, asked = replay(monkeypatch, line, focus)
    assert asked == [f"{line} {UNKNOWN}"] and line not in ran


@pytest.mark.parametrize(
    "focus",
    [
        dict(role="field", title="Name", after_cmd="c_999999"),  # a command this session never sent
    ],
)
def test_a_report_naming_no_command_of_this_session_asks_as_unknown(monkeypatch, focus):
    ran, asked = replay(monkeypatch, "press space", focus)
    assert asked == [f"press space {UNKNOWN}"] and "press space" not in ran


@pytest.mark.parametrize("move", ["click 30 50", "press tab"])
def test_a_report_older_than_a_line_that_moved_focus_asks_as_unknown(monkeypatch, move):
    # The report named the Name field before a line that can move focus
    # anywhere: Space after it asks until a fresher report arrives.
    ran, asked = replay(monkeypatch, f"{move}\npress space", dict(role="field", title="Name"))
    assert move in ran
    assert asked == [f"press space {UNKNOWN}"] and "press space" not in ran


# --------------------------------------- the stored focus is never kept
def test_a_report_without_focus_clears_the_stored_focus():
    async def go():
        async with client(platform="windows") as (ws, s):
            state = dict(held=[], frontmost_app="FixtureApp", pointer=dict(x=1, y=1))
            await send(ws, "client.state", **state, ax_focus=dict(role="field", title="Name"))
            await asyncio.sleep(0.05)
            before = s.state.get("ax_focus")
            await send(ws, "client.state", held=["control"], pointer=dict(x=1, y=1))
            await asyncio.sleep(0.05)
            return before, dict(s.state)

    before, after = asyncio.run(go())
    assert before == dict(role="field", title="Name")
    assert "ax_focus" not in after and "frontmost_app" not in after
    assert after["held"] == ["control"]
