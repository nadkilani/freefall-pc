"""Quoted Windows executable paths with spaces bypass the hard-deny list.

The Windows pattern allowed an unquoted path before the command, so a quoted
path such as "C:\\Program Files\\PowerShell\\7\\pwsh.exe" was missed.
"""

from freefall.safety.gate import WINDOWS_DENY_TEXT, windows_deny


def test_quoted_executable_paths_are_denied():
    for text in (
        '& "C:\\\\Program Files\\\\PowerShell\\\\7\\\\pwsh.exe" -enc SQBFAFgA',
        '& "C:\\\\Program Files\\\\PowerShell\\\\7\\\\pwsh.exe" -NoProfile -EncodedCommand SQBFAFgA',
        '"C:\\\\Program Files\\\\PowerShell\\\\7\\\\pwsh.exe" -enc SQBFAFgA',
        'cmd /c "C:\\\\Program Files\\\\Git\\\\usr\\\\bin\\\\rm.exe" -rf C:\\\\x',
        'cmd /c "C:\\\\Program Files\\\\Git\\\\usr\\\\bin\\\\del.exe" C:\\\\x',
    ):
        assert windows_deny(text), text
        assert WINDOWS_DENY_TEXT.search(text), text


def test_quoted_safe_executable_paths_are_allowed():
    for text in (
        '& "C:\\\\Program Files\\\\PowerShell\\\\7\\\\pwsh.exe" -File build.ps1',
        'cmd /c "C:\\\\Program Files\\\\Git\\\\usr\\\\bin\\\\git.exe" status',
        'Get-Content "C:\\\\Program Files\\\\app\\\\readme.txt"',
        'Start-Process "C:\\\\Program Files\\\\app\\\\app.exe"',
        'notepad "C:\\Users\\me\\My Documents\\del notes.txt"',
        'copy "C:\\My Files\\report.docx" D:\\backup',
        '"Delete the old drafts" is on my list',
        "I said 'remove the item' yesterday",
    ):
        assert not windows_deny(text), text


def test_quoted_paths_up_to_the_type_cap_stay_fast():
    import time

    from freefall.commands import MAX_TYPE_CHARS

    for unit in ('"\\', "'\\", '"a b\\', ';"x/', '" '):
        text = (unit * MAX_TYPE_CHARS)[:MAX_TYPE_CHARS]
        best = float("inf")
        for _ in range(5):
            t0 = time.perf_counter()
            windows_deny(text)
            best = min(best, time.perf_counter() - t0)
        assert best < 0.01, (unit, best)
