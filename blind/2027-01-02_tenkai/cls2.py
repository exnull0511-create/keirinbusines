import numpy as np,pickle
S='/tmp/claude-0/s/765423192014/scratchpad/'; A={}; P0=None
rng=np.random.default_rng(0)
from itertools import permutations
P=np.array(list(permutations(range(7),3)))
for y in(2024,2025,2026):
    z=np.load(S+f'tr2/tr/n_{y}_今.npz'); q=np.load(S+f'sh/q_{y}.npz'); pj=np.load(S+f'sh/pj_{y}.npy'); m=z['meta'][:,1]; win=z['win'].astype(int); run=z['run'].astype(int); mk,pm,mj=z['mk'],q['pm'],z['mj']
    r=pickle.load(open(S+f'sh/roi2_{y}.pkl','rb'))['全部入り']; w=np.choose(np.minimum(r['mark'],2),[3.,2.,0.]); a=np.arange(len(m)); ok=(run>=0)&(run<4)
    f1=lambda p:np.stack([p[:,P[:,0]==c].sum(1) for c in range(7)],1)
    w1m,w1p=f1(mk),f1(pm); fc=P[win,0]; two=(z['sz'][:,:4]>1).sum(1)
    fav=mk.max(1)
    for k in 'SAC':
        g=m==k; h=g&ok; b=(m[r['i']]==k)&(w>0); i=r['i'][b]
        n=len(m); sp=np.bincount(i,w[b],n)[g]; bk=np.bincount(i,(w*r['hit']*r['V'])[b],n)[g]
        A.setdefault(k,[]).append(dict(n=g.sum(),d=(np.log(np.maximum(pm[a,win],1e-9))-np.log(np.maximum(mk[a,win],1e-9)))[g],run=(pj.argmax(1)==run)[h],runm=(mj.argmax(1)==run)[h],rl=(np.log(np.maximum(pj[a,np.clip(run,0,3)],1e-3))-np.log(np.maximum(mj[a,np.clip(run,0,3)],1e-3)))[h],w1=(w1p.argmax(1)==fc)[g],w1m=(w1m.argmax(1)==fc)[g],sp=sp,bk=bk,hit=int(r['hit'][b].sum()),ex=r['mk'][b].sum(),pts=int(b.sum()),races=len(np.unique(i))))
c=lambda k,f:np.concatenate([x[f] for x in A[k]])
for k,nm in zip('SAC',('S級','A級','チャレンジ')):
    t=lambda f:sum(x[f] for x in A[k]); d=1000*c(k,'d'); sp,bk=c(k,'sp'),c(k,'bk'); u=rng.integers(0,len(sp),(1000,len(sp))); q=np.quantile(100*bk[u].sum(1)/sp[u].sum(1),[.025,.975]); rl=1000*c(k,'rl')
    print(f"{nm} {t('n')}レース｜逃げる線 うち{100*c(k,'run').mean():.1f}% 市場{100*c(k,'runm').mean():.1f}%｜1着 うち{100*c(k,'w1').mean():.1f}% 市場{100*c(k,'w1m').mean():.1f}%｜市場との差 {d.mean():+.1f}±{1.96*d.std()/len(d)**.5:.1f} 年{[round(1000*x['d'].mean(),1) for x in A[k]]}｜逃げる線の差{rl.mean():+.0f}±{1.96*rl.std()/len(rl)**.5:.0f}｜50-300 {t('races')}レース {t('pts')}点 当{t('hit')} 市場の見込み{t('ex'):.0f}（{t('hit')/t('ex'):.2f}倍）回収{100*bk.sum()/sp.sum():.0f}%（{q[0]:.0f}〜{q[1]:.0f}） 何レースに1回{t('races')/t('hit'):.0f}")
