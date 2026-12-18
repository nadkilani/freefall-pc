import pytest
from freefall_pc.features.playbooks import match, validate

BUTTON = {"n": 8, "title": "Add star", "role": "button", "enabled": True}
REQ = {"vendor": "controls", "mode": "background", "task": "Click Add star", "app": "Practice"}


def test_require_unique_enabled_named_control_and_original_role():
    assert match("Click Add star.", "", [BUTTON]) == ("Add star", "button")
    assert match("Tap Add star", "button", [BUTTON]) == ("Add star", "button")
    assert match("Click Add star", "button", [BUTTON, BUTTON | {"n": 9}]) is None
    for change in ({"role": "tab"}, {"secure": True}, {"enabled": False}, {"title": "Add stars"}):
        assert match("Click Add star", "button", [BUTTON | change]) is None
    assert match("Click Add tsar", "", [BUTTON]) is None


@pytest.mark.parametrize("edit", [{"mode":"drive"}, {"vendor":"gemini"}, {"app":""}, {"live":{"enabled":True}},
                                  {"task":"Type a password"}, {"routine":{"name":"another"}}])
def test_never_teach_freeform_input_or_remote_tasks(edit):
    with pytest.raises(ValueError):
        validate("button", REQ | edit)
