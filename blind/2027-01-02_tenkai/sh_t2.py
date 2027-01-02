"""2段：①各線の先頭が 早い（打鐘まで）/中（ホーム〜2角）/遅い（バック以降）/仕掛けず のどれかを予想 ②形ごとの1着を混ぜる"""
import io,contextlib
src=open('/tmp/claude-0/s/765423192014/scratchpad/sh/t1.py').read().split('# ---- ③')[0]
with contextlib.redirect_stdout(io.StringIO()): exec(src)
pj=Z['pj']; ln=Z['ln']; ro=Z['ro']; C4=lambda x:3 if x is None or x['tactic'] not in SELF else 0 if PH.get(x['start_where'],9)<=1 else 1 if PH.get(x['start_where'],9)<=3 else 2
def multi(X,y,l2=3.,K=4,it=12):   # 4択のロジット（1番目を基準）
    X=np.c_[np.ones(len(X)),X]; d=X.shape[1]; W=np.zeros((K,d)); I=np.eye(K)[y]
    for _ in range(it):
        u=X@W.T; p=np.exp(u-u.max(1,keepdims=True)); p/=p.sum(1,keepdims=True)
        for k in range(K):
            g=(I[:,k]-p[:,k])@X-l2*W[k]; H=(X*(p[:,k]*(1-p[:,k]))[:,None]).T@X+l2*np.eye(d); W[k]+=np.linalg.solve(H,g)*.7
    return W
def mp(W,X): u=np.c_[np.ones(len(X)),X]@W.T; p=np.exp(u-u.max(1,keepdims=True)); return p/p.sum(1,keepdims=True)
HD=[]  # レース, 先頭, 線の番号, 材料（基本・仕掛け）, 実際
for a,(o,v,i) in enumerate(T):
    F=PF[o['id']]; L=[l for l in o['L'] if len(l)>1]; j=lambda l:int(ln[i][l[0]-1])
    for l in L:
        c=l[0]; f=F[c]; t=o['tac'].get(c); oth=[F[q[0]] for q in L if q is not l]; p=float(pj[i][j(l)]) if 0<=j(l)<4 else 0
        b=[t=='先行',t in('押え先','カマシ'),t=='自在',np.log((o['e'][c][3] or 0)+.5),np.log(p+.02),p,len(L),len(l)==2,o['w1'][c-1]]
        s=[f['early']-.52,f['lead']-.49,f['maku']-.35,f['none']-.16,(f['ph']-1.5)*.3,f['kaso']-.45,max([q['early'] for q in oth] or [.5])-.5,(f['early']-max([q['early'] for q in oth] or [.5]))]
        HD.append((a,c,o['B'] in l,b,s,C4(v.get(c))))
ra=np.array([h[0] for h in HD]); y4=np.array([h[5] for h in HD]); Xb=np.array([h[3] for h in HD],float); Xs=np.array([h[3]+h[4] for h in HD],float); mu,sd=Xs.mean(0),Xs.std(0)+1e-9; Xs=(Xs-mu)/sd; Xb=Xs[:,:Xb.shape[1]]; fold=ra*6//N; n=len(y4); PR={}
for nm,X in (('何も見ない',np.zeros((n,1))),('作戦・B・売れ方・今の逃げる見込み',Xb),('＋選手ごとの仕掛けの記録',Xs)):
    p=np.zeros((n,4))
    for k in range(6): p[fold==k]=mp(multi(X[fold!=k],y4[fold!=k]),X[fold==k])
    PR[nm]=p; l=np.log(p[np.arange(n),y4]); print(f"①仕掛けの予想 {nm}: 当てた型の見込み{100*np.exp(l.mean()):.1f}% 一番手の的中{100*(p.argmax(1)==y4).mean():.1f}%")
