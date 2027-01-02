"""単騎の動きを足すと当たりが増えるか（学んでいない年で採点）。python3 tk_exp.py <採点する年>
先に決めた見方：①目の当て方（対数の点）が3年とも上がり、偶然の幅が0をまたがない ②50〜200倍の回収が下がらない の両方なら「足す価値あり」
A 今のまま ／ B 単騎の動き（戦法の印・コメント・過去の単騎での動き・地区）を目の出やすさに足す ／ C さらに「単騎が逃げる」展開も入れる"""
import sys,pickle,numpy as np
sys.path.insert(0,'/home/user/keirinbusines')
from ai import tenkai_all as z, tenkai_buy as tb
P,N=tb.P,7; I=np.eye(7,dtype=np.float32)[P]; Y=('2024','2025','2026')
def load(y,q,FE):
    d=pickle.load(open(f'tk/d_{q}.pkl','rb')); J=np.load(f'tk/j_{y}_{q}.npz'); ix=np.array([i for i,k in enumerate(d['id']) if k in FE and FE[k][2]]); g=np.zeros(len(d['id']),bool); g[ix]=True; D=z._sub(d['D'],g)
    fe=[FE[d['id'][i]] for i in ix]; F0=np.stack([f[0] for f in fe]); B=np.array([f[2]-1 for f in fe]); reg=np.array([[f[3].get(c,'?') for c in range(1,8)] for f in fe])
    return dict(D=D,S=d['S'][ix],sc=d['sc'][ix],win=d['win'][ix],id=[d['id'][i] for i in ix],p=J['p'][ix],Q=J['Q'][ix],x=J['x'][ix],C=J['C'][ix],F0=F0,B=B,reg=reg)
def feats(T,j):
    """→ 選手ごとの材料 (n,7,K) と、目ごとの材料 (n,210,K2)"""
    D,S,F0=T['D'],T['S'],T['F0']; n=len(j); a=np.arange(n); ln,ro=D['ln'].astype(int),D['ro'].astype(int); m6=(ro==3).astype(np.float32); run=(ln==j[:,None])&(ro!=3)
    hd=(run&(ro==0)).argmax(1); bt=(run&(ro==1)).argmax(1); big=(D['sz'][a,j]>=3).astype(np.float32)[:,None]; same=(T['reg']==T['reg'][a,hd][:,None])*m6; gap=((S[...,1]-S[a,hd,0][:,None])*m6)
    fo,se,ha=F0[...,0],F0[...,1]+F0[...,2]+F0[...,4],F0[...,9]*m6; nl=((D['sz']>0).sum(1)>=3).astype(np.float32)[:,None]; ns=(m6.sum(1)-1)[:,None]
    sf,ss=fo.sum(1)[:,None],se.sum(1)[:,None]; m0,m1,m2=[(run&(ro==k)).astype(np.float32) for k in(0,1,2)]; m3=(~run&(ro==0)&(ln>=0)).astype(np.float32); m4=(~run&(ro>0)&(ro<3)).astype(np.float32)
    F=[F0[...,k] for k in range(F0.shape[2])]+[m6,same,same*fo,m6*big,fo*big,se*big,se*gap,fo*gap,ha*big,ha*gap,m6*nl,se*nl,fo*nl,m6*ns]+[m*v for m in(m0,m1,m3) for v in(sf,ss)]+[m2*sf,m2*ss,m4*sf,m4*ss]
    F=np.stack(F,-1).astype(np.float32)
    r=run.astype(np.float32); x1,x2,x3=P[:,0],P[:,1],P[:,2]; h0=(np.arange(7)[None]==hd[:,None])*1.; b0=(np.arange(7)[None]==bt[:,None])*1.
    G=[]
    for q in(m6,fo,same): G+=[r[:,x1]*r[:,x2]*q[:,x3],b0[:,x1]*h0[:,x2]*q[:,x3],b0[:,x1]*q[:,x2],h0[:,x1]*q[:,x2]]
    for q in(m6,se): G+=[q[:,x1]*h0[:,x2],q[:,x1]*b0[:,x2],m3[:,x1]*q[:,x2],m3[:,x1]*q[:,x3]]
    for q in(fo,): G+=[m3[:,x1]*q[:,x2],m3[:,x1]*q[:,x3]]
    return F,np.stack(G,-1).astype(np.float32)
def app(Q,F,G,w):
    K=F.shape[2]; u=np.log(np.maximum(Q,1e-9))+G@w[3*K:]
    for k in range(3): u=u+(F@w[k*K:(k+1)*K])[:,P[:,k]]
    return tb.norm(u)
