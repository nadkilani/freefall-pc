"""The safety gate on Windows: Return in the Start menu's search box, a
search box, File Explorer's address bar or an editor's document runs without
asking; in a chat or mail composer, a form, a shell or a password field it
still asks.

The roles and names are the ones the Windows client reports (clients/windows/src/uia.rs
`role`: Edit is "field", Document "document", a password field "securefield";
`id` is the automation id; `multiline` comes with the focus report when the
client reads it). The app is the process name of the app in front
(client.state `frontmost_bundle`)."""

import asyncio

import pytest

from freefall.commands import parse_line
from freefall.decide.fake import FakeDecider
from freefall.decide.local import LocalDecider
from freefall.safety.gate import (
    WINDOWS_EDITOR_APPS,
    SafetyGate,
    return_may_send,
    windows_app,
    windows_search_field,
)

from brain_host import as_brain_host


def el(role, title=None, **kw):
    out = {"role": role, **kw}
    if title is not None:
        out["title"] = title
    return out


def verdict(monkeypatch, line, focus, app=None, risk=0.0, decider=None):
    as_brain_host(monkeypatch, "windows")
    g = SafetyGate(decider=decider or FakeDecider({"risk": risk}), threshold=0.6, platform="windows")
    targets = focus if isinstance(focus, list) else [focus] if focus else []
    return asyncio.run(g.assess(parse_line(line), targets=targets, app=app))


# ------------------------------------------------------------ search boxes

START_SEARCH = [
    el("field", "Search box", id="SearchTextBox"),  # Windows 10 and 11 Start and taskbar search
    el("field", "Type here to search"),
    el("field", None, id="SearchTextBox"),  # unnamed: the automation id says it
    el("combobox", "Search"),
]
SEARCH_BOXES = START_SEARCH + [
    el("field", "Search Downloads", id="SearchEditBox"),  # File Explorer
    el("field", "Search box, Find a setting"),  # Settings
    el("field", "Search mail and people"),  # a mail app's search: it searches, it does not send
    el("field", "Address and search bar"),  # Chrome and Edge
    el("field", "Search or enter address"),  # Firefox
]


@pytest.mark.parametrize("field", SEARCH_BOXES)
@pytest.mark.parametrize("app", [None, "SearchHost.exe", "explorer.exe", "msedge.exe"])
def test_return_in_a_search_box_runs_without_asking(monkeypatch, field, app):
    assert windows_search_field(field, app)
    assert not return_may_send(field, app, "windows")
    for keys in ("enter", "return", "shift+return"):
        assert verdict(monkeypatch, f"press {keys}", field, app=app).action == "allow", (keys, field)


@pytest.mark.parametrize("field", START_SEARCH)
@pytest.mark.parametrize("line", ['type "notepad"', 'type "visual studio code"', "press space"])
def test_typing_an_app_name_into_start_search_runs_without_asking(monkeypatch, field, line):
    assert verdict(monkeypatch, line, field, app="SearchHost.exe").action == "allow"


@pytest.mark.parametrize("field", [el("field", "Address", id="41477"), el("field", "Address: Downloads")])
def test_file_explorers_address_bar_runs_without_asking(monkeypatch, field):
    assert verdict(monkeypatch, "press enter", field, app="C:\\Windows\\explorer.exe").action == "allow"
    # The same name in any other app is a form field: Return may submit it.
    assert verdict(monkeypatch, "press enter", field, app="msedge.exe").action == "confirm"


