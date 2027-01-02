"""展開の物差し：①どの線が逃げるか P(run) ②その線が逃げたときの目の出やすさ q(目|run)＝市場×役割の形の補正。前の年までで学び次の年に当てる。
python3 eng.py n 学ぶ終わり 当てる始め 当てる終わり 名前"""
import numpy as np,sys,time
S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'
def load(n):
    z=np.load(S+f'tr/d{n}.npz'); return {k:z[k] for k in z.files}
def runfeat(D):
    X=D['X']; lp=np.log(np.clip(D['lp'],1e-3,1)); sh=np.log(np.clip(X[...,8],1e-3,1)); ok=D['sz']>0
    return np.stack([lp,sh,X[...,0],X[...,1],X[...,2],X[...,0]*(X[...,7]>0),(X[...,7]>0)*1.*(1-X[...,0]),np.log1p(X[...,3]),X[...,6]/5,(D['sz']==2)*1.,(D['sz']>=4)*1.],-1),ok
def clogit(X,ok,y,l2=1.,w=None):
    k=X.shape[-1]; w=np.zeros(k); g=y>=0; X,ok,y=X[g],ok[g],y[g]; a=np.arange(len(y))
    for _ in range(10):
        u=np.where(ok,X@w,-1e9); u-=u.max(1,keepdims=True); p=np.exp(u); p/=p.sum(1,keepdims=True); mu=(p[...,None]*X).sum(1)
        w+=np.linalg.solve(np.einsum('im,imj,imk->jk',p,X,X)-mu.T@mu+l2*np.eye(k),(X[a,y]-mu).sum(0)-l2*w)
    return w
def soft(X,ok,w): u=np.where(ok,X@w,-1e9); u-=u.max(1,keepdims=True); p=np.exp(u); return p/np.maximum(p.sum(1,keepdims=True),1e-9)
def codes(D,j,pr):
    """線 j が逃げるとしたときの、選手ごとの役割0〜9、逃げる見込みの帯"""
    ln,ro=D['ln'],D['ro']; sh=D['X'][...,8].copy(); a=np.arange(len(ln)); jj=np.broadcast_to(j,len(ln)); sh[a,np.maximum(jj,0)]=-1; f=sh.argmax(1)
    c=np.where(ln==jj[:,None],ro,np.where(ln==f[:,None],3+ro,6+ro)); c=np.where(ro==3,9,c).astype(np.int16)
    return c,np.digitize(pr[a,jj],[.2,.35,.5,.7])
def base(D):
    V=D['V']; iv=np.where(V>0,1/np.maximum(V,1e-9),0); return iv/iv.sum(1,keepdims=True)
OB=np.array([5,8,12,18,27,40,60,90,140,220,350,600,1200])
def groups(D,c,b):
    P=D['PP']; x1,x2,x3=c[:,P[:,0]].astype(np.int32),c[:,P[:,1]].astype(np.int32),c[:,P[:,2]].astype(np.int32); bb=b[:,None].astype(np.int32); od=np.digitize(D['V'],OB).astype(np.int32)
    return [(od,14,30),(bb*10+x1,50,20),(bb*100+x1*10+x2,500,30),(x1*100+x2*10+x3,1000,40),(bb*100+x1*10+x3,500,40)]
def fitq(D,lm,G,win,T=5):
    N=len(win); a=np.arange(N); th=[np.zeros(s,np.float32) for _,s,_ in G]; O=[np.bincount(g[a,win],minlength=s).astype(float) for g,s,_ in G]; lg=lm.copy()
    for t in range(T):
        for k,(g,s,l) in enumerate(G):
            p=np.exp(lg-lg.max(1,keepdims=True)); p/=p.sum(1,keepdims=True); E=np.bincount(g.ravel(),weights=p.ravel(),minlength=s); d=np.log((O[k]+l)/(E+l)).astype(np.float32); th[k]+=d; lg+=d[g]
    return th
