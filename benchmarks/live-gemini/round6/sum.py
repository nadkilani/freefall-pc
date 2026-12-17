import json, statistics as st, sys, glob
for fn in sorted(glob.glob(sys.argv[1])):
  for l in open(fn):
    r=json.loads(l); q=r['requests']; p=[x['presses'] for x in q]; f=[x['first_click_after_end_s'] for x in q if x['first_click_after_end_s'] is not None]
    print(r['label'],r['plan'],'once',sum(x==1 for x in p),'refused',sum(x==0 for x in p),'twice+',sum(x>=2 for x in p),'presses',p,'total',r['total_presses'],'skips',r['guard_skips'],'first med',round(st.median(f),2) if f else None,'gaps',[x['press_gaps_s'] for x in q if x['press_gaps_s']],'lists',r['lists_sent'],'err',r['errors'][:1],'other',[x['other_acts'] for x in q if x['other_acts']], 'heard', r['heard'] if r['plan']!='ten' else '')
    if '-v' in sys.argv: print('     said:',[e['agent'][:70] for e in r['trace'] if 'agent' in e][:12])
