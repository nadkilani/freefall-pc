"""Per-arm accuracy and time from a SCORECARD_ALT pass: one row per task, and the totals."""
import json
import os
import statistics
import sys
sys.path.insert(0, os.environ["SCORECARD_DIR"])  # scorecard/ from bench/live
import scorecard as sc

def t_of(tid, r):
    if tid == 9:
        return r.get("end_to_first_audio_s")
    if tid == 18:
        return None
    if tid in (26, 27):
        return r["tools"][0][0] if r.get("tools") else None
    return sc.first_act(tid, r)

rows = [json.loads(l) for l in open(sys.argv[1])]
rows = [r for r in rows if "run error" not in r.get("note", "") and "quota" not in json.dumps(r).lower()]
arms = sorted({r.get("variant") for r in rows})
by = {}
for r in rows:
    by.setdefault((int(r["scenario"]), r.get("variant")), []).append(r)
print("| # | " + " | ".join(f"{a}: right, median s" for a in arms) + " |")
tot = {a: [0, 0, []] for a in arms}
for tid in sorted({k[0] for k in by}):
    cells = []
    for a in arms:
        rs = by.get((tid, a), [])
        ok = sum(bool(r.get("passed")) for r in rs)
        ts = [t for t in (t_of(tid, r) for r in rs) if t is not None]
        if tid < 100:
            tot[a][0] += ok
            tot[a][1] += len(rs)
            if tid not in (9, 18, 29):
                tot[a][2] += ts
        cells.append(f"{ok}/{len(rs)}, {statistics.median(ts):.2f}" if ts else f"{ok}/{len(rs)}, -")
    print(f"| {tid} | " + " | ".join(cells) + " |")
for a in arms:
    ts = sorted(tot[a][2])

    def q(p, ts=ts):
        return ts[min(len(ts) - 1, int(len(ts) * p))] if ts else float("nan")

    print(f"{a}: right {tot[a][0]}/{tot[a][1]}; first act over all timed runs (not 9, 18, 29): median {statistics.median(ts):.2f} s, p25 {q(.25):.2f}, p75 {q(.75):.2f}, p90 {q(.9):.2f} (n={len(ts)})")