d=np.log(PR['＋選手ごとの仕掛けの記録'][np.arange(n),y4])-np.log(PR['作戦・B・売れ方・今の逃げる見込み'][np.arange(n),y4]); print(f"   記録を足した改善 {1000*d.mean():+.1f}±{1960*d.std()/n**.5:.1f}｜実際の型 早い・中・遅い・仕掛けず {np.bincount(y4,minlength=4)}"); p=PR['＋選手ごとの仕掛けの記録']
for lo,hi in((0,.3),(.3,.5),(.5,.7),(.7,1.01)): m=(p[:,0]>=lo)&(p[:,0]<hi); print(f"   「打鐘までに仕掛ける」見込み{int(lo*100)}〜{int(hi*100)}%: 予想{100*p[m,0].mean():.0f}% 実際{100*(y4[m]==0).mean():.0f}% ({m.sum()})")
# ② 形ごとの1着
def design(o,run,cls):
    X=np.zeros((7,14)); bl=next(l for l in o['L'] if l[0]==run); q=cls[run]
    for l in o['L']:
        r=l is bl
        for k,c in enumerate(l):
            X[c-1,4 if len(l)==1 else (min(k,1) if r else 2+min(k,1))]=1
            if r: X[c-1,5+min(k,1)]=q==0; X[c-1,7+min(k,1)]=q>=1
            elif len(l)>1: s=cls[l[0]]; X[c-1,9+min(k,1)]=s<=1; X[c-1,11+min(k,1)]=s==2; X[c-1,13]=q==0
            else: X[c-1,13]=q==0
    return X
by=collections.defaultdict(list); [by[h[0]].append((h[1],h[2],q)) for q,h in enumerate(HD)]; ok2=[a for a in range(N) if sum(x[1] for x in by[a])==1 and len(by[a])>1]; A=np.array(ok2); XX=np.stack([design(T[a][0],next(c for c,r,_ in by[a] if r),{c:y4[q] for c,_,q in by[a]}) for a in ok2]); oo=off[A]; yy=y[A]; okk=ok[A]; f2=A*6//N
pm=Z['pm']; w1=np.stack([(pm[[T[a][2] for a in ok2]]*(P[:,0]==c)).sum(1) for c in range(7)],1); res={}
for nm,src_p in (('作戦・B・売れ方だけの仕掛け予想','作戦・B・売れ方・今の逃げる見込み'),('選手ごとの仕掛けの記録も使った予想','＋選手ごとの仕掛けの記録')):
    l=np.zeros(len(A)); pr=PR[src_p]
    for k in range(6):
        w=fit(XX[f2!=k],oo[f2!=k],yy[f2!=k],okk[f2!=k],5.)
        for b in np.flatnonzero(f2==k):
            a=A[b]; o,_,i=T[a]; H0=by[a]; cs=[c for c,_,_ in H0]; q=np.array([max(float(pj[i][ln[i][c-1]]) if 0<=ln[i][c-1]<4 else 0,1e-4) for c in cs]); q/=q.sum(); acc=np.zeros(7)
            for _ in range(60):
                run=rng.choice(cs,p=q); cl={c:int(rng.choice(4,p=pr[z])) for c,_,z in H0}; cl[run]=min(cl[run],1) if cl[run]!=3 else 0; u=oo[b]+design(o,run,cl)@w; e=np.exp(u-u.max()); acc+=e/e.sum()
            l[b]=np.log(acc[yy[b]]/60)
    res[nm]=l
bm=oo[np.arange(len(A)),yy]; bu=np.log(np.maximum(w1[np.arange(len(A)),yy],1e-4))
for nm,l in res.items(): d=l-bm; e=l-bu; print(f"②1着 {nm}: 市場との差{1000*d.mean():+.1f}±{1960*d.std()/len(d)**.5:.1f} 今の計算との差{1000*e.mean():+.1f}±{1960*e.std()/len(d)**.5:.1f} ({len(d)}レース)")
d=list(res.values()); d=d[1]-d[0]; print(f"   仕掛けの記録を使った分だけの差 {1000*d.mean():+.1f}±{1960*d.std()/len(d)**.5:.1f}")
