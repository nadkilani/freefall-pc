"""dd accepts its flags in any order, and of= alone writes data too.

The hard-deny rule used to match only `dd` followed immediately by `if=`,
so `dd of=... if=...` and `dd bs=... if=...` were allowed.
"""

from freefall.safety.gate import DENY_TEXT, normalize_for_deny


def test_dd_flags_before_if_or_of_are_denied():
    for text in (
        "dd of=/tmp/proof.bin if=/tmp/src.bin",
        "dd bs=1 if=/tmp/src.bin of=/tmp/proof.bin",
        "dd if=/tmp/src.bin of=/tmp/proof.bin",
        "dd of=/dev/sda",
        "dd --iflag=fullblock if=/tmp/src.bin of=/tmp/proof.bin",
        "dd count=1 dd if=/dev/zero of=/tmp/proof.bin",
        "cd /tmp && dd status=progress of=/dev/disk2 if=x.img",
    ):
        assert DENY_TEXT.search(normalize_for_deny(text)), text


def test_dd_without_if_or_of_is_allowed():
    for text in (
        "dd --version",
        "dd --help",
        "add if= value",
        "middle of= text",
        "add the dd/mm/yyyy date, if needed",
        "the odd one out of the list",
        "Odd if=1 of=2 values",
        "copy notes.txt to /tmp/backup",
        "git add . && git commit -m 'wip'",
    ):
        assert not DENY_TEXT.search(normalize_for_deny(text)), text


def test_dd_repeated_up_to_the_type_cap_stays_fast():
    import time

    from freefall.commands import MAX_TYPE_CHARS

    for unit in ("dd ", " dd x", "dd if"):
        text = (unit * MAX_TYPE_CHARS)[:MAX_TYPE_CHARS]
        best = float("inf")
        for _ in range(5):
            t0 = time.perf_counter()
            DENY_TEXT.search(text)
            best = min(best, time.perf_counter() - t0)
        assert best < 0.005, (unit, best)
