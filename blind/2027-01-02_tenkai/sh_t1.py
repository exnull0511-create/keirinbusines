"""①誰がどこで仕掛けたかが分かっていたら ②過去の仕掛けから次が読めるか ③読んだ分で当て方が良くなるか"""
import pickle,numpy as np,collections
S='/tmp/claude-0/s/765423192014/scratchpad/'; R=pickle.load(open(S+'sh/v.pkl','rb')); PH={'打鐘前':0,'打鐘':1,'最終ホーム':2,'最終1〜2角':3,'最終バック':4,'最終3〜4角':5,'直線':6}
Z=dict(np.load(S+'tr2/tr/n_2026_今.npz')); P=np.load(S+'tr2/tr/d7.npz')['PP']; ix={i:n for n,i in enumerate(Z['meta'][:,4])}
SELF={'先行','カマシ','捲り','巻き返し'}; rng=np.random.default_rng(0)
def fit(X,off,y,ok,l2):
    w=np.zeros(X.shape[2]); a=np.arange(len(y))
    for _ in range(15):
        u=np.where(ok,off+X@w,-1e9); p=np.exp(u-u.max(1,keepdims=True)); p/=p.sum(1,keepdims=True); mu=(p[...,None]*X).sum(1); w+=np.linalg.solve(np.einsum('im,imj,imk->jk',p,X,X)-mu.T@mu+l2*np.eye(len(w)),(X[a,y]-mu).sum(0)-l2*w)
    return w
def ll(X,off,y,ok,w): u=np.where(ok,off+X@w,-1e9); u-=u.max(1,keepdims=True); p=np.exp(u); p/=p.sum(1,keepdims=True); return np.log(np.maximum(p[np.arange(len(y)),y],1e-9)),p
def cv(t,X,off,y,ok,l2=5.,k=6):
    X=np.where(ok[...,None],X,0.); n=len(y); f=np.arange(n)*k//n; L=np.zeros(n); B=ll(X,off,y,ok,np.zeros(X.shape[2]))[0]; c=np.zeros(n); c0=ll(X,off,y,ok,np.zeros(X.shape[2]))[1].argmax(1)==y
    for i in range(k): w=fit(X[f!=i],off[f!=i],y[f!=i],ok[f!=i],l2); L[f==i],p=ll(X[f==i],off[f==i],y[f==i],ok[f==i],w); c[f==i]=p.argmax(1)==y[f==i]
    d=L-B; print(f"  {t}: {n}レース 当てた目の見込み {100*np.exp(B.mean()):.1f}%→{100*np.exp(L.mean()):.1f}% 改善{1000*d.mean():+.1f}±{1960*d.std()/n**.5:.1f} 本線の的中{100*c0.mean():.1f}→{100*c.mean():.1f}%"); return fit(X,off,y,ok,l2)
# ---- ① 分かっていたら（1着を当てる。土台は市場の1着の見込み） ----
def rows():
    for o,v,tr in R:
        if o['n']==7 and o['B'] and o['id'] in ix: yield o,v,ix[o['id']]
T=list(rows()); N=len(T); ok=np.ones((N,7),bool); y=np.array([next(c for c,r in o['rk'].items() if r==1)-1 for o,_,_ in T]); mw=np.stack([o['w1'] for o,_,_ in T]); off=np.log(np.maximum(mw,1e-4)); role=np.zeros((N,7),int); lead=np.zeros(N,int); XA=np.zeros((N,7,5)); XB=np.zeros((N,7,14))
for a,(o,v,_) in enumerate(T):
    for l in o['L']:
        run=o['B'] in l
        for k,c in enumerate(l): XA[a,c-1,(4 if len(l)==1 else (0 if k==0 else 1) if run else (2 if k==0 else 3))]=1
    bl=next(l for l in o['L'] if o['B'] in l); hv=v.get(bl[0]); ph=PH.get(hv['start_where'],3) if hv else 3; XB[a,:,:5]=XA[a]
    for l in o['L']:
        h=v.get(l[0]); att=h and h['tactic'] in SELF; p=PH.get(h['start_where'],6) if h else 6
        for k,c in enumerate(l):
            if c in bl: XB[a,c-1,5+min(k,1)]=ph<=0; XB[a,c-1,7+min(k,1)]=ph>=2
            else: XB[a,c-1,9+min(k,1)]=bool(att and p<=2); XB[a,c-1,11+min(k,1)]=bool(att and p>2); XB[a,c-1,13]=ph<=0
