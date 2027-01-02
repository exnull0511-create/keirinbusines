"""どの線が逃げるか：今の見込みに、取り合いの力（相手の強さ込み）・前日の逃げ・上がり・バンクなどを足す"""
import numpy as np,sys,pickle,collections,math
S='/tmp/claude-0/s/765423192014/scratchpad/'; sys.path.insert(0,S+'sh'); import e4,g1
O=pickle.load(open(S+'tr2/sk/a.pkl','rb')); O.sort(key=lambda o:(o['d'],o['id'])); L=collections.defaultdict(float); C=collections.Counter(); cur=None; buf=[]; E={}
for o in O:
    if o['d']!=cur:
        for x,e in buf: L[x]+=(.5/(1+C[x]/10)+.06)*e; C[x]+=1
        buf=[]; cur=o['d']
    H=[l for l in o['L'] if len(l)>1]; v=np.array([L[o['e'][l[0]][0]] for l in H]); E[o['id']]={l[0]:L[o['e'][l[0]][0]] for l in H}
    if o['B'] and len(H)>1 and any(o['B'] in l for l in H): p=np.exp(v-v.max()); p/=p.sum(); buf+=[(o['e'][l[0]][0],(o['B'] in l)-q) for l,q in zip(H,p)]
D={}; KN={}; GG={}
for y in(2024,2025,2026):
    z,r=e4.data(y); has=z['sz'][:,:4]>0; known=(z['run']>=0)&(z['run']<4); g=np.flatnonzero(has.sum(1)>1); KN[y]=known[g]; GG[y]=(g,z['pj']); ln,ro=z['ln'][g].astype(int),z['ro'][g].astype(int); rows=np.array([g1.XI[i] for i in z['meta'][g,4]]); hd=np.stack([((ln==j)&(ro==0)).argmax(1) for j in range(4)],1); a=np.arange(len(g))[:,None]; ok=has[g]; R=g1.ER[rows]; B=g1.EC[rows]; el=np.array([[E[i].get(h+1,0.) for h in hh] for i,hh in zip(z['meta'][g,4],hd)]); el-=(el*ok).sum(1,keepdims=True)/ok.sum(1,keepdims=True); lp=np.log(np.maximum(z['pj'][g],1e-3)); sen=z['X'][g][:,:4,0]
    F=np.stack([lp,el,R[a,hd,3],R[a,hd,4],R[a,hd,5],R[a,hd,10],R[a,hd,1],sen*B[:,:1],(z['sz'][g][:,:4]>=3)*B[:,:1],sen*B[:,4:5],r[g][a,hd,0]-0,r[g][a,hd,1]],-1); D[y]=(np.where(ok[...,None],F,0),lp,z['run'][g].astype(int),ok)
def fit(F,lp,y,ok):
    w=np.zeros(F.shape[2]); a=np.arange(len(y))
    for _ in range(10): u=np.where(ok,lp+F@w,-1e9); p=np.exp(u-u.max(1,keepdims=True)); p/=p.sum(1,keepdims=True); mu=(p[...,None]*F).sum(1); w+=np.linalg.solve(np.einsum('im,imj,imk->jk',p,F,F)-mu.T@mu+5*np.eye(len(w)),(F[a,y]-mu).sum(0)-5*w)
    return w
W={}
for y in D:
    T=[tuple(v[KN[q]] for v in D[q]) for q in D if q!=y]; w=fit(*[np.concatenate([t[k] for t in T]) for k in range(4)]); W[y]=w; FA,lA,_,oA=D[y]; u=np.where(oA,lA+FA@w,-1e9); pa=np.exp(u-u.max(1,keepdims=True)); pa/=pa.sum(1,keepdims=True); pj=GG[y][1].copy(); pj[GG[y][0]]=pa; np.save(S+f'sh/pj_{y}.npy',pj); F,lp,yy,ok=(v[KN[y]] for v in D[y]); a=np.arange(len(yy)); f=lambda u:(lambda p:p/p.sum(1,keepdims=True))(np.exp(u-u.max(1,keepdims=True))); p0=f(np.where(ok,lp,-1e9)); p1=f(np.where(ok,lp+F@w,-1e9)); d=np.log(p1[a,yy])-np.log(p0[a,yy]); print(y,f"逃げる線：本線の的中 {100*(p0.argmax(1)==yy).mean():.1f}→{100*(p1.argmax(1)==yy).mean():.1f}% 外れ具合{-np.log(p0[a,yy]).mean():.4f}→{-np.log(p1[a,yy]).mean():.4f} 改善{1000*d.mean():+.1f}±{1960*d.std()/len(d)**.5:.1f}")
print(dict(zip(['今の見込み','取り合いの力','前日逃げ','前日上がり','上がり','勝率','今節','先行×333','長い線×333','先行×2着まで','粘る力','追う力'],W[2026].round(2)))); pickle.dump((W,dict(L)),open(S+'sh/runw.pkl','wb'))