@pytest.mark.parametrize(
    "field",
    [
        el("field", "Type a message"),  # Teams, WhatsApp
        el("field", "Message #general"),  # Slack
        el("field", "Email address"),  # a form field
        el("field", "Address"),  # a shipping form
        el("field", "Name"),
        el("field", "Research topic"),  # "search" inside a word
        el("field", "Search and send"),  # a risk word in the name
        el("field", None, id="sendSearchQuery"),  # a risk word in the id
        el("field", None, id="search-and-post"),
        el("field", "Search", multiline=True),  # a text area is never a search box
        el("document", "Search notes"),
        el("document", "Message body"),  # a mail composer
        el("field", "To"),
        el("field", "Subject"),
    ],
)
@pytest.mark.parametrize("app", [None, "outlook.exe", "ms-teams.exe", "slack.exe", "msedge.exe", "thunderbird.exe"])
def test_return_in_a_composer_or_a_form_still_asks(monkeypatch, field, app):
    assert return_may_send(field, app, "windows")
    assert verdict(monkeypatch, "press enter", field, app=app).action == "confirm"


def test_a_password_field_still_asks(monkeypatch):
    pw = el("securefield", "Password")
    for line in ('type "hunter2"', 'type "correct horse"', "press enter"):
        v = verdict(monkeypatch, line, pw, app="SearchHost.exe")
        assert v.action == "confirm", line
    # A search box next to it does not lend the exemption: every focus the brain names must be safe.
    assert verdict(monkeypatch, "press enter", [START_SEARCH[0], pw]).action == "confirm"


def test_unknown_focus_still_asks(monkeypatch):
    for line in ("press enter", "press space", 'type "visual studio code"'):
        v = verdict(monkeypatch, line, None, app="notepad.exe")
        assert (v.action, v.reason) == ("confirm", "the focused element is unknown"), line


def test_a_send_word_still_asks_in_a_search_box(monkeypatch):
    """The search box exemption is the floor only: the risk score still decides."""
    v = verdict(monkeypatch, "press enter", START_SEARCH[0], decider=LocalDecider())
    assert v.action == "allow"
    g = SafetyGate(decider=LocalDecider(), threshold=0.6, platform="windows")
    as_brain_host(monkeypatch, "windows")
    v = asyncio.run(g.assess(parse_line("press enter"), context="Task: send Bob the report", targets=[START_SEARCH[0]]))
    assert v.action == "confirm"


def test_send_shortcuts_still_ask_in_a_search_box(monkeypatch):
    for keys in ("control+return", "alt+s"):
        assert verdict(monkeypatch, f"press {keys}", START_SEARCH[0]).action == "confirm", keys


# ------------------------------------------------------------- editor apps

DOCUMENTS = [
    "notepad.exe",
    "Notepad",
    "WINWORD.EXE",
    "wordpad.exe",
    "EXCEL.EXE",
    "POWERPNT.EXE",
    "onenote.exe",
    "notepad++.exe",
]
CODE_EDITORS = [
    "Code.exe",
    "Code - Insiders.exe",
    "Cursor.exe",
    "devenv.exe",
    "sublime_text.exe",
    "idea64.exe",
    "pycharm64.exe",
    "rider64.exe",
]
CODE_AREAS = [
    el("field", "Editor content;Press Alt+F1 for Accessibility Options."),  # VS Code, Cursor (a Chromium text box)
    el("document", "Text Editor"),  # Visual Studio
    el("document", "Editor for Main.kt"),  # JetBrains
]
BODY = el("document", "Text Editor")  # Notepad's own name for its text area
PAGE = el("document", "Page 1 content")  # Word
AREA = el("field", None, multiline=True)  # a multi-line Edit the client reports as one


@pytest.mark.parametrize("app", DOCUMENTS)
@pytest.mark.parametrize("field", [BODY, PAGE, AREA], ids=["notepad", "word", "multiline"])
@pytest.mark.parametrize("keys", ["enter", "return", "shift+return"])
def test_return_in_a_document_runs_without_asking(monkeypatch, app, field, keys):
    assert windows_app(app) in WINDOWS_EDITOR_APPS
    assert verdict(monkeypatch, f"press {keys}", field, app=app).action == "allow"


