"""What a shorter pause setting costs while the user is still talking, per arm:
runs where Live's voice started before the user had finished the request (the
start of a reply after half a second without one), runs with a tool call before
the user had finished, and how often the user's voice cut Live off.

Times are seconds before the end of the clip being spoken.

python mid_request.py runs/<file>.jsonl [more.jsonl ...]"""

import collections
import json
import sys

rows = [json.loads(line) for path in sys.argv[1:] for line in open(path)]
rows = [r for r in rows if "run error" not in r.get("note", "") and "spoke_mid" in r]
arms = collections.defaultdict(list)
for r in rows:
    arms[r.get("variant")].append(r)
for arm in sorted(arms):
    rs = arms[arm]
    spoke = [r for r in rs if r["spoke_mid"]]
    calls = [r for r in rs if r["calls_mid"]]
    cut = [r for r in rs if r.get("interrupts")]
    print(f"## {arm}: {len(rs)} runs")
    for name, hit in (("Live talked before the user finished", spoke), ("tool call before the user finished", calls), ("user cut Live off", cut)):
        tasks = collections.Counter(r["scenario"] for r in hit)
        right = sum(bool(r.get("passed")) for r in hit)
        detail = ", ".join(f"{t} x{n}" for t, n in sorted(tasks.items(), key=lambda x: int(x[0])))
        print(f"- {name}: {len(hit)} runs ({100 * len(hit) / len(rs):.1f}%), {right} of them right" + (f" ({detail})" if detail else ""))
    starts = sorted(x for r in spoke for x in r["spoke_mid"])
    if starts:
        print(f"- when Live's voice started, s before the clip ended: {starts[:12]}{' ...' if len(starts) > 12 else ''}")
    print()
