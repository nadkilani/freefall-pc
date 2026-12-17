"""cmd.exe set variables and delayed expansion can spell a destructive command."""

from freefall.safety.gate import windows_deny


def test_cmd_variable_and_delayed_expansion_are_denied():
    for text in (
        'cmd /v:on /c "set x=del&!x! /q C:\\tmp\\proof"',
        'cmd /v:on /c "set "x=rd /s /q" & !x! C:\\tmp\\proof"',
        'cmd /v:on /c "set x=erase&!x! /q C:\\tmp\\proof"',
        'cmd /v:on /c "set x=vssadmin delete shadows /all&!x!"',
        "set x=del\n%x% /q C:\\tmp\\proof",
        "set x=erase\n%x% /q C:\\tmp\\proof",
        'set "x=format c: /q"\n%x%',
    ):
        assert windows_deny(text), text


def test_ordinary_set_variables_are_allowed():
    for text in (
        "set x=hello & echo %x%",
        "cmd /v:on /c \"set x=dir&!x!\"",
        "set x=Get-ChildItem & %x% C:\\tmp",
        "echo !PATH!",
        "set x=copy & %x% a.txt b.txt",
    ):
        assert not windows_deny(text), text


def test_ordinary_text_with_set_and_percent_signs_is_allowed():
    for text in (
        "set the table for six people",
        "Set-Location C:\\src; npm test",
        "echo %PATH% & set",
        "sales are up 5% and costs 3%",
        "set PATH=%PATH%;C:\\tools & echo %PATH%",
        "C:\\Users\\me\\set\\del.txt.bak",
        "!important note! please delete nothing",
    ):
        assert not windows_deny(text), text


def test_an_expansion_too_long_to_check_is_refused_and_fast():
    import time

    from freefall.commands import MAX_TYPE_CHARS

    value = "x" * 600
    uses = "%v%" * ((MAX_TYPE_CHARS - 20 - len(value)) // 3)
    text = f"set v={value}%v%%v%\n{uses}"[:MAX_TYPE_CHARS]
    t0 = time.perf_counter()
    assert windows_deny(text)
    assert time.perf_counter() - t0 < 0.5
    for unit in ("set x=", "set x=a&%x%", "%x%", "!x!", "set "):
        text = (unit * MAX_TYPE_CHARS)[:MAX_TYPE_CHARS]
        best = float("inf")
        for _ in range(3):
            t0 = time.perf_counter()
            windows_deny(text)
            best = min(best, time.perf_counter() - t0)
        assert best < 0.05, (unit, best)
