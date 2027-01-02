"""掛け金3段階（1点100・200・300円）。段の境目も「傷」の区分も、ほかの2年だけで決めて、残りの年で試す"""
import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np; from loo2 import *
nm=sys.argv[1]; fix=len(sys.argv)>2; D,SG=load(nm); rng=np.random.default_rng(2); MK={}
for y in Y: MK[y]=marks(SG[y],pick(D,SG,[v for v in Y if v!=y]),len(D[y]['r']))
def sel(y): return D[y]['ch']&((MK[y]==0) if fix else True)
def ter(f,y): # 3等分の境目をほかの2年から
    v=np.concatenate([f(D[v])[sel(v)] for v in Y if v!=y]); q=np.quantile(v,[1/3,2/3]); return 1+np.digitize(f(D[y]),q)
def rmean(k):
    def g(d): 
        if ('_m'+k) not in d: u,ix=np.unique(d['r'],return_inverse=True); c=d['ch']; d['_m'+k]=(np.bincount(ix,d[k]*c)/np.maximum(np.bincount(ix,c),1))[ix]
        return d['_m'+k]
    return g
HOW={'傷の少なさ（0個=3段・1個=2段・2個以上=1段）':lambda y:np.clip(3-MK[y],1,3),'見込み×オッズ（レース平均）':lambda y:ter(rmean('ev'),y),'割安度（うち÷市場）':lambda y:ter(lambda d:d['rt'],y),'逃げる見込み':lambda y:ter(lambda d:d['pj'],y),'当たりやすさ（低いオッズほど厚く）':lambda y:ter(lambda d:-d['V'],y),'オッズの境を固定（30倍未満=3・80倍未満=2）':lambda y:np.where(D[y]['V']<30,3,np.where(D[y]['V']<80,2,1))}
def eva(w): # w[y]=1点ごとの口数
    tot=ret=0; cur=[]; yr=[]; R=[]
    for y in Y:
        d=D[y]; s=sel(y); u,k=np.unique(d['r'][s],return_inverse=True); c=np.bincount(k,w[y][s]); g=np.bincount(k,w[y][s]*d['V'][s]*d['hit'][s]); o=np.argsort(d['date'][np.nonzero(s)[0][np.unique(k,return_index=True)[1]]],kind='stable'); R.append(np.stack([c[o],g[o]],1)); yr.append(100*g.sum()/c.sum())
    A=np.concatenate(R); p=np.cumsum(A[:,1]-A[:,0]); dd=(np.maximum.accumulate(np.r_[0,p])[1:]-p).max(); return A,yr,100*dd/A[:,0].sum()
one={y:np.ones(len(D[y]['r'])) for y in Y}; A0,yr,dd=eva(one); print(f"■{nm}{'（似た外れ方を外した後）' if fix else ''} 一律：{A0[:,1].sum()/A0[:,0].sum()*100:.0f}% 年{[round(x) for x in yr]} 一番深いへこみ=総額の{dd:.1f}%")
for t,f in HOW.items():
    if fix and t[0]=='傷': continue
    L={y:f(y) for y in Y}; A,yr,dd=eva({y:L[y].astype(float) for y in Y}); lv=[]
    for l in(1,2,3): h=sum((D[y]['V']*D[y]['hit'])[sel(y)&(L[y]==l)].sum() for y in Y); n=sum((sel(y)&(L[y]==l)).sum() for y in Y); k=sum(D[y]['hit'][sel(y)&(L[y]==l)].sum() for y in Y); lv.append(f'{l}段{100*h/max(n,1):.0f}%（当{k}/{n}点）')
    i=rng.integers(0,len(A),(500,len(A))); df=100*(A[i,1].sum(1)/A[i,0].sum(1)-A0[i,1].sum(1)/A0[i,0].sum(1)); print(f"  {t}：{100*A[:,1].sum()/A[:,0].sum():.0f}% 年{[round(x) for x in yr]} 一律との差{df.mean():+.1f}（{np.quantile(df,.025):+.1f}〜{np.quantile(df,.975):+.1f}） へこみ{dd:.1f}%｜",' '.join(lv))
