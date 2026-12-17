"""PowerShell's call operator on a name joined from quoted pieces (upstream
pull request 1694): `& ('Re'+'move-Item') x` runs Remove-Item, but the
Windows deny patterns read the first quote as the end of the command. The
joined name is put back into the line and the whole line is checked, so a
command the patterns match only with its arguments is caught too."""

import pytest

from freefall.safety.gate import windows_deny

JOINED = [
    "& ('Re'+'move-Item') C:\\x",
    '& ("re"+"g") delete HKCU\\x /f',
    "& ('ta'+'skkill') /f /im x",
    "& ('vss'+'admin') delete shadows",
    "& ('i'+'ex') 'x'",
    "&( 'Remove-' + \"Item\" ) -Recurse C:\\x",
    "cd C:\\; & ('Re'+'move'+'-Item') x",
]


@pytest.mark.parametrize("text", JOINED)
def test_a_joined_command_name_is_checked_with_its_arguments(text):
    assert windows_deny(text), text


@pytest.mark.parametrize(
    "text",
    [
        # The name is allowed with these arguments: only the line decides.
        "& ('re'+'g') query HKCU\\x",
        "& ('note'+'pad') a.txt",
        "& ('Get-'+'ChildItem') C:\\",
        # Not a call: a string joined in prose or an expression.
        'echo ("a"+"b")',
        "Write-Host ('Re'+'move-Item')",
    ],
)
def test_ordinary_lines_stay_allowed(text):
    assert not windows_deny(text), text
