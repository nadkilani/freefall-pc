"""PowerShell's Clear-Content and Clear-Item empty a file the way del removes it.

Only the full cmdlet names count: the aliases clc and cli would hard-deny
prose ("CLI tools are great") and MATLAB's clc, and Set-Content is ordinary
file writing.
"""

from freefall.safety.gate import windows_deny


def test_powershell_content_wipe_is_denied():
    for text in (
        "Clear-Content C:\\tmp\\proof",
        "Clear-Content -Path C:\\tmp\\proof -Force",
        "Clear-Item C:\\tmp\\proof",
        "Get-ChildItem C:\\tmp\\*.log | Clear-Content",
        "powershell -c \"Clear-Content C:\\tmp\\proof\"",
        "cmd /c \"clear-item C:\\tmp\\proof\"",
    ):
        assert windows_deny(text), text


def test_other_content_commands_are_allowed():
    for text in (
        "Get-Content C:\\tmp\\proof",
        "Add-Content C:\\tmp\\proof 'line'",
        "Set-Content C:\\tmp\\proof 'hello'",
        "Get-Content C:\\tmp\\a | Set-Content C:\\tmp\\b",
        "Set-ItemProperty -Path 'HKCU:\\Software\\X' -Name Y -Value 1",
        "echo Clear-Content C:\\tmp\\proof",
        "sc query spooler",
        "CLI tools are great",
        "cli --help",
        "clc; clear all",
        "clear the item list before the meeting",
    ):
        assert not windows_deny(text), text
