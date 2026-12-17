"""Regression tests for defects found reviewing the worker before release.
Each test names the defect it pins down."""


def test_the_default_report_never_keeps_typed_digits_or_key_names():
    """task_report.safe_step kept every bare number of a line, also the ones
    that were typed text (`type 4821`, the 5678 of `type "card 1234 5678"`) or
    a key name (`press 5`), although the default report says typed text and
    key names are left out."""
    from freefall_pc.features.task_report import safe_step
    for line in ("type 4821", 'type "card 1234 5678 9012"', 'type #3 "pin 4821"', 'say "call 555 0100"',
                 'circle 10 20 5 "step 2 of 3 4821"'):
        assert not any(n in safe_step(line) for n in ("4821", "5678", "9012", "555", "0100")), line
    assert safe_step("press 5") == "press (text left out)"
    assert safe_step("hold 7") == "hold (text left out)"
    # Coordinates and element numbers stay: they are what makes a report useful.
    assert safe_step("click 10 20") == "click 10 20"
    assert safe_step("scroll 10 20 0 -3") == "scroll 10 20 0 -3"
    assert safe_step('type #3 "pin 4821"') == "type #3 (text left out)"
    assert safe_step('point #12 "Save button"') == "point #12 (text left out)"
    assert safe_step('circle 10 20 5 "step 2"') == "circle 10 20 5 (text left out)"
