"""Zero-latency UIA in-app search fast-path in instant.py."""

from __future__ import annotations

from freefall import instant


def test_matches_explicit_search_field_and_named_search_box():
    els_explicit = {
        1: {"role": "AXSearchField", "placeholder": "Filter", "x": 10, "y": 10, "w": 200, "h": 28},
        2: {"role": "field", "title": "Notes", "x": 10, "y": 50, "w": 200, "h": 28},
    }
    i1 = instant.match_search_element("search for quarterly report", els_explicit)
    assert i1 is not None and i1.kind == "search_element" and i1.text == "quarterly report"
    assert instant.resolve_search_field(els_explicit) == 1

    els_named = {
        3: {"role": "field", "placeholder": "Search messages", "x": 10, "y": 10, "w": 200, "h": 28},
        4: {"role": "button", "title": "Search", "x": 220, "y": 10, "w": 60, "h": 28},
    }
    i2 = instant.match_search_element('please look up "invoice 2026"', els_named)
    assert i2 is not None and i2.text == "invoice 2026"
    assert instant.resolve_search_field(els_named) == 3


def test_rejects_ambiguous_disabled_and_cross_app_searches():
    two_searches = {
        1: {"role": "field", "placeholder": "Search mail", "x": 10, "y": 10, "w": 200, "h": 28},
        2: {"role": "field", "placeholder": "Search contacts", "x": 10, "y": 50, "w": 200, "h": 28},
    }
    assert instant.match_search_element("search for Alex", two_searches) is None

    disabled = {1: {"role": "AXSearchField", "placeholder": "Search", "enabled": False, "x": 10, "y": 10, "w": 200, "h": 28}}
    assert instant.match_search_element("search for Alex", disabled) is None

    single = {1: {"role": "AXSearchField", "placeholder": "Search", "x": 10, "y": 10, "w": 200, "h": 28}}
    assert instant.match_search_element("search for cats on Google", single) is None
    assert instant.match_search_element("search for cats and click the first result", single) is None
