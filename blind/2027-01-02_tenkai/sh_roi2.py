import numpy as np,sys,pickle
S='/tmp/claude-0/s/765423192014/scratchpad/'; y=sys.argv[1]; z=dict(np.load(S+f'tr2/tr/n_{y}_今.npz')); N=np.load(S+f'sh/q_{y}.npz'); pj2=np.load(S+f'sh/pj_{y}.npy'); P=np.load(S+'tr2/tr/d7.npz')['PP'].astype(int); n=len(z['pj']); V=z['V']; mk=z['mk']; a=np.arange(n); has=z['sz'][:,:4]>0; ln,ro=z['ln'].astype(int),z['ro'].astype(int); bad=z['pj'].sum(1)<.5
def mj(Q):
    x=has/np.maximum(has.sum(1,keepdims=True),1)
    for _ in range(40): x=x*np.einsum('ijk,ik->ij',Q,mk/np.maximum(np.einsum('ij,ijk->ik',x,Q),1e-12)); x/=np.maximum(x.sum(1,keepdims=True),1e-9)
    return x
def choose(pj,Q,pm,m,also=None,LO=50,HI=300,EV=1.05,MEAN=1.1,CH=1.2,K=5):
    lab=(pj[...,None]*Q).argmax(1); ev=pm*V; best=np.full(n,-1.); bj=np.full(n,-1); T=np.zeros((n,210),bool); ok=(V>=LO)&(V<=HI)&(ev>=EV)
    if also is not None: ok&=also
    for j in range(4):
        g=ok&(lab==j); e=np.where(g,ev,-1); o=np.argsort(-e,1,kind='stable')[:,:K]; s=np.take_along_axis(e,o,1); c=(s>0).sum(1); mean=np.where(c>0,np.where(s>0,s,0).sum(1)/np.maximum(c,1),-1); q=(c>0)&(mean>=MEAN)&(pj[:,j]/np.maximum(m[:,j],.02)>=CH)&(mean>best)
        t=np.zeros((n,210),bool); np.put_along_axis(t,o,s>0,1); T[q]=t[q]; best[q]=mean[q]; bj[q]=j
    i,k=np.nonzero(T); j=bj[i]; third=(ln[i,P[k,2]]==j)&(ro[i,P[k,2]]==0); sc=z['X'][i,j,6]; mark=third*1+(V[i,k]>=200)+((sc>=0)&(sc<3)); return dict(i=i,k=k,V=V[i,k],hit=z['win'][i]==k,mark=mark,ev=ev[i,k],mk=mk[i,k],pm=pm[i,k],led=z['run'][i]==j,n=n)
Q2=N['Q']; pm2=(pj2[...,None]*Q2).sum(1); pm2[bad]=mk[bad]; m1=mj(z['Q']); m2=mj(Q2); h=z['win'].astype(int); d=np.log(np.maximum(pm2[a,h],1e-9))-np.log(np.maximum(mk[a,h],1e-9)); ev1=z['pm']*V; ev2=pm2*V
R={'今':choose(z['pj'],z['Q'],z['pm'],m1),'全部入り':choose(pj2,Q2,pm2,m2),'両方そろった目':choose(pj2,Q2,pm2,m2,also=ev1>=1.05)}
b=(V>=50)&(V<=300); e=ev2[b]; w=(np.arange(210)[None]==h[:,None])[b]; R['band']=[(lo,hi,int(((e>=lo)&(e<hi)).sum()),int(w[(e>=lo)&(e<hi)].sum()),float((V[b]*w)[(e>=lo)&(e<hi)].sum()),float(pm2[b][(e>=lo)&(e<hi)].sum()),float(mk[b][(e>=lo)&(e<hi)].sum())) for lo,hi in((0,.5),(.5,.7),(.7,.85),(.85,1),(1,1.15),(1.15,1.4),(1.4,9))]
pickle.dump(R,open(S+f'sh/roi2_{y}.pkl','wb')); print(y,f"市場からの改善（新しい逃げる見込みも入れて）{1000*d.mean():+.1f}±{1960*d.std()/n**.5:.1f}")
