"""「この線が逃げたら」の目の出やすさに、力比べ（誰と誰の力がぶつかるか）を足す。θを他の年で学び、その年で採点"""
import numpy as np,pickle,sys,time
S='/tmp/claude-0/s/765423192014/scratchpad/'; sys.path.insert(0,S+'tr2/tr')
d7=np.load(S+'tr2/tr/d7.npz'); P=d7['PP'].astype(int); rt=np.load(S+'sh/rate.npz'); RI={i:k for k,i in enumerate(rt['ids'])}; RF=rt['F']
I1=np.eye(7,dtype=np.float32)[P]   # 210×3×7
NF=27
def rider(z,rate,score):
    """各線 j が逃げるとしたときの、選手ごとの材料 (レース, 4, 7, NF)。役割は線ごとの ro（先頭0・番手1・3番手2・単騎3）"""
    n=len(z['pj']); ln=z['ln'].astype(int); ro=z['ro'].astype(int); a=np.arange(n); r=rate[:,:7]; G=(r[...,5]-r[...,5].mean(1,keepdims=True)).clip(-4,4); sc=((score-score.mean(1,keepdims=True))/5).clip(-3,3); H=z['H']; X=z['X']; out=np.zeros((n,4,7,27),np.float32); ex=np.minimum(r[...,6],30)/30
    hd=np.stack([((ln==j)&(ro==0)).argmax(1) for j in range(5)],1); b2=np.stack([((ln==j)&(ro==1)).argmax(1) for j in range(5)],1); has=z['sz']>0; M=r[...,1]; lead=(ro==0)|(ro==3)
    sen=X[...,0]
    for j in range(4):
        x=hd[:,j]; b=b2[:,j]; Nx=r[a,x,0]; run=ln==j; oth=lead&~run; gap=(M-Nx[:,None]); mg=np.where(oth,gap,-9).max(1); mg=np.where(mg<-8,0,mg); se=np.where(oth,1/(1+np.exp(-np.clip(gap*1.5-1,-9,9))),0).sum(1)
        ds=r[a,b,2]-r[a,x,3]; dsc=sc[a,b]-sc[a,x]; db=r[a,b,4]-np.where(oth,M,-9).max(1).clip(-5,5); riv=(sen*has).sum(1)-sen[:,j]; o=out[:,j]
        m=run&(ro==0); o[...,0]=m*-mg[:,None]; o[...,1]=m*-se[:,None]; o[...,2]=m*-ds[:,None]; o[...,3]=m*-dsc[:,None]; o[...,4]=m*G; o[...,5]=m*riv[:,None]/2; o[...,6]=m*sc
        m=run&(ro==1); o[...,7]=m*ds[:,None]; o[...,8]=m*-mg[:,None]; o[...,9]=m*db[:,None]; o[...,10]=m*dsc[:,None]; o[...,11]=m*G; o[...,12]=m*riv[:,None]/2; o[...,13]=m*sc
        m=run&(ro==2); o[...,14]=m*G; o[...,15]=m*-mg[:,None]
        m=oth&(ro==0); o[...,16]=m*gap; o[...,17]=m*(gap-mg[:,None]); o[...,18]=m*G; o[...,19]=m*sc
        L=np.clip(ln,0,4); gl=gap[a[:,None],hd[a[:,None],L]]; gl=np.where(ln>=0,gl,0); Gl=G[a[:,None],hd[a[:,None],L]]
        m=(~run)&(ro==1); o[...,20]=m*gl; o[...,21]=m*(r[...,2]-r[a[:,None],hd[a[:,None],L],3]); o[...,22]=m*G; o[...,23]=m*(sc-sc[a[:,None],hd[a[:,None],L]])
        m=(~run)&(ro==2); o[...,24]=m*(G+gl)/2
        m=ro==3; o[...,25]=m*gap; o[...,26]=m*G
    return out
def data(y,nm='今'):
    z=dict(np.load(S+f'tr2/tr/n_{y}_{nm}.npz')); q=np.array([RI[i] for i in z['meta'][:,4]]); return z,RF[q]
SC=None
def score_of(ids):
    global SC
    if SC is None:
        SC={o['id']:[o['e'][c][1] or 0 for c in range(1,8)] for o in pickle.load(open(S+'tr2/sk/a.pkl','rb')) if o['n']==7}
    s=np.array([SC[i] for i in ids],np.float32); m=np.where(s>0,s,np.nan); m=np.where(np.isnan(m),np.nanmean(m,1,keepdims=True),m); return np.nan_to_num(m)
