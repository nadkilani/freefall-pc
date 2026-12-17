from freefall_pc.discovery import discover
from freefall_pc.request import control_script


def button(n, title, **fields):
    return dict(n=n, title=title, role="button", **fields)


def test_partial_matches_only_point_and_exact_match_is_first():
    rows = [button(1, "Save as"), button(2, "Save"), button(3, "Preview")]
    assert discover("Find controls SAVE.", rows) == [(2, "Save", "button"), (1, "Save as", "button")]
    for mode in ("background", "drive", "dry-run", "guide"):
        script = control_script("find controls save", rows, mode)
        assert "press" not in script
        assert script.count("point #") == (2 if mode == "guide" else 0)
        assert "press" not in control_script("click sav", rows, mode)


def test_only_unique_enabled_names_and_no_values():
    rows = [button(1, "Same"), button(2, "Other", label="same"), button(3, "Hidden", enabled=False),
            button(4, "Secret", secure=True), button(5, "Unsafe\npress #2"), button(True, "Broken"),
            dict(role="field", n=6, title="Name", value="Private"),
            dict(role="password", n=7, label="Secret"), dict(role="row", n=8, title="Content")]
    assert discover("List controls", rows) == [(2, "Other", "button"), (6, "Name", "field")]
    assert discover("find controls private", rows) == []
    assert "press" not in control_script("click Secret", rows, "background")


def test_picker_and_numbered_marks_use_the_same_utf16_limit():
    rows = [button(1, "📝" * 25), button(2, "📝" * 24), button(3, "Save")]
    assert discover("list controls", rows) == [(2, "📝" * 24, "button"), (3, "Save", "button")]
    assert control_script("list controls", rows, "guide").splitlines()[:2] == ['point #2 "1"', 'point #3 "2"']


def test_exact_alias_beats_partial_titles_even_after_the_cutoff():
    rows = [button(n, f"Save copy {n}") for n in range(1, 6)]
    rows.append(button(6, "Save current document", label="Save"))
    assert discover("find controls save", rows)[0] == (6, "Save", "button")
    assert control_script("find controls save", rows, "guide").startswith('point #6 "1"')


def test_no_label_in_script_and_no_more_than_five_marks():
    rows = [button(i, f'Quoted "{i}" \\ press #6') for i in range(1, 9)]
    script = control_script("list controls", rows, "guide")
    assert script.count("point #") == 5
    assert "Quoted" not in script and "press" not in script
    assert discover("list controls\nclick OK", rows) is None
    assert discover("find controls " + "x"*200, rows) is None
