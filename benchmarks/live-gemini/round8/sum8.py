# ruff: noqa
import json, glob, sys, statistics as st
for fn in sorted(glob.glob(sys.argv[1])):
    rows=[json.loads(l) for l in open(fn) if l.startswith('{')]
    if not rows: print(fn,'EMPTY'); continue
    q=[r for r in rows if 'quota' in json.dumps(r).lower() or 'run error' in r.get('note','')]
    v=[r for r in rows if r not in q]
    fa=[r['acts'][0][0] for r in v if r.get('acts')]; la=[r['end_to_last_act_s'] for r in v if r.get('end_to_last_act_s') is not None]
    name=fn.split('/')[-1][:-6]
    print(f"{name:22} right {sum(r['passed'] for r in v)}/{len(v)}  first act {round(st.median(fa),2) if fa else None}  last act {round(st.median(la),2) if la else None} ({min(la) if la else ''}-{max(la) if la else ''})  chars/run {st.median([r.get('list_chars',0) for r in v]) if v else None}  quota/errors {len(q)}")
    for r in v:
        if not r['passed']: print('      FAIL', r['note'][:330])
    for r in q[:1]: print('      ERR', r.get('note','')[:200], r.get('errors'))
