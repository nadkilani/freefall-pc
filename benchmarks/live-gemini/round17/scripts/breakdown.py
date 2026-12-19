import json, sys, statistics as st
MULTI={13,15,16,20,115}
def q(v):
    v=sorted(v)
    if not v: return "n=0"
    qs=st.quantiles(v,n=4) if len(v)>1 else [v[0]]*3
    return f"n={len(v)} median {st.median(v):.3f} p25 {qs[0]:.3f} p75 {qs[2]:.3f}"
def first_act(tid,r):
    a=[x[0] for x in r.get("acts",[])]
    if tid in MULTI: a=[t for t in a if t>-1.0]
    return a[0] if a else None
def score_t(tid,r):
    if tid==9: return r.get("end_to_first_audio_s")
    if tid==18: return None
    if tid in (26,27): return r["tools"][0][0] if r.get("tools") else None
    return first_act(tid,r)
rows=[json.loads(l) for f in sys.argv[1:] for l in open(f)]
rows=[r for r in rows if "run error" not in r.get("note","")]
sc=[];tc=[];ca=[];settled=[];n_first=0;held=0;trans=[];turn=[]
for r in rows:
    tid=int(r["scenario"])
    if tid>=100: continue
    t=score_t(tid,r)
    if t is not None: sc.append(t)
    if tid in (9,18,29): continue
    tools=[x for x in r.get("tools",[]) if not (tid in MULTI and x[0]<=-1.0)]
    fa=first_act(tid,r)
    if not tools or fa is None: continue
    t0=tools[0][0]; tc.append(t0)
    if tid not in (26,27): ca.append(fa-t0)
    # find end in session clock from trace
    tr=r["trace"]; toolrows=[e for e in tr if "tool" in e]
    end=None
    for e in toolrows:
        end=e["t"]-t0; break
    n_first+=1
    s=[e for e in tr if "settled_ms" in e and end is not None and e["t"]-end< t0+1.5]
    if s:
        held+=1; settled.append(s[0]["settled_ms"]/1000)
    u=[e["t"]-end for e in tr if "user" in e and end is not None and e["t"]-end>-0.5]
    if u: trans.append(u[-1] if u[-1]<t0+0.01 else u[0])
print("scorecard time (all counted):",q(sc))
print("end of speech -> first tool call (excl 9,18,29):",q(tc))
print("tool call -> first act (excl 9,18,26,27,29):",q(ca))
print(f"first acts held by settle: {held} of {n_first}; hold durations: {q(settled)}")