def fit(Q,F,G,y,l2=40.,rounds=4,cap=5000):
    n,K,K2=len(y),F.shape[2],G.shape[2]; w=np.zeros(3*K+K2,np.float32); a=np.arange(n); hs=np.sort(np.random.default_rng(0).choice(n,min(cap,n),replace=False))
    for t in range(rounds):
        p=app(Q,F,G,w); g=np.concatenate([(F[a,P[y,k]]-np.einsum('nc,ncf->nf',p@I[:,k],F)).sum(0) for k in range(3)]+[(G[a,y]-np.einsum('nc,ncf->nf',p,G)).sum(0)])
        if t<2:
            H=np.zeros((len(w),)*2)
            for s in np.array_split(hs,max(1,len(hs)//500)):
                Z=np.concatenate([F[s][:,P[:,k]] for k in range(3)]+[G[s]],2); ps=p[s].astype(np.float32); mu=np.einsum('nc,ncf->nf',ps,Z); Z=(Z*np.sqrt(ps)[...,None]).reshape(-1,len(w)); H+=Z.T@Z-mu.T@mu
            H*=n/len(hs)
        w=w+np.linalg.solve(H+l2*np.eye(len(w)),g-l2*w).astype(np.float32)
    return w
# 単騎が逃げる見込み：4つの線（今の見込み）＋単騎 で1つを選ぶ
def solo_x(T):
    D,S=T['D'],T['S']; m=D['ro']==3; mk=tb.market(D); p1=mk@I[:,0]; c1=np.ones_like(p1); sen=(D['X'][:,:4,0]*(D['sz'][:,:4]>0)).sum(1)[:,None]; sc=(T['sc']-T['sc'].mean(1,keepdims=True))/5
    return np.concatenate([np.stack([c1,np.log(np.maximum(p1,1e-3))+2,c1*(sen==0),c1*(sen>=2),T['p'].max(1)[:,None]*c1,S[...,0],S[...,1],S[...,7],sc,c1*(m.sum(1)[:,None]-1)],-1),T['F0']],-1).astype(float),m
def solo_p(T,X,m,w):
    u=np.concatenate([np.log(np.maximum(T['p'],1e-9)),np.where(m,X@w,-1e9)],1); p=np.exp(u-u.max(1,keepdims=True)); return p/p.sum(1,keepdims=True)
def solo_fit(Ts,l2=10.):
    X,m=[np.concatenate(v) for v in zip(*[solo_x(T) for T in Ts])]; T=dict(p=np.concatenate([T['p'] for T in Ts])); B=np.concatenate([T['B'] for T in Ts]); y=m[np.arange(len(B)),B]; w=np.zeros(X.shape[2]); w[0]=-4
    for _ in range(12):
        p=solo_p(T,X,m,w)[:,4:]; r=(np.eye(7)[B]*y[:,None]-p)*m; mu=np.einsum('nc,ncf->nf',p,X); H=np.einsum('nc,ncf,ncg->fg',p,X,X)-mu.T@mu; d=w.copy(); d[0]=0
        w=w+np.linalg.solve(H+l2*np.eye(len(w)),np.einsum('nc,ncf->f',r,X)-l2*d)
    return w
def solo_role(T,c):   # 単騎 c が逃げたとき：本人、ほかの単騎、一番逃げそうな線とほかの線の先頭・番手・3番手
    D=T['D']; ro,ln=D['ro'].astype(int),D['ln'].astype(int); me=np.arange(7)[None]==c[:,None]; top=(ln==T['p'].argmax(1)[:,None])&(ro!=3); sen=D['X'][...,0]
    return np.stack([me,(ro==3)&~me]+[top&(ro==k) for k in range(3)]+[~top&(ro==k) for k in range(3)],-1).astype(np.float32)
def main(y):
    FE=pickle.load(open('tk/feat.pkl','rb')); Ts={q:load(y,q,FE) for q in Y}; tr=[Ts[q] for q in Y if q!=y]; T=Ts[y]; E0=np.zeros(0)
    q,f,g,w=[],[],[],[]
    for t in tr:
        r=t['D']['run'].astype(int); k=(r>=0)&(r<4); s=dict(D=z._sub(t['D'],k),S=t['S'][k],F0=t['F0'][k],reg=t['reg'][k]); a,b=feats(s,r[k]); q.append(t['Q'][k][np.arange(k.sum()),r[k]]); f.append(a); g.append(b); w.append(t['win'][k])
    q,f,g,w=map(np.concatenate,(q,f,g,w)); W=fit(q,f,g,w,l2=800.); HB=[7,8,9,10,11,12,19,20]; del f,g   # E＝同じ材料を控えめに
    f,g=[],[]
    for t in tr+[T]:
        t['F1']=t['F0'].copy(); t['F1'][...,HB]=0
    for t in tr:
        r=t['D']['run'].astype(int); k=(r>=0)&(r<4); a,b=feats(dict(D=z._sub(t['D'],k),S=t['S'][k],F0=t['F1'][k],reg=t['reg'][k]),r[k]); f.append(a); g.append(b)
    W5=fit(q,np.concatenate(f),np.concatenate(g),w,l2=400.); del q,f,g   # F＝当日の戦法の印・コメント・地区だけ
    ws=solo_fit(tr); q,f,w=[],[],[]
    for t in tr:
        k=t['D']['ro'][np.arange(len(t['B'])),t['B']]==3; s=dict(D=z._sub(t['D'],k),p=t['p'][k]); q.append(tb.market(s['D'])); f.append(solo_role(s,t['B'][k])); w.append(t['win'][k])
    F=np.concatenate(f); wr=fit(np.concatenate(q),F,np.zeros((len(F),210,1),np.float32),np.concatenate(w),l2=10.)
    n=len(T['win']); D=T['D']; mk=tb.market(D); Q2=np.zeros_like(T['Q'])
    for j in range(4):
        a,b=feats(T,np.full(n,j)); Q2[:,j]=app(T['Q'][:,j],a,b,W)
    Q3=np.zeros_like(Q2)
    for j in range(4):
        a,b=feats(dict(T,F0=T['F1']),np.full(n,j)); Q3[:,j]=app(T['Q'][:,j],a,b,W5)
    X,m=solo_x(T); ps=solo_p(T,X,m,ws); QS=np.stack([app(mk,solo_role(T,np.full(n,c)),np.zeros((n,210,1),np.float32),wr) for c in range(7)],1).astype(np.float32); sp=ps[:,4:]; s=sp.sum(1); QC=np.einsum('nc,nck->nk',sp,QS)/np.maximum(s,1e-9)[:,None]
    def mix(Q,pj):   # 市場の逃げる見込み
        ok=pj>0; x=ok/np.maximum(ok.sum(1,keepdims=True),1)
        for _ in range(40):
            x=x*np.einsum('ijk,ik->ij',Q,mk/np.maximum(np.einsum('ij,ijk->ik',x,Q),1e-12)); x/=np.maximum(x.sum(1,keepdims=True),1e-9)
        return x
    out={}; none=T['p'].sum(1)<.5
    def put(k,pj,Q,pm,x): pm=np.where(none[:,None],mk,pm); out[k]=(pj,Q,pm,x,T['C'])
    xe,xf=mix(Q2,T['p']),mix(Q3,T['p']); c=(1-s)[:,None]
    put('A',T['p'],T['Q'],(T['p'][...,None]*T['Q']).sum(1),T['x']); put('E',T['p'],Q2,(T['p'][...,None]*Q2).sum(1),xe); put('F',T['p'],Q3,(T['p'][...,None]*Q3).sum(1),xf)
    for v,Q,x in(('D',T['Q'],T['x']),('G',Q2,xe)):   # 単騎の逃げを足す。市場の見込みも同じ割合だけ減らすので、線どうしの割安・割高は変わらない（D＝逃げだけ、G＝E＋逃げ）
        put(v,ps[:,:4],Q,(ps[:,:4][...,None]*Q).sum(1)+s[:,None]*QC,x*c)
    a=np.arange(n); r=D['run'].astype(int); res=dict(y=y,id=T['id'],win=T['win'],V=D['V'][a,T['win']],run=r,B=T['B'],s=s,isolo=m[a,T['B']],sp=sp,mk=np.log(np.maximum(mk[a,T['win']],1e-9)),m=m)
    k=(r>=0)&(r<4); res['cA']=np.where(k,np.log(np.maximum(T['Q'][a,np.maximum(r,0)%4,T['win']],1e-9)),0); res['cB']=np.where(k,np.log(np.maximum(Q2[a,np.maximum(r,0)%4,T['win']],1e-9)),0); res['W']=W; res['ws']=ws
    for v,J in out.items():
        res['l'+v]=np.log(np.maximum(J[2][a,T['win']],1e-9)); b=[]; 
        for i in range(n):
            g=tb.choose(D,J,i); t=[(t,z.yen(mm,D['V'][i,t])) for t,_,mm in g['t']] if g else []; c=sum(u for _,u in t); b.append((c,sum(u*float(D['V'][i,t]) for t,u in t if t==T['win'][i]),g['j'] if g else -1,len([1 for _,u in t if u])))
        res['b'+v]=np.array(b); res['q'+v]=J[2]@(I.sum(1)) if v=='A' else None
    pickle.dump(res,open(f'tk/res2_{y}.pkl','wb'),protocol=4); print(y,n,'終',flush=True)
if __name__=='__main__': main(sys.argv[1])