print('① 1着：土台は市場'); cv('逃げた線だけ分かっていたら',XA,off,y,ok); cv('＋誰がどこで仕掛けたかも分かっていたら',XB,off,y,ok)
# ---- ② 読めるか ----
H=collections.defaultdict(list); D=[]; buf=[]; cur=None; PF={}
def feat(nm):
    h=H[nm]; hd=[x for x in h if x['role']=='先頭' or x['role']=='単騎']; n=len(hd); q=lambda f,m,k=3.,b=hd:(sum(map(f,b))+k*m)/(len(b)+k); at=[x for x in hd if x['tactic'] in SELF]; ba=[x for x in h if x['role']=='番手']
    return dict(n=n,early=q(lambda x:PH.get(x['start_where'],9)<=1,.52),lead=q(lambda x:x['tactic'] in('先行','カマシ'),.49),maku=q(lambda x:x['tactic'] in('捲り','巻き返し'),.35),none=q(lambda x:x['tactic'] not in SELF,.16),ph=(sum(PH[x['start_where']] for x in at if x['start_where'] in PH)+3*1.5)/(len([x for x in at if x['start_where'] in PH])+3),
        todo=q(lambda x:x.get('todoki')=='先頭まで届いた',.6,3.,[x for x in at if x.get('todoki') not in(None,'該当なし')]),kaso=q(lambda x:x.get('kasoku')=='一気に加速した',.45,3.,[x for x in at if x.get('kasoku') not in(None,'該当なし')]),sue=q(lambda x:x.get('sue')=='最後まで踏み切った',.5,3.,[x for x in at if x.get('sue') not in(None,'該当なし')]),
        nobi=q(lambda x:x.get('nobi') in('鋭く伸びた','伸びた'),.45,3.,h),shit=q(lambda x:x.get('nobi')=='失速した',.25,3.,h),fol=q(lambda x:x.get('follow')=='しっかり付いた',.7,3.,[x for x in ba if x.get('follow')]),bn=len(ba),hn=len(h))
for o,v,tr in R:
    if o['d']!=cur:
        for nm,x in buf: H[nm].append(x)
        buf=[]; cur=o['d']
    F={c:feat(o['e'][c][0]) for c in o['e']}; PF[o['id']]=F
    for l in o['L']:
        x=v.get(l[0])
        if len(l)>1 and x and F[l[0]]['n']>=3: D.append((F[l[0]],x,o['tac'].get(l[0]),o['e'][l[0]][3] or 0,o['B'] in l))
    buf+=[(o['e'][c][0],x) for c,x in v.items()]
