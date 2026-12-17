"""Regenerate the Rust gate's parity fixture from today's Python gate.

clients/brain/gate/tests/fixtures/gate_cases.json holds the Python gate's
answers for a fixed corpus (texts, probes, fuzz texts, rule cases, code point
sweeps). The generator that first wrote it lives in the upstream dev repo;
this script keeps the corpus as it is and re-runs every case through the
Python gate here, with the per-case evaluation of
tests/test_gate_parity_fixture.py, then rewrites the expected answers. It
also rewrites clients/brain/gate/src/pypatterns.rs from the Python patterns.

The fixture is written one entry per line, in the corpus's own order, so a
diff shows only the cases whose answer changed. Every changed case is
printed, marked "stricter" or "LAXER"; a laxer case means a gate change let
something through that was denied or asked before and needs review.

After running it, run `cargo test -p freefall-gate --test parity` from
clients/: cases where Python is now stricter than Rust are printed there and
go in clients/brain/gate/tests/pending_rust.json with the upstream pull
request number.

Usage: python scripts/parity/regen_gate.py [--check] [--reformat-only]
  --check          change nothing; exit 1 when the fixture is out of date
  --reformat-only  rewrite the file in the line-per-entry format, answers unchanged
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "clients/brain/gate/tests/fixtures/gate_cases.json"
PATTERNS = ROOT / "clients/brain/gate/src/pypatterns.rs"
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from _pytest.monkeypatch import MonkeyPatch  # noqa: E402
from brain_host import as_brain_host  # noqa: E402
from test_gate_parity_fixture import _command, _confirmations_off, _gate  # noqa: E402

from freefall.safety import gate as g  # noqa: E402

# The lists written one entry per line; everything else is written compact.
_LISTS = ("texts", "probes", "cases", "domain", "sweeps")


def _dump(v) -> str:
    return json.dumps(v, separators=(",", ":"), ensure_ascii=False)


def write_fixture(f: dict) -> str:
    """The fixture as text: the generator's compact JSON, except that each
    entry of the long lists (and of fuzz.cases) sits on its own line."""
    out = ["{"]
    keys = list(f)
    for i, k in enumerate(keys):
        end = "," if i < len(keys) - 1 else ""
        v = f[k]
        if k in _LISTS or k == "fuzz":
            items = v["cases"] if k == "fuzz" else v
            head = f'{_dump(k)}:{{"seed":{_dump(v["seed"])},"cases":[' if k == "fuzz" else f"{_dump(k)}:["
            out.append(head)
            out += [_dump(x) + ("," if j < len(items) - 1 else "") for j, x in enumerate(items)]
            out.append(("]}" if k == "fuzz" else "]") + end)
        else:
            out.append(f"{_dump(k)}:{_dump(v)}{end}")
    out.append("}")
    return "\n".join(out) + "\n"


def text_case(text: str) -> list:
    n = g.normalize_for_deny(text)
    flags = int(bool(g.DENY_TEXT.search(n))) | int(g.windows_deny(text)) << 1
    return [text, flags] if n == text else [text, flags, n]


def rule_case(c: dict, mp: MonkeyPatch) -> dict:
    p, gh, cmd, h = c["p"], c.get("g", []), c["c"], c.get("h", [])
    as_brain_host(mp, p)
    v = _gate(p, gh, "mutating").rule_check(_command(cmd), list(h))
    out = {k: c[k] for k in ("p", "c", "g", "h") if k in c}
    out["v"] = None if v is None else [v.action, v.reason]
    out["r"] = int(_gate(p, gh, "mutating").needs_risk_check(_command(cmd), list(h)))
    out["o"] = int(_gate(p, gh, "off").needs_risk_check(_command(cmd), list(h)))
    x = _confirmations_off(p, gh, cmd, h)
    if x is not None:
        out["x"] = x
    return out


def _members(ranges) -> set[int]:
    return {cp for a, b in ranges for cp in range(a, b + 1)}


def sweep_bits(f: dict, s: dict) -> str:
    """The sweep's deny bits, recomputed for every code point this Python
    reads the way the fixture's Python did; the others keep their old bit."""
    word, space = _members(f["classes"]["word"]), _members(f["classes"]["space"])
    folds = [(re.compile(p, re.I), _members(r)) for p, r in f["fold"].items()]
    cps = [cp for a, b in f["domain"] for cp in range(a, b + 1)]
    old = [int(d, 16) for d in s["deny"]]
    new = list(old)
    for i, cp in enumerate(cps):
        ch = chr(cp)
        if bool(re.fullmatch(r"\w", ch)) != (cp in word) or bool(re.fullmatch(r"\s", ch)) != (cp in space):
            continue
        if any(bool(rx.fullmatch(ch)) != (cp in m) for rx, m in folds):
            continue
        t = s["template"].replace("{}", ch)
        hit = g.windows_deny(t) if s["windows"] else g.DENY_TEXT.search(g.normalize_for_deny(t))
        bit = 1 << (i % 4)
        new[i // 4] = (new[i // 4] | bit) if hit else (new[i // 4] & ~bit)
    return "".join(f"{d:x}" for d in new)


def _rank(c: dict) -> list[int]:
    v = c["v"][0] if c["v"] else None
    return [{"deny": 2, "confirm": 1}.get(v, 0), c["r"], c["o"], 1 if "x" in c else 0]


def regenerate(f: dict, report) -> dict:
    mp = MonkeyPatch()
    try:
        for key in ("texts", "probes"):
            for i, t in enumerate(f[key]):
                new = text_case(t[0])
                if new != t:
                    report(key, t, new, None)
                    f[key][i] = new
        for i, t in enumerate(f["fuzz"]["cases"]):
            new = text_case(t[0])
            if new != t:
                report("fuzz", t, new, None)
                f["fuzz"]["cases"][i] = new
        for i, c in enumerate(f["cases"]):
            new = rule_case(c, mp)
            if new != c:
                report("cases", c, new, None)
                f["cases"][i] = new
    finally:
        mp.undo()
    for s in f["sweeps"]:
        bits = sweep_bits(f, s)
        if bits != s["deny"]:
            report("sweeps", s["template"], None, None, old_bits=s["deny"], new_bits=bits)
            s["deny"] = bits
    return f


def rust_patterns() -> str:
    def raw(p: str) -> str:
        hashes = "#"
        while f'"{hashes}' in p:
            hashes += "#"
        return f'r{hashes}"{p}"{hashes}'

    return (
        "// Generated by the dev repo's gate parity generator from the Python gate. Do not edit.\n"
        "// Regenerate with scripts/parity/regen_gate.py.\n\n"
        "/// `freefall.safety.gate.DENY_TEXT`, as Python compiled it (re.I | re.M).\n"
        f"pub const DENY_TEXT: &str = {raw(g.DENY_TEXT.pattern)};\n\n"
        "/// `freefall.safety.gate.WINDOWS_DENY_TEXT`, as written (re.I | re.X).\n"
        f"pub const WINDOWS_DENY_TEXT: &str = {raw(g.WINDOWS_DENY_TEXT.pattern)};\n\n"
        "/// `freefall.safety.gate._PS_CALL_VAR` (no flags).\n"
        f"pub const PS_CALL_VAR: &str = {raw(g._PS_CALL_VAR.pattern)};\n\n"
        "/// `freefall.safety.gate._PS_SET_VAR` (no flags).\n"
        f"pub const PS_SET_VAR: &str = {raw(g._PS_SET_VAR.pattern)};\n\n"
        "/// `freefall.safety.gate._PS_LITERAL` (no flags), matched where an assignment ends.\n"
        f"pub const PS_LITERAL: &str = {raw(g._PS_LITERAL.pattern)};\n\n"
        "/// `freefall.safety.gate._PS_SETS_OTHERWISE` (re.I).\n"
        f"pub const PS_SETS_OTHERWISE: &str = {raw(g._PS_SETS_OTHERWISE.pattern)};\n\n"
        "/// `freefall.safety.gate._PS_JOINED_CALL` (no flags).\n"
        f"pub const PS_JOINED_CALL: &str = {raw(g._PS_JOINED_CALL.pattern)};\n\n"
        "/// `freefall.safety.gate._PS_PIECE` (no flags).\n"
        f"pub const PS_PIECE: &str = {raw(g._PS_PIECE.pattern)};\n"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--reformat-only", action="store_true")
    a = ap.parse_args()
    f = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if f["unidata"] != unicodedata.unidata_version:
        print(f"note: fixture Unicode {f['unidata']}, this Python {unicodedata.unidata_version}: "
              "sweep code points read differently keep their old answers")
    changes: list[str] = []
    laxer = 0

    def flags(v: int) -> str:
        return "+".join(n for b, n in ((1, "deny"), (2, "windows")) if v & b) or "allow"

    def report(kind, old, new, _stricter, old_bits=None, new_bits=None):
        nonlocal laxer
        if kind == "sweeps":
            ob = [int(d, 16) for d in old_bits]
            nb = [int(d, 16) for d in new_bits]
            gained = sum(bin(n & ~o).count("1") for o, n in zip(ob, nb))
            lost = sum(bin(o & ~n).count("1") for o, n in zip(ob, nb))
            laxer += lost > 0
            changes.append(f"{'LAXER' if lost else 'stricter'} sweep {old!r}: +{gained} denied, -{lost}")
            return
        if kind == "cases":
            lost = any(a > b for a, b in zip(_rank(old), _rank(new)))
            laxer += lost
            changes.append(
                f"{'LAXER' if lost else 'stricter' if _rank(new) != _rank(old) else 'same rank'} rule "
                f"{old['p']} {_dump(old['c'])}: v {old['v']} -> {new['v']}, r {old['r']}->{new['r']}, "
                f"o {old['o']}->{new['o']}, x {old.get('x')} -> {new.get('x')}"
            )
            return
        lost = old[1] & ~new[1]
        laxer += bool(lost)
        what = "LAXER" if lost else "stricter" if new[1] != old[1] else "normalized"
        changes.append(f"{what} {kind} {old[0]!r}: {flags(old[1])} -> {flags(new[1])}")

    if not a.reformat_only:
        f = regenerate(f, report)
    text = write_fixture(f)
    patterns = rust_patterns()
    stale = text != FIXTURE.read_text(encoding="utf-8") or patterns != PATTERNS.read_text(encoding="utf-8")
    for line in changes:
        print(line)
    print(f"{len(changes)} changed, {laxer} laxer")
    if a.check:
        return 1 if stale else 0
    FIXTURE.write_text(text, encoding="utf-8")
    if not a.reformat_only:
        PATTERNS.write_text(patterns, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
