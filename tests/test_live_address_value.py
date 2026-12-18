"""LIST_ADDRESS_VALUE: the browser's address bar may be listed without the
page's address, which the model took for "the link" to open."""

import pytest

from freefall.live import resolve
from freefall.live.resolve import address_bar, list_line


def el(role, title, value=None):
    c = {"role": role, "title": title, "x": 100, "y": 50, "w": 600, "h": 30}
    if value is not None:
        c["value"] = value
    return c


EDGE = el("field", "Address and search bar", "C:/Users/me/AppData/Local/Temp/page.html")
FIREFOX = el("combobox", "Search with Google or enter address", "file:///C:/Users/me/page.html")
WEB = el("field", "Address and search bar", "example.com/docs?page=2")
FORM = el("field", "Address", "12 Main St")
EMAIL = el("field", "Email address", "me@example.com")
SEARCHING = el("field", "Address and search bar", "cheap flights to rome")
NAME = el("field", "Name", "example.com")


def test_only_an_address_bar_showing_an_address_is_one():
    assert address_bar(EDGE) and address_bar(FIREFOX) and address_bar(WEB)
    assert not address_bar(FORM) and not address_bar(SEARCHING) and not address_bar(NAME)
    assert not address_bar(el("button", "Address", "example.com"))
    assert not address_bar(el("field", "Address and search bar"))


def test_by_default_the_address_bar_is_listed_without_its_value():
    assert resolve.LIST_ADDRESS_VALUE is False
    assert list_line(34, EDGE) == '#34 field "Address and search bar"'


def test_on_every_value_is_listed(monkeypatch):
    monkeypatch.setattr(resolve, "LIST_ADDRESS_VALUE", True)
    assert list_line(34, EDGE) == '#34 field "Address and search bar" = "C:/Users/me/AppData/Local/Temp/page.html"'


@pytest.mark.parametrize("bar", [EDGE, FIREFOX, WEB])
def test_off_the_address_bar_is_listed_without_its_value(monkeypatch, bar):
    monkeypatch.setattr(resolve, "LIST_ADDRESS_VALUE", False)
    line = list_line(34, bar)
    assert " = " not in line and line.startswith("#34 ") and resolve.element_name(bar) in line


def test_off_every_other_value_stays(monkeypatch):
    monkeypatch.setattr(resolve, "LIST_ADDRESS_VALUE", False)
    assert list_line(1, FORM) == '#1 field "Address" = "12 Main St"'
    assert list_line(2, SEARCHING).endswith('= "cheap flights to rome"')
    assert list_line(3, NAME).endswith('= "example.com"')


def test_off_a_text_line_that_repeats_the_address_is_not_listed(monkeypatch):
    from freefall.live.resolve import ScreenList

    address = "file:///C:/Users/me/AppData/Local/Temp/jm-live-apps"
    bar = el("combobox", "Search with Google or enter address", address)
    again = dict(el("text", address), y=90)
    cut = dict(el("text", address[:40]), y=130)
    page = dict(el("text", "Jump Master test page"), y=200)
    link = dict(el("link", "Jump to the end"), y=240)
    monkeypatch.setattr(resolve, "LIST_ADDRESS_VALUE", True)
    shown, _ = ScreenList().build([bar, again, cut, page, link])
    assert shown.count(address[:40]) == 3
    monkeypatch.setattr(resolve, "LIST_ADDRESS_VALUE", False)
    text, entries = ScreenList().build([bar, again, cut, page, link])
    assert "file:///" not in text and len(entries) == 3
    assert 'text "Jump Master test page"' in text and 'link "Jump to the end"' in text
