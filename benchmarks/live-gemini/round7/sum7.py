# ruff: noqa
import json, sys, glob, statistics as st
v = '-v' in sys.argv
for fn in sorted(glob.glob(sys.argv[1]), key=lambda f: (len(f), f)):
    rows=[json.loads(l) for l in open(fn) if l.startswith('{')]
    if not rows: print(fn,'EMPTY'); continue
    la=[r['end_to_last_act_s'] for r in rows if r.get('end_to_last_act_s') is not None]; au=[r['end_to_first_audio_s'] for r in rows if r.get('end_to_first_audio_s') is not None]
    print(f"S{rows[0]['scenario']:4} pass {sum(r['passed'] for r in rows)}/{len(rows)}  last act med {round(st.median(la),2) if la else None}  first audio med {round(st.median(au),2) if au else None}  errs {sum(bool(r.get('errors')) for r in rows)}")
    for r in rows:
        if v or not r['passed']: print('     ', 'PASS' if r['passed'] else 'FAIL', r['note'][:420])
