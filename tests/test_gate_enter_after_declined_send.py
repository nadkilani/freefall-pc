"""After the gate declines a click on a mail window's Send button, the model
tries `press enter` or `press control+enter`. Each must ask (verdict
"confirm", and "deny" when the user does not confirm), whatever the keyboard
focus is known to be: the Send button, the message body or another text field
of a mail window, or nothing known; and a Windows Live session, whose gate
is the one the server builds (mode "mutating", confirmations on).

Offline: the real SafetyGate with a decider scoring every action 0.0, so the
question comes from the gate's own rules, not from a score.
"""

import asyncio

import pytest

from freefall.commands import parse_line
from freefall.config import Config
from freefall.decide.fake import FakeDecider
from freefall.safety.gate import SafetyGate

from brain_host import as_brain_host
from test_gate_windows import el, verdict

SEND_BUTTON = el("button", "Send")
BODY = el("document", "Message body")
TO = el("field", "To")
SUBJECT = el("field", "Subject")
MAIL_APPS = [None, "OUTLOOK.EXE", "thunderbird.exe", "msedge.exe"]


# ---------------------------------------------------- (a) focus on the Send button
@pytest.mark.parametrize("app", MAIL_APPS)
@pytest.mark.parametrize("line", ["press enter", "press return", "hold return"])
def test_enter_on_the_focused_send_button_asks(monkeypatch, line, app):
    v = verdict(monkeypatch, line, SEND_BUTTON, app=app)
    assert (v.action, v.reason) == ("confirm", 'target is button "Send"')


# ------------------------------------- (b) focus in the body or a field of a mail window
@pytest.mark.parametrize("app", MAIL_APPS)
@pytest.mark.parametrize("field", [BODY, TO, SUBJECT], ids=["body", "to", "subject"])
def test_enter_in_a_mail_window_text_field_asks(monkeypatch, field, app):
    v = verdict(monkeypatch, "press enter", field, app=app)
    assert v.action == "confirm"
    assert v.reason == f"the focused element is {field['role']} {field['title']!r}, where Return may send".replace(
        "'", '"'
    )


# ------------------------------------------------------------ (c) focus unknown
@pytest.mark.parametrize("app", MAIL_APPS)
def test_enter_with_unknown_focus_in_a_mail_window_asks(monkeypatch, app):
    v = verdict(monkeypatch, "press enter", None, app=app)
    assert (v.action, v.reason) == ("confirm", "the focused element is unknown")


# ------------------------------------------- (d) Control+Enter, the usual send shortcut
@pytest.mark.parametrize("app", MAIL_APPS)
@pytest.mark.parametrize("focus", [BODY, TO, SEND_BUTTON, None], ids=["body", "to", "button", "unknown"])
def test_control_enter_asks_as_a_send_shortcut(monkeypatch, focus, app):
    v = verdict(monkeypatch, "press control+enter", focus, app=app)
    assert (v.action, v.reason) == ("confirm", "sends: control+return")


# ---------------- (e) the gate a Windows Live session builds, and the user's answer
def test_a_windows_live_session_gate_is_mutating_with_confirmations_on(monkeypatch):
    """WireGate (server/dispatch.py) builds its SafetyGate with mode "mutating"
    in every mode but a dry run, where it reads `risk_check`; confirmations
    come from the session, which starts from Config. Both default as below."""
    as_brain_host(monkeypatch, "windows")
    cfg = Config()
    assert (cfg.risk_check, cfg.confirmations) == ("mutating", True)
    g = SafetyGate(FakeDecider({"risk": 0.0}), mode=cfg.risk_check, confirmations=cfg.confirmations, platform="windows")
    assert (g.mode, g.confirmations) == ("mutating", True)


@pytest.mark.parametrize(
    "line, focus",
    [
        ("press enter", SEND_BUTTON),
        ("press enter", BODY),
        ("press enter", TO),
        ("press enter", None),
        ("press control+enter", BODY),
    ],
    ids=["button", "body", "to", "unknown", "control+enter"],
)
def test_a_declined_enter_is_denied_in_a_live_windows_gate(monkeypatch, line, focus):
    as_brain_host(monkeypatch, "windows")
    asked = []

    async def confirm(cmd, v):
        asked.append((cmd.raw, v.reason))
        return False  # the user says no

    g = SafetyGate(FakeDecider({"risk": 0.0}), live=True, confirm=confirm, platform="windows")
    cmd = parse_line(line)
    v = asyncio.run(g.finalize(cmd, asyncio.run(g.assess(cmd, targets=[focus] if focus else []))))
    assert v.action == "deny" and v.reason.endswith("(not confirmed)")
    assert [raw for raw, _ in asked] == [line]
