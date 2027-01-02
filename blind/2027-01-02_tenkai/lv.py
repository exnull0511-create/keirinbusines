import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,pickle; from eng2 import *; import rat
def share(E):
    p=base(E); n=E['ln'].shape[1]; w1=np.stack([(p*(E['PP'][:,0]==c)).sum(1) for c in range(n)],1)
    for j in range(E['X'].shape[1]): E['X'][:,j,8]=(w1*(E['ln']==j)).sum(1)
    return E
n=int(sys.argv[1]); use='RWFN'; by={r['id']:r for r in pickle.load(open(S+'jk/r.pkl','rb'))}; A=load(n); A['H']=hist(A,n); w,th=learn(A,A['meta'][:,0]<='2026-11-18',use,4); out={}
for nm in('v3','v1'):
    m=np.array([i in by and by[i].get(nm) is not None and len(by[i][nm])==A['V'].shape[1] for i in A['meta'][:,4]]); E=sub(A,m); F=E['V'].copy(); E['X']=E['X'].copy(); E['V']=np.nan_to_num(np.stack([np.array(by[i][nm],float) for i in E['meta'][:,4]])).astype(np.float32); share(E); pj,Q,pm=apply(E,w,th,use); d=dict(pj=pj,Q=Q.astype(np.float32),pm=pm,V=E['V'],F=F,win=E['win'],run=E['run'],meta=E['meta'],mk=base(E),sz=E['sz']); R,mj=rat.scen(d,F); d['mj']=mj; out[nm]=d
    k=(d['run']>=0)&(d['run']<4); a=np.arange(len(pj)); print(nm,n,'車',len(pj),'逃げる線の外れ具合 うち',round(float(-np.log(np.maximum(pj[a[k],d['run'][k]],1e-4)).mean()),3),'市場',round(float(-np.log(np.maximum(mj[a[k],d['run'][k]],1e-2)).mean()),3)); rat.rep(f'{nm} {n}車 1レース1展開（見込み1.1・割安度1.2以上）',rat.best(R,1.1,1.2)); R2=rat.scen(d,F,LO=50)[0]; rat.rep(f'{nm} {n}車 同 50〜300倍だけ',rat.best(R2,1.1,1.2)); rat.rep(f'{nm} {n}車 割安度を問わない',rat.best(R,1.1,0))
pickle.dump(out,open(S+f'tr/live{n}.pkl','wb')); pickle.dump((w,th),open(S+f'tr/model{n}.pkl','wb'))
