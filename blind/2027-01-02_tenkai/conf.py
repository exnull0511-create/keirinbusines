import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,buy; from eng2 import *; from eng import codes; import rat
y=sys.argv[1]; use='RWFN'; n=7; A=load(n); A['H']=hist(A,n); d=A['meta'][:,0]; te=(d>=f'{y}-01-01')&(d<=f'{y}-12-31'); tr=d>='2025-01-01' if y=='2024' else d<f'{y}-01-01'
w,th=learn(A,tr,use,4); E=sub(A,te); pj,Q,pm=apply(E,w,th,use); mk=base(E); N=len(pm); a=np.arange(N); V=E['V']; win=E['win']; ev=pm*V; rg=(V>=10)&(V<=300); P=E['PP']
k=(E['run']>=0)&(E['run']<4); c,_=codes(E,pj.argmax(1),np.pad(pj,((0,0),(0,1)))); G=(c[:,P[:,0]]<=1)&(c[:,P[:,1]]>=3)
def rep(t,m):
    q=np.where(m,1/np.maximum(V,1),0).sum(1); h=m[a,win]; s=q>0; l,u=buy.boot(q[s],h[s]*1.); print(f"{y} {t}: {s.sum()}R {m.sum()/s.sum():.1f}点 当{h.sum()}（市{mk[m].sum():.0f}、{h.sum()/mk[m].sum():.2f}倍） 均等{100*h.sum()/q.sum():.0f}%（{l:.0f}〜{u:.0f}） 同額{100*(h*V[a,win]).sum()/m.sum():.0f}%")
print(y,'レース',N,'逃げる線の外れ具合',round(float(-np.log(np.maximum(pj[a[k],E['run'][k]],1e-4)).mean()),4)); rep('主の形',rg&G&(ev>=1.1)); rep('　50〜300倍',rg&G&(ev>=1.1)&(V>=50)); rep('　見込みで絞らない（比べる用）',rg&G); rep('全部の形 1.1以上',rg&(ev>=1.1)); rep('全部の目（比べる用）',rg)
np.savez(S+f'tr/t_{y}_7.npz',pm=pm.astype(np.float32),pj=pj,Q=Q.astype(np.float32),V=V,win=win,run=E['run'],meta=E['meta'],ln=E['ln'],ro=E['ro'],mk=mk.astype(np.float32),sz=E['sz'],X=E['X'],H=E['H'])
z=dict(pj=pj,Q=Q.astype(np.float32),pm=pm,V=V,win=win,run=E['run'],mk=mk,sz=E['sz']); R,mj=rat.scen(z); np.save(S+f'tr/mj_{y}_7.npy',mj); rat.rep(y+' 副の形 1レース1展開',rat.best(R,1.1,1.2))
