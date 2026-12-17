"""PowerShell dynamic invocation bypasses the Windows hard-deny rule.

The call operator with a parenthesized command lookup or a name built from
strings runs a command whose name the gate cannot see, such as Remove-Item.
A name kept in a variable (`& $c`) runs only when the same text gives that
variable one plain literal value, which is then judged in its place
(upstream pull request 1303: `$c='Remove-'+'Item'; & $c` ran unseen).
Ordinary scripts that set the path they call keep working.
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
        r"$python = 'C:\Python313\python.exe'; Set-Location src; & $python build.py",
        r'$exe = "C:\Program Files\Tool\tool.exe"; Set-Location C:\work; & $exe --version',
        "$tool = 'tool.exe'\nAdd-Type -AssemblyName System.Web; & $tool -o out.txt",
        r"$t = 'C:\tools\build.exe'; & ($t) release; &$t clean",
        r"ping 1.1.1.1 && $c",
        r"& (gcm python) -m pip list",
        r"& (Join-Path $root 'bin\tool.exe') --help",
        r"& ('C:\tools\' + 'build.exe') release",
        "remove the old drafts and add a new one",
    ):
        assert not windows_deny(text), text
    assert windows_deny(r'''pwsh -Command "& 'Remove-Item' C:\x"''')


def test_a_call_on_a_variable_with_no_known_value_is_denied():
    for text in (
        r"$c='Remove-'+'Item'; & $c C:\x",  # built from strings (upstream pull request 1303)
        r"$c='Remove-Item'; & $c C:\x",  # a literal that names a denied command
        r"$c = 'cmd.exe'; & $c /c del C:\x",  # judged with its arguments
        r"${c} = 'Stop-Process'; & ${c} -Name x",
        r"$global:c = 'iex'; & $c 'x'",
        r"Set-Location src; & $python build.py",  # no value in the text
        r"& $env:ComSpec /c dir",
        r"Get-ChildItem | ForEach-Object { & $_ }",
        r"Get-Command Remove-Item -OutVariable c; & $c C:\x",  # set another way
        r"Set-Variable c Remove-Item; & $c C:\x",
        r"$c = 'notepad.exe'; $c += ' x'; & $c",
        r"$c = 'rm'; & $c x; $c = 'notepad.exe'; & $c",  # two values
        r"$c = Read-Host; & $c",
        r"$c = $d; & $c",
    ):
        assert windows_deny(text), text
