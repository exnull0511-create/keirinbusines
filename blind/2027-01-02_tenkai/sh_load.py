"""映像の記録 → レースごと選手ごと（戦法・仕掛けた場所・位置・届いたか・加速）。上位3着が公式と合うものだけ"""
import json,gzip,glob,pickle,collections; from pathlib import Path
S='/tmp/claude-0/s/765423192014/scratchpad/'; V={}
for f in sorted(glob.glob(S+'data/video_karte/*.jsonl.gz')):
    for l in gzip.open(f,'rt'):
        try: d=json.loads(l)
        except ValueError: continue
        if (d.get('result') or {}).get('riders'): V[d['race_id']]=d if d['race_id'] not in V or (d.get('v') or d.get('version') or 0)>=(V[d['race_id']].get('v') or V[d['race_id']].get('version') or 0) else V[d['race_id']]
O=pickle.load(open(S+'tr2/sk/a.pkl','rb')); O={o['id']:o for o in O if o['d']>='2026-09-01'}; R=[]; no=bad=0
for i,d in V.items():
    o=O.get(i)
    if not o: no+=1; continue
    t=[c for c in sorted(o['rk'],key=o['rk'].get)][:3]
    if sorted(d['result'].get('top3') or [])[:3]!=sorted(t): bad+=1; continue
    R.append((o,{x['car']:x for x in d['result']['riders'] if x.get('car') in o['e']},d['result'].get('tairetsu') or {}))
R.sort(key=lambda r:(r[0]['d'],r[0]['id'])); pickle.dump(R,open(S+'sh/v.pkl','wb')); print('映像',len(V),'並びなど無し',no,'上位3着が合わない',bad,'使える',len(R),collections.Counter(r[0]['n'] for r in R),collections.Counter(r[0]['cl'] for r in R),R[0][0]['d'],R[-1][0]['d']); print('月',collections.Counter(r[0]['d'][:7] for r in R))
H=collections.Counter(); W=collections.Counter()
for o,v,_ in R:
    for l in o['L']:
        x=v.get(l[0])
        if x and len(l)>1: H[x['tactic']]+=1; W[x['start_where']]+=1
print('線の先頭の戦法',H.most_common()); print('仕掛けた場所',W.most_common())
