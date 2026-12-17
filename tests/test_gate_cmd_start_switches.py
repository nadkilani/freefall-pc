"""cmd.exe start accepts switches between an empty title and the program."""

from freefall.safety.gate import windows_deny


def test_cmd_start_switches_before_destructive_program_are_denied():
    for text in (
        'start "" /b format c: /q',
        'start "" /wait format c: /q',
        'start /b "" format.com c: /q',
        'start "" /min shutdown /s /t 0',
        'start "" /b vssadmin delete shadows /all /quiet',
        "start \"\" /b reg delete HKCU\\Software\\X /f",
        'cmd /c start "" /b format c: /q',
        'powershell -c "start /b format c: /q"',
        'start /d "C:\\Program Files" /wait del C:\\tmp\\proof',
        "start 'title' /high rd /s /q C:\\tmp\\proof",
    ):
        assert windows_deny(text), text


def test_ordinary_cmd_start_is_allowed():
    for text in (
        "start chrome https://example.com",
        'start "" notepad C:\\tmp\\notes.txt',
        "start /wait notepad",
        "start /b /min notepad",
        "start a new task",
        'start "My report" notepad C:\\tmp\\report.txt',
        "start /d C:\\src /b npm test",
        "Start the meeting at 10 and format the notes",
        "please start /wait for the build",
        "C:\\Users\\me\\start\\notes.txt",
    ):
        assert not windows_deny(text), text


def test_start_titles_and_switches_up_to_the_type_cap_stay_fast():
    import time

    from freefall.commands import MAX_TYPE_CHARS
    from freefall.safety.gate import WINDOWS_DENY_TEXT

    for unit in ('start "" ', "start /b ", ' ""', " /b", ' "x', " /d x", 'start "'):
        text = ("start" + unit * MAX_TYPE_CHARS)[:MAX_TYPE_CHARS]
        best = float("inf")
        for _ in range(5):
            t0 = time.perf_counter()
            WINDOWS_DENY_TEXT.search(text)
            best = min(best, time.perf_counter() - t0)
        assert best < 0.01, (unit, best)