def probs(lq,F,w):   # lq: 土台の対数, F: (n,7,NF), w:(3,NF)
    u=lq.copy()
    for k in range(3): u+=(F@w[k])[:,P[:,k]]
    u-=u.max(1,keepdims=True); p=np.exp(u); return p/p.sum(1,keepdims=True)
def fit(sets,l2=30.,it=5,cap=9000):
    """sets: [(lq,F,win)]。ニュートン法。ヘッセ行列は一部のレースで作る"""
    lq=np.concatenate([s[0] for s in sets]); F=np.concatenate([s[1] for s in sets]); y=np.concatenate([s[2] for s in sets]); n=len(y); K=3*NF; w=np.zeros((3,NF),np.float32); a=np.arange(n); rng=np.random.default_rng(0); hs=np.sort(rng.choice(n,min(cap,n),replace=False))
    for t in range(it):
        p=probs(lq,F,w); g=np.zeros(K)
        for k in range(3): pk=p@I1[:,k]; g[k*NF:(k+1)*NF]=(F[a,P[y,k]]-np.einsum('nc,ncf->nf',pk,F)).sum(0)
        if t<3:
            Hs=np.zeros((K,K))
            for s in np.array_split(hs,max(1,len(hs)//1500)):
                Z=np.concatenate([F[s][:,P[:,k]] for k in range(3)],2); ps=p[s].astype(np.float32); mu=np.einsum('nc,ncf->nf',ps,Z); ZZ=(Z*np.sqrt(ps)[...,None]).reshape(-1,K); Hs+=ZZ.T@ZZ-mu.T@mu
            Hs*=n/len(hs)
        w=w+np.linalg.solve(Hs+l2*np.eye(K),g-l2*w.ravel()).reshape(3,NF).astype(np.float32)
    return w
if __name__=='__main__':
    t0=time.time(); Y=(2024,2025,2026); D={}
    for y in Y:
        z,r=data(y); sc=score_of(z['meta'][:,4]); FF=rider(z,r,sc); g=(z['run']>=0)&(z['run']<4); i=np.flatnonzero(g); j=z['run'][i].astype(int); D[y]=dict(z=z,F=FF,tr=(np.log(np.maximum(z['Q'][i,j],1e-9)),FF[i,j],z['win'][i].astype(int)),i=i,j=j)
    print('準備',round(time.time()-t0)); W={}
    for y in Y:
        w=fit([D[q]['tr'] for q in Y if q!=y]); W[y]=w; lq,F,win=D[y]['tr']; a=np.arange(len(win)); p0=np.exp(lq); p0/=p0.sum(1,keepdims=True); p1=probs(lq,F,w); d=np.log(p1[a,win])-np.log(p0[a,win])
        z=D[y]['z']; n=len(z['pj']); Q2=np.stack([probs(np.log(np.maximum(z['Q'][:,j],1e-9)),D[y]['F'][:,j],w) for j in range(4)],1).astype(np.float32); pm2=(z['pj'][...,None]*Q2).sum(1); bad=z['pj'].sum(1)<.5; pm2[bad]=z['mk'][bad]; b=np.arange(n); h=z['win'].astype(int); l=[np.log(np.maximum(q[b,h],1e-9)) for q in(z['mk'],z['pm'],pm2)]; e=l[2]-l[1]; m=l[2]-l[0]; m0=l[1]-l[0]
        print(y,f"逃げた線が分かっていて：目の見込み{100*np.exp(np.log(p0[a,win]).mean()):.3f}→{100*np.exp(np.log(p1[a,win]).mean()):.3f}% 改善{1000*d.mean():+.1f}±{1960*d.std()/len(d)**.5:.1f}｜レース前：市場{100*np.exp(l[0].mean()):.3f} 今{100*np.exp(l[1].mean()):.3f} 力比べ込み{100*np.exp(l[2].mean()):.3f} 今からの改善{1000*e.mean():+.1f}±{1960*e.std()/n**.5:.1f} 市場からは 今{1000*m0.mean():+.1f} 新{1000*m.mean():+.1f}±{1960*m.std()/n**.5:.1f}",round(time.time()-t0),'秒',flush=True)
        np.savez(S+f'sh/q_{y}.npz',Q=Q2,pm=pm2.astype(np.float32))
    np.save(S+'sh/w4.npy',np.stack([W[y] for y in Y])); np.set_printoptions(precision=2,suppress=True,linewidth=200); print('1着の重み（2026年用）\n',W[2026][0],'\n2着\n',W[2026][1],'\n3着\n',W[2026][2])