@pytest.mark.parametrize("app", CODE_EDITORS)
@pytest.mark.parametrize("field", CODE_AREAS, ids=["monaco", "visual-studio", "jetbrains"])
def test_return_in_a_code_editors_own_area_runs_without_asking(monkeypatch, app, field):
    assert verdict(monkeypatch, "press enter", field, app=app).action == "allow"


@pytest.mark.parametrize("app", CODE_EDITORS)
@pytest.mark.parametrize(
    "field",
    [
        el("document", None),  # unnamed: unsure
        el("field", None, multiline=True),
        el("field", "Chat Input", multiline=True),  # Copilot Chat
        el("field", "Ask Copilot or type / for commands", multiline=True),
        el("document", "Terminal 1, powershell"),
        el("field", "Editor content", dialog="Copilot Chat"),
    ],
)
def test_anything_but_the_code_editor_itself_asks_in_a_code_editor(monkeypatch, app, field):
    assert verdict(monkeypatch, "press enter", field, app=app).action == "confirm"


@pytest.mark.parametrize("app", DOCUMENTS)
@pytest.mark.parametrize(
    "field",
    [
        el("field", "File name"),  # a single-line field in a Save dialog: it submits
        el("field", "Find what"),
        el("document", None, ancestor="Comments"),  # Word's comments pane
        el("document", "Reply"),
        el("field", "Share with", dialog="Share"),
    ],
)
def test_a_form_field_or_a_comment_still_asks_in_a_document_app(monkeypatch, app, field):
    assert verdict(monkeypatch, "press enter", field, app=app).action == "confirm"


@pytest.mark.parametrize(
    "app",
    [
        "WindowsTerminal.exe",
        "cmd.exe",
        "powershell.exe",
        "pwsh.exe",
        "conhost.exe",
        "OUTLOOK.EXE",
        "ms-teams.exe",
        "slack.exe",
        "Discord.exe",
        "WhatsApp.exe",
        "msedge.exe",
        "chrome.exe",
        "firefox.exe",
        "notepad.exe.evil",
        "mynotepad.exe",
        "",
    ],
)
@pytest.mark.parametrize("field", [BODY, AREA, el("document", "Message")], ids=["doc", "area", "message"])
def test_return_in_a_shell_mail_chat_or_browser_still_asks(monkeypatch, app, field):
    assert windows_app(app) not in WINDOWS_EDITOR_APPS
    v = verdict(monkeypatch, "press enter", field, app=app)
    assert v.action == "confirm" and "where Return may send" in v.reason


@pytest.mark.parametrize("keys", ["control+return", "alt+return", "control+shift+return"])
def test_a_chord_still_asks_in_an_editor(monkeypatch, keys):
    assert verdict(monkeypatch, f"press {keys}", BODY, app="notepad.exe").action == "confirm"


def test_a_typed_line_break_still_asks_in_an_editor(monkeypatch):
    assert verdict(monkeypatch, 'type "milk\\neggs"', BODY, app="notepad.exe").action == "confirm"


def test_the_mac_rules_are_unchanged(monkeypatch):
    """A Windows-looking search name on a Mac is still a form field there, and a
    Windows process name lends a Mac nothing."""
    as_brain_host(monkeypatch, "macos")
    g = SafetyGate(decider=FakeDecider({"risk": 0.0}), threshold=0.6, platform="macos")
    for field, app in ((el("field", "Search box"), None), (el("document", "Text Editor"), "notepad")):
        v = asyncio.run(g.assess(parse_line("press return"), targets=[field], app=app))
        assert v.action == "confirm", field


@pytest.mark.parametrize(
    "app, name",
    [
        ("C:\\Windows\\System32\\notepad.exe", "notepad"),
        ("Notepad.EXE", "notepad"),
        ("Code - Insiders.exe", "code - insiders"),
        (None, ""),
        ("notepad", "notepad"),
        ("C:/Tools/notepad++.exe", "notepad++"),
    ],
)
def test_windows_app_names(app, name):
    assert windows_app(app) == name