pickle.dump(PF,open(S+'sh/pf.pkl','wb')); print('② 過去3走以上の記録がある先頭',len(D)); e=np.array([f['early'] for f,*_ in D]); ph=np.array([f['ph'] for f,*_ in D]); q=np.quantile(e,[1/3,2/3]); now=np.array([PH.get(x['start_where'],9)<=1 for _,x,*_ in D]); ld=np.array([x['tactic'] in('先行','カマシ') for _,x,*_ in D]); B=np.array([b for *_,b,_ in D]); L=np.array([b for *_,b in D])
for t,m in(('早い仕掛けが少ない',e<=q[0]),('ふつう',(e>q[0])&(e<=q[1])),('早い仕掛けが多い',e>q[1])): print(f"  これまで{t}（平均{100*e[m].mean():.0f}%）{m.sum()}回 → 今回 打鐘までに仕掛けた{100*now[m].mean():.0f}% 先行・カマシ{100*ld[m].mean():.0f}% 逃げた{100*L[m].mean():.0f}% Bの回数{B[m].mean():.1f}")
hi=B>=np.median(B); print('  Bの回数が同じくらいの中で（少ない方・多い方）',[[f"{100*now[(hi==h)&m].mean():.0f}%({((hi==h)&m).sum()})" for m in(e<=q[0],e>q[1])] for h in(False,True)],'相関',np.corrcoef(e,now)[0,1].round(3))
# ---- ③ 前もって使う ----
pj=Z['pj']; ln=Z['ln']; ro=Z['ro']
def heads(i): return [int(np.flatnonzero((ln[i]==j)&(ro[i]==0))[0])+1 if Z['sz'][i,j]>0 else 0 for j in range(4)]
U=[(o,i) for o,_,i in T if 0<=Z['run'][i]<4 and (Z['sz'][i,:4]>0).sum()>1]; n=len(U); yr=np.array([int(Z['run'][i]) for _,i in U]); okr=np.stack([Z['sz'][i,:4]>0 for _,i in U]); offr=np.log(np.maximum(np.stack([pj[i] for _,i in U]),1e-3)); G=['early','lead','maku','none','ph','kaso']; XR=np.zeros((n,4,len(G)*2))
for a,(o,i) in enumerate(U):
    F=PF[o['id']]; hd=heads(i); f=np.array([[F[c][g] for g in G] if c else [0]*len(G) for c in hd]); m=f[okr[a]].mean(0); pr=F; XR[a,:,:len(G)]=(f-m); mx=np.array([max([f[k][0] for k in range(4) if k!=j and hd[k]] or [0]) for j in range(4)]); XR[a,:,len(G)]=(f[:,0]>=mx)*1.; XR[a,:,len(G)+1]=np.array([o['tac'].get(c)=='先行' for c in hd])*(f[:,0]-.5)
XR=XR[:,:,:len(G)+2]; XR[...,4]*=.3
print('③ 逃げる線：土台は今の計算'); w=cv('仕掛けの記録を足す',XR,offr,yr,okr); print('    重み',dict(zip(G+['一番早い','先行×早い'],w.round(2))))
seen=np.array([min(PF[o['id']][c]['n'] for c in heads(i) if c)>=3 for o,i in U]); cv('  全部の先頭に3走以上の記録があるレースだけ',XR[seen],offr[seen],yr[seen],okr[seen]); sh=XR[rng.permutation(n)]; cv('  （でたらめの記録を入れた場合）',sh,offr,yr,okr)
pm=Z['pm']; w1=np.stack([(pm[[i for *_,i in T]]*(P[:,0]==c)).sum(1) for c in range(7)],1); off1=np.log(np.maximum(w1,1e-4)); XW=np.zeros((N,7,16))
for a,(o,v,i) in enumerate(T):
    F=PF[o['id']]; hd=heads(i); e=[F[c]['early'] if c else 0 for c in hd]
    for l in o['L']:
        j=next((k for k in range(4) if hd[k]==l[0]),None); p=float(pj[i][j]) if j is not None and len(l)>1 else 0.; el=sum(float(pj[i][k])*e[k] for k in range(4) if hd[k] and k!=j)
        for k,c in enumerate(l):
            f=F[c]; h=F[l[0]]; z=min(k,1) if len(l)>1 else 2
            if z==0: XW[a,c-1,:8]=[f['todo']-.6,f['kaso']-.45,(f['sue']-.5)*p,(f['early']-.5)*p,(f['early']-.5)*(1-p),el,f['maku']-.35,f['none']-.16]
            elif z==1: XW[a,c-1,8:13]=[(h['early']-.5)*p,f['fol']-.7,h['todo']-.6,h['kaso']-.45,el]
            XW[a,c-1,13:16]=[f['nobi']-.45,f['shit']-.25,z==2]
print('③ 1着：土台は今の計算'); w=cv('仕掛け・届き方・伸びの記録を足す',XW,off1,y,ok,10.); print('    重み',dict(zip(['届いた','加速','末脚×逃げ','早い×逃げ','早い×逃げない','相手が早い','捲り型','仕掛けず','番:先頭が早い×逃げ','番:追走','番:先頭が届く','番:先頭の加速','番:相手が早い','伸び','失速','単騎'],w.round(2)))); cv('  （でたらめの記録を入れた場合）',XW[rng.permutation(N)],off1,y,ok,10.)