def sub(D,m): return {k:(v[m] if k!='PP' else v) for k,v in D.items()}
def q_of(D,lm,j,pr,th):
    c,b=codes(D,j,pr); lg=lm.copy()
    for (g,s,_),t in zip(groups(D,c,b),th): lg+=t[g]
    p=np.exp(lg-lg.max(1,keepdims=True)); return p/p.sum(1,keepdims=True)
if __name__=='__main__':
    n=int(sys.argv[1]); t0=time.time(); A=load(n); d=A['meta'][:,0]; A['meta']=A['meta']; a0,a1,a2,nm=sys.argv[2:6]
    X,ok=runfeat(A); tr=d<=a0; te=(d>=a1)&(d<=a2); w=clogit(X[tr],ok[tr],A['run'][tr]); pr=soft(X,ok,w); pr0=soft(X[...,:1],ok,np.ones(1)); prm=soft(X[...,1:2],ok,clogit(X[tr][...,1:2],ok[tr],A['run'][tr]))
    g=te&(A['run']>=0)&(ok.sum(1)>1); i=np.nonzero(g)[0]; L=lambda p:-np.log(np.clip(p[i,A['run'][i]],1e-4,1)).mean(); ac=lambda p:(p[i].argmax(1)==A['run'][i]).mean()
    print(nm,n,'車 学び',tr.sum(),'試し',te.sum(),f"逃げる線：売れ方だけ{100*ac(prm):.1f}%({L(prm):.4f}) 今の見込み{100*ac(pr0):.1f}%({L(pr0):.4f}) 合わせる{100*ac(pr):.1f}%({L(pr):.4f})",'重み',w.round(2),flush=True)
    R=sub(A,tr&(A['run']>=0)); prt=pr[tr&(A['run']>=0)]; lm=np.log(np.maximum(base(R),1e-7)).astype(np.float32); c,b=codes(R,R['run'],prt); G=groups(R,c,b); th=fitq(R,lm,G,R['win']); del G
    # 比べる用：人気薄の癖だけ直した市場
    od=[(np.digitize(R['V'],OB).astype(np.int32),14,30)]; th0=fitq(R,lm,od,R['win'],3)[0]
    E=sub(A,te); pe=pr[te]; lme=np.log(np.maximum(base(E),1e-7)).astype(np.float32); m0=np.exp(lme+th0[np.digitize(E['V'],OB)]); m0/=m0.sum(1,keepdims=True)
    Q=np.stack([q_of(E,lme,np.full(len(pe),j),pe,th) for j in range(4)],1).astype(np.float32); ok4=(E['sz'][:,:4]>0); pj=pe[:,:4]*ok4; pj/=np.maximum(pj.sum(1,keepdims=True),1e-9); pm=(pj[...,None]*Q).sum(1); none=pj.sum(1)<.5; pm[none]=m0[none]
    a=np.arange(len(pe)); W=E['win']; ll=lambda p:-np.log(np.maximum(p[a,W],1e-7)); x=ll(m0)-ll(pm); u=ll(base(E))-ll(pm); known=Q[a,np.clip(E['run'],0,3),W]
    print(f"  目の当て方（小さいほど良い）：市場{ll(base(E)).mean():.4f} 癖直し{ll(m0).mean():.4f} 展開を混ぜる{ll(pm).mean():.4f}（差{1000*x.mean():.2f}±{1000*x.std()/len(x)**.5:.2f} 千分率）｜逃げた線が分かっていれば{-np.log(np.maximum(known[E['run']>=0],1e-7)).mean():.4f}",round(time.time()-t0),'秒',flush=True)
    np.savez(S+f'tr/p_{nm}_{n}.npz',pm=pm.astype(np.float32),Q=Q,pj=pj,m0=m0.astype(np.float32),idx=np.nonzero(te)[0]); import pickle; pickle.dump((w,th,th0),open(S+f'tr/w_{nm}_{n}.pkl','wb'))
