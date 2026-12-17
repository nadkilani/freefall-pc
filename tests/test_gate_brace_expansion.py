"""Bash brace expansion turns {rm,-rf} into rm -rf.

The hard-deny normalizer did not expand simple comma brace groups, so the
comma hid the command and its flags.
"""

from freefall.safety.gate import DENY_TEXT, normalize_for_deny


def test_brace_expanded_dangerous_commands_are_denied():
    for text in (
        "{rm,-rf} /tmp/proof",
        "{rm,-rf,--no-preserve-root} /",
        "{dd,if=/dev/zero,of=/tmp/proof}",
        "{sudo,ls}",
        "{mkfs.ext4,/dev/disk2}",
        "{'rm',-rf} /tmp/proof",
        "{r\\m,-rf} /tmp/proof",
        "cd /tmp && {sudo,-n,true}",
    ):
        assert DENY_TEXT.search(normalize_for_deny(text)), text


def test_brace_expanded_safe_commands_are_allowed():
    for text in (
        "echo {a,b}",
        "printf '%s\\n' {one,two}",
        "git status",
        "mkdir -p src/{api,web,docs}",
        "cp config.{json,bak}",
        '{"name": "freefall", "rm": "-rf"}',
        "Use {first,second} placeholders in the template",
        "function f() { echo hi; }",
        "C:\\Users\\me\\{a,b}.txt",
    ):
        assert not DENY_TEXT.search(normalize_for_deny(text)), text


def test_unclosed_brace_groups_up_to_the_type_cap_stay_fast():
    import time

    from freefall.commands import MAX_TYPE_CHARS

    for unit in ("{a,", "{", "{a,b", "a,"):
        text = "{" + (unit * MAX_TYPE_CHARS)[: MAX_TYPE_CHARS - 1]
        best = float("inf")
        for _ in range(5):
            t0 = time.perf_counter()
            DENY_TEXT.search(normalize_for_deny(text))
            best = min(best, time.perf_counter() - t0)
        assert best < 0.02, (unit, best)
