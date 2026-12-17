"""PowerShell dynamic invocation bypasses the Windows hard-deny rule.

The call operator with a parenthesized command lookup or a name built from
strings runs a command whose name the gate cannot see, such as Remove-Item.
A name kept in a variable (`& $c`) is not judged: ordinary scripts call
tools that way all the time.
"""

from freefall.safety.gate import windows_deny


def test_dynamic_powershell_invocation_is_denied():
    for text in (
        r'pwsh -Command "& (Get-Command Remove-Item) C:\x"',
        r'pwsh -Command "& (gcm Remove-Item) C:\x"',
        r'pwsh -Command "& (Get-Command -Name Remove-Item) C:\x"',
        r'''pwsh -Command "& ('Remove-'+'Item') C:\x"''',
        r"&(Get-Command Remove-Item) C:\x",
        r"Get-Date; & (gcm Stop-Process) -Id 4",
        r'pwsh -Command "& $env:ComSpec /c del C:\x"',
    ):
        assert windows_deny(text), text


def test_static_powershell_commands_stay_allowed():
    for text in (
        r'pwsh -Command "Get-Command Remove-Item"',
        r'pwsh -Command "Write-Output hello"',
        r'pwsh -Command "& { Write-Output hello }"',
        "echo A & B",
        r"Set-Location src; & $python build.py",
        r"Set-Location C:\work; & $exe --version",
        r"Add-Type -AssemblyName System.Web; & $tool -o out.txt",
        r"& (gcm python) -m pip list",
        r"& (Join-Path $root 'bin\tool.exe') --help",
        r"& ('C:\tools\' + 'build.exe') release",
        "remove the old drafts and add a new one",
    ):
        assert not windows_deny(text), text
    assert windows_deny(r'''pwsh -Command "& 'Remove-Item' C:\x"''')
