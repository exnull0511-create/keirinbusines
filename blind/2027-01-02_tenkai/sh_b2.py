import pickle,collections
S='/tmp/claude-0/s/765423192014/scratchpad/'; R=pickle.load(open(S+'sh/v.pkl','rb')); PH={'打鐘前':0,'打鐘':1,'最終ホーム':2,'最終1〜2角':3,'最終バック':4}; SELF={'先行','カマシ','巻き返し'}
T=collections.defaultdict(collections.Counter)
for o,v,_ in R:
    if o['n'] not in(7,9) or not o['B']: continue
    bl=next((l for l in o['L'] if o['B'] in l),None); h=v.get(bl[0]) if bl and len(bl)>1 else None
    if not h or h['tactic'] not in SELF: continue
    p=PH.get(h['start_where'],9); ph='打鐘までに' if p<=1 else 'ホーム以降'; w=next(c for c,r in o['rk'].items() if r==1); d=(o['e'][bl[1]][1] or 0)-(o['e'][bl[0]][1] or 0)
    if not o['e'][bl[1]][1] or not o['e'][bl[0]][1]: continue
    g='番手が3点以上上' if d>=3 else '番手が0〜3点上' if d>=0 else '先頭が上'; l=next(l for l in o['L'] if w in l); r='逃げ先頭' if w==bl[0] else '逃げ番手' if w==bl[1] else '逃げ3番手' if l is bl else '単騎' if len(l)==1 else '別先頭' if w==l[0] else '別番手以降'
    T[ph,g][r]+=1; T[ph,g]['_2人で1・2着']+=sum(o['rk'].get(c,9)<=2 for c in bl[:2])==2; T[ph,g]['_市場 先頭']+=o['w1'][bl[0]-1]; T[ph,g]['_市場 番手']+=o['w1'][bl[1]-1]
for k in sorted(T): c=T[k]; n=sum(x for a,x in c.items() if a[0]!='_'); print(k,n,' '.join(f"{a}{100*c[a]/n:.0f}%" for a in('逃げ先頭','逃げ番手','逃げ3番手','別先頭','別番手以降','単騎','_2人で1・2着','_市場 先頭','_市場 番手')))
