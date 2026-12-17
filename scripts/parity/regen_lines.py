"""Regenerate the line parser's parity fixture from today's Python.

clients/brain/lines/tests/fixtures/lines_cases.json ties the Rust line parser
(clients/brain/lines) to the Python one (src/freefall/commands.py and its
helpers). The upstream generator that wrote it is not in this repository.
This script keeps every input of the fixture as it is (lines, sessions, key
names, texts, code point sweeps, element tables, event plans) and recomputes
every expected value with the evaluation tests/test_lines_parity_fixture.py
already uses, then prints each case whose result changed, so a reviewer can
see that only intended cases moved.

Cases for grammar changes ported after the fixture was written are listed in
EXTRA_LINES and EXTRA_SESSIONS below; each is appended once, so the Rust
parser is held to them too.

Code points this Python reads with another Unicode category than the
fixture's Python keep their recorded results, as the test skips them too.

    .venv/bin/python scripts/parity/regen_lines.py          # rewrite, print changes
    .venv/bin/python scripts/parity/regen_lines.py --check  # print changes, write nothing
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]

import pytest  # noqa: E402  (MonkeyPatch, the same host switch the test uses)
import test_lines_parity_fixture as t  # noqa: E402

from freefall import commands as c  # noqa: E402
from freefall import draw  # noqa: E402
from freefall.act import keys  # noqa: E402

FIXTURE = t.FIXTURE

# Lines appended to the fixture when missing: (line, windows key names), and
# optionally the index of one of the fixture's element tables. Parsed at
# 1280 x 800, index 0.
EXTRA_LINES: list[tuple] = [
    # A second command on the same line is refused; notes and key words are not commands.
    *(
        (line, False)
        for line in (
            "move 10 20 click 30 40",
            "double 10 20 press return",
            "drag 1 2 3 4 click 5 6",
            "scroll 10 20 0 -5 click 30 40",
            "wait 500 click 10 20",
            "press return click 10 20",
            "press ctrl+a click 1 2",
            "hold shift click 10 20",
            "release shift click 10 20",
            "release all click 10 20",
            "hold mouse left click 10 20",
            "inspect 10 10 20 20 click 1 1",
            "copy 10 10 20 20 click 1 1",
            "move 10 20 to open the menu",
            "move 10 20 then CLICK",
            "press enter key",
            "hold shift key",
            "press tab twice",
            "wait 500 ms",
            "release all now",
            "move 10 72 [release where pressed]",
            "move 10 72 [release where pressed, click is noted]",
            'drag 10 16 70 74 (button "Open (PDF)" in dialog "Save")',
            'drag 10 16 70 74 (button "it\'s" [x]) click 1 2',
            "press enter (to submit) then type x",
            'move 10 20 "(click"',
            "move 10 20 'click",
            "move 10 20 (click",
            "hold mouse left  [release where pressed]",
            "inspect 1 2 3 4  [box]",
            "scroll 10 20 0 300 then rect 1 2 3 4",
        )
    ),
    # press N for element #N names the element line (table 30: elements 1 to 10).
    ("press 10", False, 30),
    ("press 11", False, 30),
    ("press 10 left", False, 30),
    ("press 10", False),
    ("press 1", False, 30),
    # An answer or card that is only a link has no text; prose answers keep backslashes.
    ('answer "[](https://example.org)"', False),
    ('card 5 5 "[](https://example.org) "', False),
    ('answer "[doc](https://example.org)"', False),
    ("answer see C:\\temp\\new file", False),
    ('answer: the path is C:\\Users\\x "y"', False),
    # An apostrophe in a plain answer is not an open quote (Yuzu482).
    ("answer I don't know", False),
    ("answer: it's at the top", False),
    ("Answer I don't know", False),
    ("answer 'unterminated", False),
    # A quoted text or a key followed by another command (EricVezzoli, upstream 1764).
    ('type "hello" press enter', False),
    ('open "Paint" wait 1500', False),
    ('open "Paint"wait 1500', False),
    ('Type "hello" press enter', False),
    ('type "say "open the door" now"', False),
    ("type 'a' click 1 2", False),
    ('type "x\\" click 1 2', False),
    ("press enter tab", False),
    ("press command shift t", True),
    ("press enter (key) tab", False),
    ("press enter to submit", False),
    ("press enter a second time", False),
]

# Streamed sessions appended when missing: the feeds (a None is a flush; a
# flush always ends the session), parsed at 1280 x 800 in pixels unless the
# first item is a dict of LineParser settings.
EXTRA_SESSIONS: list[list] = [
    # A reply that starts over after its commands runs once (ANG-Ventures).
    ['click 10 20\ntype "hello"\n```\nWait, no code fences. Correcting:\nclick 10 20\ntype "hello"\n```\n'],
    ['click 10 20\ntype "hello"\nLet me do that again.\nclick 10 20\ntype "hello"\n'],
    # Inline thinking (<think> ... </think>) never runs, however it is cut.
    ["<think>\npress enter\ndone\n</think>\nclick 10 20\n"],
    ["<thi", "nk>\npress enter\ndo", 'ne "all saved"\n</th', "ink>\nclick 10 20\n"],
    ["<think>One step.</think>click 10 20\n", "  <think>\r\nx\r\n  </think>  \r\nclick 30 40"],
    ['click 10 20\n<think>\nNow:\ntype "hello"\n'],
    ['<think>\nclick 10 20\ndone "finished"\npress enter'],
    ["<think>again</think>" * 5 + "<think>and again"],
    ["click 10 20 <think>\n", "</think>\n", "<Think>\n", "<thinker>\nclick 30 40\n"],
    ['type "<think>"\nsay "wrap it in <think> and </think>"\n'],
    ["The dialog is open.\npress enter\n</think>\nclick 10 20\n"],
    [{"space": "norm1000"}, "<think>\nclick 900 900\n</think>\nclick 500 500\n"],
]


def dump(f: dict) -> str:
    return json.dumps(f, ensure_ascii=False, separators=(",", ":")) + "\n"


def short(v, n: int = 300) -> str:
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "..."


class Regen:
    def __init__(self, f: dict) -> None:
        self.f = f
        self.mp = pytest.MonkeyPatch()
        self.changes: dict[str, list[str]] = {}
        self.added: set[int] = set()  # id() of the cases appended from EXTRA_*

    def host(self, windows: bool) -> None:
        t.host(self.mp, windows)

    def extras(self) -> None:
        have = {(x["l"], x["k"], x["e"]) for x in self.f["lines"]}
        for line, windows, *e in EXTRA_LINES:
            e = e[0] if e else None
            if (line, windows, e) not in have:
                case = {"l": line, "w": 1280, "h": 800, "i": 0, "k": windows, "o": None, "e": e}
                self.f["lines"].append(case)
                self.added.add(id(case))
        have_s = {json.dumps([x["w"], x["h"], x["space"], x["k"], x["ops"]]) for x in self.f["sessions"]}
        for extra in EXTRA_SESSIONS:
            opts = extra[0] if extra and isinstance(extra[0], dict) else {}
            feeds = extra[1:] if opts else extra
            ops = [["feed", x] if x is not None else ["flush"] for x in feeds]
            if not ops or ops[-1] != ["flush"]:
                ops.append(["flush"])
            case = {"w": 1280, "h": 800, "space": opts.get("space", c.PIXELS), "e": None, "k": False, "ops": ops}
            if json.dumps([case["w"], case["h"], case["space"], case["k"], ops]) in have_s:
                continue
            case.update(results=None, prose=None, count=None)
            self.f["sessions"].append(case)
            self.added.add(id(case))

    def changed(self, section: str, what: str, old, new, case=None) -> None:
        if case is not None and id(case) in self.added:
            self.changes.setdefault(section + " (added)", []).append(f"{what}\n    now {short(new)}")
            return
        self.changes.setdefault(section, []).append(f"{what}\n    was {short(old)}\n    now {short(new)}")

    def checked(self) -> list[tuple[int, int, bool]]:
        f = self.f
        cps = [cp for a, b in f["domain"] for cp in range(a, b + 1)]
        cats = f["categories"]
        return [(i, cp, unicodedata.category(chr(cp)) == cats[2 * i : 2 * i + 2]) for i, cp in enumerate(cps)]

    # ------------------------------------------------------------------ parser
    def lines(self) -> None:
        for case in self.f["lines"]:
            self.host(case["k"])
            e = t.table(case["e"])
            p = c.parse_line(case["l"], width=case["w"], height=case["h"], index=case["i"], elements=t.elements_of(e))
            o = t.out(p, e)
            if o != case["o"]:
                self.changed("lines", repr(case["l"]) + (" (windows)" if case["k"] else ""), case["o"], o, case)
                case["o"] = o

    def sessions(self) -> None:
        for s in self.f["sessions"]:
            self.host(s["k"])
            e = t.table(s["e"])
            p = c.LineParser(width=s["w"], height=s["h"], space=s["space"], elements=t.elements_of(e))
            results = [[t.out(x, e) for x in (p.feed(op[1]) if op[0] == "feed" else p.flush())] for op in s["ops"]]
            new = {"results": results, "prose": p.prose, "count": p.count}
            new = json.loads(json.dumps(new, ensure_ascii=False))
            if id(s) in self.added:
                self.changed("sessions", short(s["ops"], 200), None, new, s)
                s.update(new)
                continue
            for k, v in new.items():
                if s[k] != v:
                    self.changed("sessions", f"{k} of {short(s['ops'], 200)}", s[k], v)
                    s[k] = v

    def keys(self) -> None:
        for k in self.f["keys"]:
            kind, s = k[0], k[1]
            for col, windows in ((2, False), (3, True)):
                self.host(windows)
                got = keys.normalize_key(s) if kind == "key" else keys.parse_combo(s)
                got = json.loads(json.dumps(got))
                if got != k[col]:
                    self.changed("keys", f"{kind} {s!r} windows={windows}", k[col], got)
                    k[col] = got
        self.host(False)
        old = self.f["single_keys"]
        new = {}
        for cp in range(0x110000):
            if 0xD800 <= cp <= 0xDFFF:
                continue
            got = keys.normalize_key(chr(cp))
            if got is not None:
                new[str(cp)] = got
        if new != old:
            for cp in sorted(set(old) | set(new), key=int):
                if old.get(cp) != new.get(cp):
                    self.changed("single_keys", f"U+{int(cp):04X}", old.get(cp), new.get(cp))
            self.f["single_keys"] = new

    def texts(self) -> None:
        for i, row in enumerate(self.f["texts"]):
            s = row[0]
            stripped = draw.strip_links(s)
            new = [s, int(draw.asks_for_secret(s))] + ([stripped] if stripped != s else [])
            if new != row:
                self.changed("texts", repr(s), row, new)
                self.f["texts"][i] = new

    def sweeps(self) -> None:
        self.host(False)
        sample = t.elements_of(t.SAMPLE)
        cps = self.checked()
        alphabet = t.ALPHABET
        for s in self.f["sweeps"]:
            w = s["width"]
            old = []
            for i in range(len(cps)):
                idx = 0
                for d in s["code"][i * w : (i + 1) * w]:
                    idx = idx * 64 + alphabet.index(d)
                old.append(s["outs"][idx])
            skip_all = t._link_template(s["template"]) and sys.version_info < (3, 13, 15)
            new = []
            for (_i, cp, same), was in zip(cps, old, strict=True):
                if skip_all or not same:
                    new.append(was)
                    continue
                p = c.parse_line(s["template"].replace("{}", chr(cp)), width=1280, height=800, elements=sample)
                got = json.dumps(t._normalize(t.out(p, t.SAMPLE), chr(cp)), ensure_ascii=False, sort_keys=True)
                if got != was:
                    self.changed("sweeps", f"{s['template']!r} U+{cp:04X}", was, got)
                new.append(got)
            outs = list(dict.fromkeys(new))
            index = {o: n for n, o in enumerate(outs)}
            width = 1
            while 64**width < len(outs):
                width += 1
            code = []
            for o in new:
                n, digits = index[o], []
                for _ in range(width):
                    digits.append(alphabet[n % 64])
                    n //= 64
                code.append("".join(reversed(digits)))
            s["outs"], s["width"], s["code"] = outs, width, "".join(code)

    # ------------------------------------------------------------------ act
    def act(self) -> None:
        from freefall.act import events
        from freefall.act.mapping import Mapping
        from freefall.commands import element_role
        from freefall.elements import ElementStore, ElementTable, _clean_text, parse_table

        act = self.f["act"]

        def put(section: str, case: dict, got) -> None:
            got = t._jsonable(got)
            if got != case["out"]:
                self.changed(f"act.{section}", short(case["in"], 200), case["out"], got)
                case["out"] = got

        for case in act["ax"]:
            try:
                got = t._table_out(parse_table(case["in"]["d"]))
            except ValueError as e:
                got = {"error": str(e)}
            put("ax", case, got)
        for case in act["stores"]:
            s, got = ElementStore(), []
            for op in case["in"]["ops"]:
                r = None
                if op[0] == "receive":
                    try:
                        s.receive(op[1])
                    except ValueError as e:
                        r = str(e)
                elif op[0] == "put":
                    f = op[1]
                    s.put(ElementTable(f["table"], f["seq"], f["w"], f["h"], {n: el for n, el in f["els"]}, f["trunc"]))
                elif op[0] == "clear":
                    s.clear()
                else:
                    tb = s.for_frame(op[1], op[2])
                    r = None if tb is None else tb.table
                tb = s.latest
                got.append(
                    [r, [None if tb is None else [tb.table, tb.frame_seq, tb.width, tb.height, len(tb)], s.received]]
                )
            put("stores", case, got)
        fields = ("kind", "x", "y", "button", "click_state", "keycode", "key", "flags", "text", "dx", "dy", "ms")
        for case in act["plans"]:
            i = case["in"]
            held = events.HeldState(list(i["held"][0]), i["held"][1])
            m = None if i["m"] is None else Mapping(*i["m"])
            try:
                if i["verb"] == "<release_all>":
                    evs = events.release_all(held)
                else:
                    evs = events.plan_events(c.Command(i["verb"], dict(i["args"]), raw=""), m, held)
                got = {"events": [[getattr(e, f) for f in fields] for e in evs], "desc": [e.describe() for e in evs]}
            except ValueError as e:
                got = {"error": "ValueError", "message": str(e)}
            except (KeyError, TypeError, AttributeError):
                got = {"error": "invalid"}
            got["held"] = [held.keys, held.button, held.flags, held.describe()]
            put("plans", case, got)
        for case in act["maps"]:
            i = case["in"]
            r = getattr(Mapping(*i["m"]), i["op"])(*i["a"])
            put("maps", case, None if r is None else list(r))
        for case in act["budgets"]:
            b = draw.DrawBudget(**case["in"]["init"])
            results = []
            for op in case["in"]["ops"]:
                if op[0] == "check":
                    results.append(b.check(c.Command(op[1], dict(op[2]), raw=""), op[3]))
                    continue
                if op[0] == "release":
                    b.release(c.Command(op[1], dict(op[2]), raw=""))
                elif op[0] == "dismissed":
                    b.dismissed(op[1])
                else:
                    getattr(b, op[0])()
                results.append(None)
            state = [b.turn_count, b.turn_answers, sorted(b.kept), b.kept_anonymous, b.times]
            put("budgets", case, {"results": results, "state": state})

        cps = self.checked()
        old_roles = {cp: r for cp, r in act["roles"]}
        clean, roles = [], []
        for i, cp, same in cps:
            ch = chr(cp)
            if not same:
                clean.append(act["clean"][i])
                if cp in old_roles:
                    roles.append([cp, old_roles[cp]])
                continue
            r = _clean_text("a" + ch + "b")
            clean.append({"a" + ch + "b": "0", "a b": "1", "ab": "2"}.get(r, "3"))
            role = element_role({"role": "AX" + ch + "Z"})
            if role != ch + "z":
                roles.append([cp, role])
        clean = "".join(clean)
        if clean != act["clean"]:
            self.changed("act.clean", "text cleaning per code point", "...", "changed")
            act["clean"] = clean
        if roles != act["roles"]:
            self.changed("act.roles", "element roles per code point", "...", "changed")
            act["roles"] = roles
        self.host(False)
        k = t._jsonable({"codes": keys.KEY_CODES, "flags": keys.MODIFIER_FLAGS})
        if k != act["keys"]:
            self.changed("act.keys", "key codes and modifier flags", act["keys"], k)
            act["keys"] = k

    def run(self) -> None:
        try:
            self.extras()
            self.lines()
            self.sessions()
            self.keys()
            self.texts()
            self.sweeps()
            self.act()
        finally:
            self.mp.undo()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="print the changed cases, write nothing")
    args = ap.parse_args()
    raw = FIXTURE.read_text(encoding="utf-8")
    f = json.loads(raw)
    if dump(f) != raw:
        print("warning: the fixture is not in this script's format; the rewrite will reformat it")
    r = Regen(f)
    r.run()
    total = sum(len(v) for v in r.changes.values())
    for section, items in r.changes.items():
        print(f"== {section}: {len(items)} changed")
        for item in items:
            print("  " + item)
    print(f"{total} cases changed")
    new = dump(f)
    if args.check or new == raw:
        if new == raw:
            print("fixture unchanged")
        return 0
    FIXTURE.write_text(new, encoding="utf-8")
    print(f"wrote {FIXTURE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
