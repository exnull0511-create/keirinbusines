import pickle,collections,numpy as np,itertools
S='/tmp/claude-0/s/765423192014/scratchpad/'; R=pickle.load(open(S+'sh/v.pkl','rb')); PH={'打鐘前':0,'打鐘':1,'最終ホーム':2,'最終1〜2角':3,'最終バック':4}; SELF={'先行','カマシ','巻き返し'}; ALL=SELF|{'捲り'}
# ① 力の差 × 先に使った脚：逃げた線の先頭 x と、2角までに仕掛けてきた別の線の先頭 y
D=[]
for g,(o,v,_) in enumerate(R):
    if o['n'] not in(7,9) or not o['B']: continue
    bl=next((l for l in o['L'] if o['B'] in l),None); h=v.get(bl[0]) if bl and len(bl)>1 else None
    if not h or h['tactic'] not in SELF: continue
    p=PH.get(h['start_where'],9); x=bl[0]
    for l in o['L']:
        if l is bl: continue
        q=v.get(l[0]); y=l[0]
        if not q or q['tactic'] not in ALL or not o['e'][x][1] or not o['e'][y][1] or x not in o['rk'] or y not in o['rk']: continue
        D.append((g,o['rk'][y]<o['rk'][x],o['e'][y][1]-o['e'][x][1],p==0,p==1,p>=2,PH.get(q['start_where'],5)<=1,PH.get(q['start_where'],5) in(2,3)))
D=np.array(D,float); y=D[:,1]; g=D[:,0].astype(int)
def lr(X,y,l2=.5):
    w=np.zeros(X.shape[1])
    for _ in range(15): p=1/(1+np.exp(-X@w)); w+=np.linalg.solve((X*(p*(1-p))[:,None]).T@X+l2*np.eye(len(w)),X.T@(y-p)-l2*w)
    return w
X=np.c_[np.ones(len(D)),D[:,2],D[:,3],D[:,4],D[:,6],D[:,7]]; w=lr(X,y); rng=np.random.default_rng(0); ug=np.unique(g); ix={k:np.flatnonzero(g==k) for k in ug}; B=[]
for _ in range(300): i=np.concatenate([ix[k] for k in rng.choice(ug,len(ug))]); z=lr(X[i],y[i]); B.append((z[2]/z[1],z[3]/z[1]))
B=np.array(B); print('組',len(D),'重み',w.round(3)); print(f"打鐘前から踏む＝ホーム以降から踏むより得点で{w[2]/w[1]:.1f}点弱くなるのと同じ（{np.quantile(B[:,0],.025):.1f}〜{np.quantile(B[:,0],.975):.1f}） 打鐘から {w[3]/w[1]:.1f}点（{np.quantile(B[:,1],.025):.1f}〜{np.quantile(B[:,1],.975):.1f}）")
for t,c in(('打鐘前',3),('打鐘',4),('ホーム以降',5)): print('  ',t,[(f"{a}〜{b}点",f"{100*y[(D[:,c]>0)&(D[:,2]>=a)&(D[:,2]<b)].mean():.0f}%",int(((D[:,c]>0)&(D[:,2]>=a)&(D[:,2]<b)).sum())) for a,b in((-30,-3),(-3,0),(0,3),(3,30))])
# ② 最終バックの隊列 → 着順。払戻の帯ごと
T=collections.defaultdict(list); U=collections.defaultdict(collections.Counter)
for o,v,t in R:
    b=t.get('back') or []
    if o['n'] not in(7,9) or sum(len(k) for k in b)!=o['n']: continue
    pos={}; p=0
    for k in b:
        for c in k: pos[c]=p+1
        p+=len(k)
    top=sorted(o['rk'],key=o['rk'].get)[:3]; P=list(itertools.permutations(range(1,o['n']+1),3)); od=o['v'][P.index(tuple(top))]; z='50倍未満' if od<50 else '50〜300倍' if od<=300 else '300倍超'
    T[z].append([pos[c] for c in top]); ln={c:i for i,l in enumerate(o['L']) for c in l}; U[z]['1着と2着が同じ線']+=ln[top[0]]==ln[top[1]]; U[z]['1着が最終バック3番手以内']+=pos[top[0]]<=3; U[z]['1・2着とも3番手以内']+=max(pos[top[0]],pos[top[1]])<=3; U[z]['3着が4番手以降から']+=pos[top[2]]>=4; U[z]['3人とも前3人']+=max(pos[c] for c in top)<=3; U[z]['2着が4番手以降から']+=pos[top[1]]>=4; U[z]['3人のうち2人以上が4番手以降']+=sum(pos[c]>=4 for c in top)>=2; U[z]['最終バック先頭が3着内に残らない']+=min(pos[c] for c in top)>1; U[z]['最終バック先頭が3着']+=pos[top[2]]==1
for z in('50倍未満','50〜300倍','300倍超'): n=len(T[z]); print(z,n,'平均の位置',np.mean(T[z],0).round(1),{a:f"{100*c/n:.0f}%" for a,c in U[z].items()})
