"""逃げた線の先頭が踏み出した場所 × 後ろの線が来たか → 誰が1着か（S級・映像。7車と9車）"""
import pickle,collections,numpy as np
S='/tmp/claude-0/s/765423192014/scratchpad/'; R=pickle.load(open(S+'sh/v.pkl','rb')); o=R[0][0]
print({k:(v if not isinstance(v,(dict,list,np.ndarray)) or len(str(v))<160 else str(v)[:160]) for k,v in o.items()})
PH={'打鐘前':0,'打鐘':1,'最終ホーム':2,'最終1〜2角':3,'最終バック':4,'最終3〜4角':5,'直線':6}; SELF={'先行','カマシ','捲り','巻き返し'}
T=collections.defaultdict(collections.Counter); U=collections.defaultdict(collections.Counter); n=mak=0; TC=collections.defaultdict(collections.Counter)
for o,v,_ in R:
    if o['n'] not in(7,9) or not o['B']: continue
    bl=next((l for l in o['L'] if o['B'] in l),None)
    if not bl or len(bl)<2: continue
    h=v.get(bl[0]); 
    if not h: continue
    n+=1; w=next(c for c,r in o['rk'].items() if r==1); s2=next((c for c,r in o['rk'].items() if r==2),None)
    if h['tactic'] in('捲り',) : mak+=1; ph='捲って先頭'
    elif h['tactic'] not in SELF: ph='番手から出たなど'
    else: p=PH.get(h['start_where'],9); ph='打鐘前' if p==0 else '打鐘' if p==1 else 'ホーム以降'
    def role(c):
        if c in bl: return '逃げ先頭' if c==bl[0] else '逃げ番手' if c==bl[1] else '逃げ3番手'
        l=next(l for l in o['L'] if c in l); return '単騎' if len(l)==1 else '別先頭' if l[0]==c else '別番手以降'
    T[ph][role(w)]+=1; TC[ph][tuple(sorted((role(w),role(s2)))) if 0 else (role(w),role(s2))]+=1
    riv=any(l is not bl and v.get(l[0]) and v[l[0]]['tactic'] in SELF and PH.get(v[l[0]]['start_where'],9)<=3 for l in o['L'] if len(l)>1)
    U[(ph,'別の線が2角までに仕掛けた' if riv else '来なかった・遅れた')][role(w)]+=1
print('レース',n)
ro=['逃げ先頭','逃げ番手','逃げ3番手','別先頭','別番手以降','単騎']
def pr(t,c): N=sum(c.values()); print(f"{t} {N}件: "+' '.join(f"{r}{100*c[r]/N:.0f}%" for r in ro))
for k in('打鐘前','打鐘','ホーム以降','捲って先頭','番手から出たなど'): pr(k,T[k]); print('   1-2着',[(a+'→'+b,f"{100*x/sum(TC[k].values()):.0f}%") for (a,b),x in TC[k].most_common(5)])
for k in sorted(U): pr('・'.join(k),U[k])
