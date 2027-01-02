import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,buy,pickle
def market_run(Q,mk,ok,T=40):
    """市場の目の売れ方から、市場が付けている「どの線が逃げるか」を逆算（うちの見込みは使わない）"""
    w=ok/np.maximum(ok.sum(1,keepdims=True),1).astype(np.float32); out=np.zeros(w.shape,np.float32)
    for s in range(0,len(w),256):
        q=Q[s:s+256].astype(np.float32); x=w[s:s+256].astype(np.float32); k=mk[s:s+256].astype(np.float32)
        for _ in range(T): d=np.einsum('ij,ijk->ik',x,q); x=x*np.einsum('ijk,ik->ij',q,k/np.maximum(d,1e-12)); x/=np.maximum(x.sum(1,keepdims=True),1e-9)
        out[s:s+256]=x
    return out
def scen(z,F=None,evmin=1.05,LO=10,HI=300,mx=5):
    pj,Q,pm,V,win,run,mk=(z[k] for k in('pj','Q','pm','V','win','run','mk')); ok=z['sz'][:,:4]>0; mj=z['mj'] if 'mj' in z else market_run(Q,mk,ok); J=pj[...,None]*Q; lab=J.argmax(1); ev=pm*V; N=len(V); a=np.arange(N); F=V if F is None else F; R=[]
    for j in range(4):
        m=(lab==j)&(V>=LO)&(V<=HI)&(ev>=evmin); T=np.argsort(-np.where(m,ev,0),1)[:,:mx]; g=np.take_along_axis(m,T,1); v=np.take_along_axis(V,T,1); c=np.where(g,1/np.maximum(v,1),0).sum(1); h=((T==win[:,None])&g).any(1); e=np.where(g,np.take_along_axis(ev,T,1),0).sum(1)/np.maximum(g.sum(1),1)
        R.append(np.stack([a,np.full(N,j),c,h*F[a,win]/np.maximum(V[a,win],1),h,np.where(g,np.take_along_axis(mk,T,1),0).sum(1),pj[:,j],mj[:,j],run==j,e,g.sum(1),h*F[a,win]],1))
    return np.concatenate(R),mj
def rep(t,z):
    z=z[z[:,2]>0]
    if z[:,4].sum()<3: print('  ',t,len(z),'少'); return
    u,k=np.unique(z[:,0],return_inverse=True); c=np.bincount(k,z[:,2]); r=np.bincount(k,z[:,3]); l,h=buy.boot(c,r); print(f"  {t}: {len(u)}R {z[:,10].sum()/len(u):.1f}点 展開 実際{100*z[:,8].mean():.0f}%（うち{100*z[:,6].mean():.0f}・市場{100*z[:,7].mean():.0f}） 目の当たり{int(z[:,4].sum())}（市{z[:,5].sum():.0f}） 均等{100*r.sum()/c.sum():.0f}%（{l:.0f}〜{h:.0f}） 同額{100*z[:,11].sum()/z[:,10].sum():.0f}%")
def best(R,ev,rt):
    """見込み ev 以上・割安度 rt 以上の展開のうち、期待値が一番高いものを1レースに1つ"""
    B=R[(R[:,2]>0)&(R[:,9]>=ev)&(R[:,6]/np.maximum(R[:,7],.02)>=rt)]; B=B[np.lexsort((-B[:,9],B[:,0]))]; return B[np.r_[True,B[1:,0]!=B[:-1,0]]] if len(B) else B
if __name__=='__main__':
    k=sys.argv[1]
    if k[0]=='2':
        for n in(7,9):
            p=S+f'tr/t_{k}_{n}.npz'; z=dict(np.load(p)); R,mj=scen(z); np.save(S+f'tr/mj_{k}_{n}.npy',mj); np.save(S+f'tr/R_{k}_{n}.npy',R); print('■',k,n,'車',len(mj)); q=R[:,6]/np.maximum(R[:,7],.02)
            for lo,hi in((0,.8),(.8,1),(1,1.2),(1.2,1.5),(1.5,99)): rep(f'割安度{lo}〜{hi}の展開を全部（見込み1.05以上の目）',R[(q>=lo)&(q<hi)])
            for ev in(1.05,1.1,1.2):
                for rt in(1.,1.2,1.4): rep(f'1レース1展開 見込み{ev}・割安度{rt}以上',best(R,ev,rt))
    else:
        o=pickle.load(open(S+'tr/live_RWFN.pkl','rb')); A={n:np.load(S+f'tr/d{n}.npz') for n in(7,9)}
        for nm in('v3','v1'):
            al=[]
            for n in(7,9):
                d=o[n,nm]; ix={i:j for j,i in enumerate(A[n]['meta'][:,4])}; d['sz']=A[n]['sz'][[ix[i] for i in d['meta'][:,4]]]; R,mj=scen(d,d['F']); d['mj']=mj; R[:,0]+=n*1e6; al.append(R)
            for t,R in(('7車',al[0]),('9車',al[1])):
                for ev in(1.05,1.1,1.2):
                    for rt in(1.,1.2,1.4): rep(f'{nm} {t} 見込み{ev}・割安度{rt}以上',best(R,ev,rt))
        pickle.dump(o,open(S+'tr/live_RWFN2.pkl','wb'))
