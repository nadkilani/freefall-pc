"""Instant's press path routed every chord through a '+'->' ' replace and re-joined
with "+".join(words), which silently dropped a requested literal plus: the shared
parse_combo owns the trailing-"++" syntax, so "press cmd++" must yield cmd+"."""

import pytest

from freefall.commands import Command, parse_line
from freefall.instant import match, plan


def test_press_cmd_plus_plus_types_the_literal_plus():
    intent = match("press cmd++", app="Safari", platform="macos")
    assert intent is not None and intent.keys == ("cmd", "+")


def test_space_separated_chords_still_parse():
    intent = match("press cmd shift t", app="Safari", platform="macos")
    assert intent is not None and intent.keys == ("cmd", "shift", "t")


def test_plus_separated_chords_still_parse():
    intent = match("press cmd+t", app="Safari", platform="macos")
    assert intent is not None and intent.keys == ("cmd", "t")


@pytest.mark.parametrize(
    "chord, expected",
    [
        ("Ctrl++", ("control", "+")),
        ("ctrl + c", ("control", "c")),
        ("ctrl plus", ("control", "+")),
        ("plus", ("+",)),
        ("comma", (",",)),
        ("ctrl+,", ("control", ",")),
        ("backtick", ("`",)),
        ("shift+grave", ("shift", "`")),
    ],
)
def test_a_planned_press_parses_back_to_the_same_keys(chord, expected):
    intent = match("press " + chord, platform="windows")
    assert intent is not None and intent.keys == expected
    (line,) = plan(intent, 640, 400)
    cmd = parse_line(line)
    assert isinstance(cmd, Command) and cmd.args["keys"] == list(expected)
