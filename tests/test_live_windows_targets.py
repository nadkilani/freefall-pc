"""Live targets on Windows: the Rust client reports its own role names
("button", "field", "link"), not the Mac's AX names. A spoken target has to
match those in the accessibility tree, or every click waits for a model."""

import pytest

from freefall.live.resolve import match_ax


def el(role, title, x=0, y=0, **more):
    return dict(role=role, title=title, x=x, y=y, w=80, h=24, **more)


MAIL = [
    el("text", "New message", 40, 10),
    el("field", "To", 40, 60),
    el("field", "Subject", 40, 100),
    el("document", "Message body", 40, 140),
    el("button", "Send", 900, 620),
    el("button", "Cancel", 800, 620),
    el("link", "Settings", 40, 700),
    el("checkbox", "Request a read receipt", 40, 660),
    el("tab", "Inbox", 10, 200),
    el("menuitem", "Save as draft", 300, 300),
    el("row", "Lunch on Friday", 10, 240),
    el("row", "Quarterly report", 10, 270),
    el("row", "Welcome", 10, 300),
]


@pytest.mark.parametrize(
    "target, title",
    [
        ("Send", "Send"),
        ("Send button", "Send"),
        ("the send button", "Send"),
        ("subject field", "Subject"),
        ("the To field", "To"),
        ("Settings link", "Settings"),
        ("read receipt checkbox", "Request a read receipt"),
        ("Inbox tab", "Inbox"),
        ("save as draft menu", "Save as draft"),
        ("Cancel", "Cancel"),
    ],
)
def test_a_windows_control_is_found_by_name_and_kind(target, title):
    found = match_ax(target, MAIL)
    assert found is not None, target
    assert found[0]["title"] == title


def test_a_button_word_picks_the_button_over_text_of_the_same_name():
    cands = [el("text", "Send", 10, 10), el("button", "Send", 10, 60)]
    assert match_ax("send button", cands)[0]["role"] == "button"
    # Plain text scores lower than a control of the same name, as on the Mac.
    assert match_ax("send", cands)[0]["role"] == "button"


def test_ordinals_count_windows_rows_in_reading_order():
    rows = [c for c in MAIL if c["role"] == "row"]
    assert match_ax("second row", rows)[0]["title"] == "Quarterly report"
    assert match_ax("last row", rows)[0]["title"] == "Welcome"


def test_mac_roles_match_as_before():
    cands = [
        dict(role="AXButton", title="Send", x=0, y=0, w=80, h=24),
        dict(role="AXStaticText", title="Send", x=0, y=40, w=80, h=24),
    ]
    assert match_ax("send button", cands)[0]["role"] == "AXButton"
