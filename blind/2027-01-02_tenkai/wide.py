"""点数を広げる：選んだ展開の中で、上から K 点まで（合成オッズの下限 F を割らない範囲で）。python3 wide.py 年|v3 → wd_*.pkl"""
import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,pickle; from eng import codes,load
k=sys.argv[1]; P=np.load(S+'tr/d7.npz')['PP']
if k[0]=='2': z=dict(np.load(S+f'tr/n_{k}_今.npz')); FV=z['V']
else:
    z=dict(pickle.load(open(S+'tr/live7.pkl','rb'))[k]); A=load(7); ix={i:n for n,i in enumerate(A['meta'][:,4])}; q=[ix[i] for i in z['meta'][:,4]]; z.update(X=A['X'][q],ln=A['ln'][q],ro=A['ro'][q]); FV=z['F']
pj,Q,pm,V,mj,win,mk=(z[x] for x in('pj','Q','pm','V','mj','win','mk')); N=len(pj); a=np.arange(N); lab=(pj[...,None]*Q).argmax(1); ev=pm*V; rt=pj/np.maximum(mj,.02); day=z['meta'][:,0]
C=np.stack([codes(z,np.full(N,x),np.pad(pj,((0,0),(0,1))))[0] for x in range(4)],1); o={}
def first(lo): # 今の決め方で選んだ展開（lo〜300倍・見込み1.05以上・5点まで・平均1.1以上・割安度1.2以上）
    E=np.zeros((N,4))
    for j in range(4):
        m=(lab==j)&(V>=lo)&(V<=300)&(ev>=1.05); t=-np.sort(-np.where(m,ev,0),1)[:,:5]; E[:,j]=t.sum(1)/np.maximum((t>0).sum(1),1)
    E[(E<1.1)|(rt<1.2)|(z['sz'][:,:4]==0)]=0; j=E.argmax(1); return j,E[a,j]>0
def buy(j,ok,lo,K,F,key,emin=0.,only=True,hi=300,kmin=1):
    m=(V>=lo)&(V<=hi)&(ev>=emin)&ok[:,None]
    if only: m&=lab==j[:,None]
    s=np.where(m,key,-1); T=np.argsort(-s,1,kind='stable')[:,:K]; g=np.take_along_axis(m,T,1); v=np.take_along_axis(V,T,1); iv=np.where(g,1/np.maximum(v,1),0); c=np.cumsum(iv,1)
    if F: g&=c<=1/F; iv=np.where(g,iv,0)      # 合成オッズが F を割る手前で止める
    w=(T==win[:,None])&g; n=g.sum(1); c=iv.sum(1); b=n>=kmin; f=FV[a,win]; h=w.any(1); vw=(w*v).sum(1); i=np.nonzero(b)[0]; return np.stack([i,n[i],c[i],h[i]*f[i]/np.maximum(vw[i],1),h[i],h[i]*f[i],np.where(g,np.take_along_axis(mk,T,1),0).sum(1)[i],np.where(g,np.take_along_axis(pm,T,1),0).sum(1)[i]],1)
for lo in(10,50):
    j,ok=first(lo)
    for K in(5,10,15,20):
        for F in(0,5,10,15):
            o['得',lo,K,F]=buy(j,ok,lo,K,F,ev); o['来',lo,K,F]=buy(j,ok,lo,K,F,pm)
    for e in(1.05,1.0,.95,.9): o['線',lo,e]=buy(j,ok,lo,20,0,ev,emin=e)
# 10点以上の目がそろう展開だけ買う：見込み1.0以上が8点・10点以上
for lo in(10,50):
    for kmin in(6,8,10):
        n=np.stack([((lab==x)&(V>=lo)&(V<=300)&(ev>=1.0)).sum(1)*(rt[:,x]>=1.2)*(z['sz'][:,x]>0) for x in range(4)],1); jj=n.argmax(1); o['束',lo,kmin]=buy(jj,n[a,jj]>=kmin,lo,20,0,ev,emin=1.0)
al=np.ones(N,bool); j0=np.zeros(N,int)
for K in(10,15,20): o['売',10,K]=buy(j0,al,10,K,0,mk,only=False)
pickle.dump((o,N,len(set(day))),open(S+f'tr/wd_{k}.pkl','wb'))
