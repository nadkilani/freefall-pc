"""Windows gate cases from the original project's 0.3.0 release that make
Freefall ask more: PowerShell's encoded command with its value after a colon
is denied, and changes that lower Microsoft Defender's protection ask.

The release also denies an invisible mark before a command and lets prose
such as "please start rm work" through; neither is ported here (the first
changes verdicts the Rust gate's parity fixture pins, the second is laxer)."""

import pytest
from brain_host import as_brain_host

from freefall.commands import Command
from freefall.safety.gate import DEFENDER_REASON, SafetyGate, windows_asks, windows_deny


def _verdict(monkeypatch, text, platform="windows"):
    as_brain_host(monkeypatch, platform)
    return SafetyGate(platform=platform).rule_check(Command("type", {"text": text}, raw=""))


@pytest.mark.parametrize(
    "text",
    [
        "powershell -enc:SQBFAFgA",
        "powershell -EncodedCommand:SQBFAFgA",
        "powershell -e:SQBFAFgA",
        'powershell -"enc":SQBFAFgA',
        "pwsh -NoProfile -ec:SQBFAFgA",
        "cmd /c start /b powershell -enc:SQBFAFgA",
        # Already denied before, kept as they were.
        "powershell -enc SQBFAFgA",
        'powershell -"enc" SQBFAFgA',
        "Set-MpPreference -DisableRealtimeMonitoring $true",
        "Add-MpPreference -ExclusionPath C:\\x",
    ],
)
def test_an_encoded_command_with_a_colon_is_denied(monkeypatch, text):
    assert windows_deny(text), text
    v = _verdict(monkeypatch, text)
    assert v is not None and v.action == "deny", (text, v)


@pytest.mark.parametrize(
    "text",
    [
        "Set-MpPreference -MAPSReporting 0",
        "Set-MpPreference -PUAProtection 0",
        "Set-MpPreference -PUAProtection Disabled",
        "Set-MpPreference -EnableControlledFolderAccess Disabled",
        "Set-MpPreference -SubmitSamplesConsent NeverSend",
        "Set-MpPreference -HighThreatDefaultAction Allow",
        "Set-MpPreference -SevereThreatDefaultAction 6",
        "Add-MpPreference -AttackSurfaceReductionOnlyExclusions C:\\x",
        "Add-MpPreference -ControlledFolderAccessAllowedApplications C:\\x.exe",
        'reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows Defender" /v DisableAntiSpyware /t REG_DWORD /d 1 /f',
        'Set-ItemProperty -Path "HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows Defender" -Name DisableAntiSpyware -Value 1',
        'New-ItemProperty -Path "HKLM:\\SOFTWARE\\Microsoft\\Windows Defender\\Features" -Name TamperProtection -Value 0',
        "Invoke-CimMethod -Namespace root/Microsoft/Windows/Defender -ClassName MSFT_MpPreference -MethodName Set",
        "wmic /namespace:\\\\root\\Microsoft\\Windows\\Defender path MSFT_MpPreference call Set",
        "sc stop WinDefend",
        "sc config WinDefend start= disabled",
        "Stop-Service WinDefend",
        "Set-Service -Name WinDefend -StartupType Disabled",
        "net stop WinDefend",
        # Spelled past cmd's escapes, or behind an invisible mark.
        "s^c st^op WinDefend",
        "\u200bnet stop WinDefend",
        "Set-Mp\u00adPreference -MAPSReporting 0",
    ],
)
def test_changes_to_microsoft_defender_ask(monkeypatch, text):
    assert windows_asks(text), text
    v = _verdict(monkeypatch, text)
    assert v is not None and (v.action, v.reason) == ("confirm", DEFENDER_REASON), (text, v)


@pytest.mark.parametrize(
    "text",
    [
        # The release asks for these; this gate denied them before and still does.
        "Set-MpPreference -DisableRealtimeMonitoring $false",
        "Set-MpPreference -DisableRealtimeMonitoring 0",
        "Set-MpPreference -DefinitionUpdatesChannel Broad",
        "Set-MpPreference -SignatureUpdateInterval 4 -Debug",
    ],
)
def test_defender_switches_that_were_denied_stay_denied(monkeypatch, text):
    v = _verdict(monkeypatch, text)
    assert v is not None and v.action == "deny", (text, v)


@pytest.mark.parametrize(
    "text",
    [
        "Set-MpPreference -MAPSReporting 0; freefall run --live --yes-live x",
        "sc stop WinDefend && freefall run --yes-live x",
    ],
)
def test_a_defender_change_never_softens_the_agent_deny(monkeypatch, text):
    v = _verdict(monkeypatch, text)
    assert v is not None and v.action == "deny", (text, v)


@pytest.mark.parametrize(
    "text",
    [
        "Get-MpPreference",
        "Get-Service WinDefend",
        "Remove-MpPreference -ExclusionPath C:\\x",
        "reg add HKCU\\Software\\Acme /v x /d 1",
        "sc query WinDefend",
        "Start-Process notepad",
        "powershell -File build.ps1 -e prod",
        "powershell -ExecutionPolicy:Bypass -File build.ps1",
        "Windows Defender keeps this PC safe",
    ],
)
def test_ordinary_windows_text_still_passes(monkeypatch, text):
    assert not windows_asks(text) and not windows_deny(text), text
    assert _verdict(monkeypatch, text) is None, text


@pytest.mark.parametrize("platform", ["macos", "linux"])
def test_defender_text_asks_only_for_a_windows_client(monkeypatch, platform):
    assert _verdict(monkeypatch, "sc stop WinDefend", platform) is None
