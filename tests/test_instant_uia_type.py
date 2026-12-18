"""Zero-latency UIA single-field typing fast-path in instant.py."""

from __future__ import annotations

from freefall import instant


ELEMENTS = {
    1: {"role": "field", "placeholder": "Search", "x": 10, "y": 10, "w": 200, "h": 28},
    2: {"role": "AXTextField", "title": "Email", "x": 10, "y": 50, "w": 200, "h": 28},
    3: {"role": "field", "title": "Notes", "x": 10, "y": 90, "w": 200, "h": 28},
    4: {"role": "field", "title": "Notes", "x": 10, "y": 130, "w": 200, "h": 28},
    5: {"role": "field", "title": "Readonly", "enabled": False, "x": 10, "y": 170, "w": 200, "h": 28},
    6: {"role": "button", "title": "Export", "x": 10, "y": 210, "w": 80, "h": 28},
}


def test_matches_unambiguous_text_field():
    i1 = instant.match_type_element("type hello world in Search", ELEMENTS)
    assert i1 is not None and i1.kind == "type_element" and i1.text == "hello world" and i1.target == "Search"
    assert instant.resolve_text_field(i1.target, ELEMENTS) == 1

    i2 = instant.match_type_element('please enter "alice@example.com" into the Email field', ELEMENTS)
    assert i2 is not None and i2.text == "alice@example.com" and i2.target == "Email"
    assert instant.resolve_text_field(i2.target, ELEMENTS) == 2


def test_rejects_ambiguous_disabled_button_and_multistep_phrases():
    assert instant.match_type_element("type hi in Notes", ELEMENTS) is None  # 2 fields named Notes
    assert instant.match_type_element("type hi in Readonly", ELEMENTS) is None  # disabled
    assert instant.match_type_element("type hi in Export", ELEMENTS) is None  # button, not text field
    assert instant.match_type_element("type hello in Search and press enter", ELEMENTS) is None  # multi-step
    assert instant.match_type_element("type hello and goodbye in Search", ELEMENTS) is None  # conjunction


def test_re_resolution_tracks_shifted_field_id():
    shifted = {
        11: {"role": "field", "placeholder": "Search", "x": 10, "y": 10, "w": 200, "h": 28},
    }
    intent = instant.match_type_element("type quarterly report in Search", ELEMENTS)
    assert intent is not None
    assert instant.resolve_text_field(intent.target, shifted) == 11
