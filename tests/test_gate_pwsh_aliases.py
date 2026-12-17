"""PowerShell aliases for Stop-Process bypass the Windows hard-deny rule.

Microsoft's Stop-Process documentation lists spps (all platforms) and kill
(Windows) as aliases. The gate denied Stop-Process but allowed both aliases.
kill counts only with an id, a switch or a variable after it, so prose that
starts with the word stays allowed.
"""

from freefall.safety.gate import windows_deny


def test_stop_process_aliases_are_denied():
    for text in (
        'pwsh -Command "spps -Id 1"',
        'pwsh -Command "kill -Id 1"',
        'powershell -Command "kill 1"',
        'pwsh -Command "kill -Name notepad"',
        "spps -Id 1",
        "kill -Id 1",
        "kill $pid",
        "Get-Process notepad; kill -Name notepad -Force",
        "kill.exe -9 1234",
    ):
        assert windows_deny(text), text


def test_stop_process_alias_words_in_ordinary_text_stay_allowed():
    for text in (
        "kill the process",
        "Killer 5 tips",
        "Kill the lights at 10",
        "skill -Id 1",
        'pwsh -Command "Write-Output kill"',
        'pwsh -Command "Get-Process notepad"',
        "the spps alias stops a process",
        "C:\\games\\kill\\save.dat",
    ):
        assert not windows_deny(text), text
    assert windows_deny('pwsh -Command "Stop-Process -Id 1"')
