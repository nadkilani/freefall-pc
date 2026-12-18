"""What the fixes did in a SCORECARD_ALT pass, per arm: acts held because the user
was talking again, acts that waited for the quiet floor (with the median wait),
notes sent early (the first try, since removed) or at the end of a turn, repeats
not run, wait lines refused, and every wrong run with its note.

python fix_events.py runs/<file>.jsonl [more.jsonl ...]"""

import collections
import json
import statistics
import sys

KEYS = ("spoke_again", "settled_ms", "nudged_early", "nudged", "repeat_skipped")
rows = [json.loads(line) for path in sys.argv[1:] for line in open(path)]
rows = [r for r in rows if "run error" not in r.get("note", "")]
count = collections.defaultdict(collections.Counter)
waits = collections.defaultdict(list)
where = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
for r in rows:
    arm = r.get("variant")
    count[arm]["runs"] += 1
    for e in r.get("trace", []):
        for k in KEYS:
            if k in e:
                count[arm][k] += 1
                where[arm][k][r["scenario"]] += 1
        if "settled_ms" in e:
            waits[arm].append(e["settled_ms"])
    for _tool, ok, err in r.get("act_results", []):
        if not ok and err.startswith("bad line 'wait"):
            count[arm]["bad wait line"] += 1
            where[arm]["bad wait line"][r["scenario"]] += 1
for arm in sorted(count):
    print(f"## {arm}: {count[arm]['runs']} runs")
    for k in (*KEYS, "bad wait line"):
        tasks = ", ".join(f"{t} x{n}" for t, n in sorted(where[arm][k].items(), key=lambda x: int(x[0])))
        print(f"- {k}: {count[arm][k]}" + (f" ({tasks})" if tasks else ""))
    if waits[arm]:
        print(f"- floor wait: median {statistics.median(waits[arm])} ms, longest {max(waits[arm])} ms")
    for r in sorted(
        (r for r in rows if r.get("variant") == arm and not r.get("passed")), key=lambda r: int(r["scenario"])
    ):
        print(f"- wrong, task {r['scenario']}: {str(r.get('note', ''))[:240]}")
    print()
