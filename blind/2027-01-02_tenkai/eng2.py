"""eng.py に選手の過去・線の数を足した版。python3 eng2.py 年 足すもの(カンマ) → 当て方の正確さ"""
import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,pickle,time; import eng; from eng import *
QB=dict(w=[-.35,-.2,-.1,0,.08,.16,.26],t=[-.13,-.07,-.03,0,.03,.07,.11])
def hist(A,n):
    H=pickle.load(open(S+'tr/hist.pkl','rb')); return np.stack([H[i] for i in A['meta'][:,4]])
def rf2(D,use):
    X,ok=runfeat(D)
    if 'R' in use:
        a=np.arange(len(X))[:,None]; hd=np.stack([((D['ln']==j)&(D['ro']==0)).argmax(1) for j in range(X.shape[1])],1); h=D['H'][a,hd]; sen=D['X'][...,7]>0; X=np.concatenate([X,np.where(ok,h[...,2],0)[...,None]*5,np.where(ok&sen,h[...,3],0)[...,None]*5],-1)
    return X,ok
def g2(D,c,b,use):
    G=groups(D,c,b); P=D['PP']; cs=[c[:,P[:,k]].astype(np.int32) for k in range(3)]; H=D['H']; b1=np.digitize(H[...,0],QB['w']); b3=np.digitize(H[...,1],QB['t']); r=D['ro'].astype(np.int32)
    if 'W' in use: G.append(((r*8+b1)[:,P[:,0]].astype(np.int32),32,60))
    if 'T' in use: G+=[((r*8+b3)[:,P[:,k]].astype(np.int32),32,60) for k in(1,2)]
    if 'F' in use:
        z=np.where(c==0,H[...,4],np.where((c==3)|(c==6),H[...,5],0)); k=np.where(c==0,0,np.where((c==3)|(c==6),1,2))*8+np.digitize(z,QB['w']); G.append((k[:,P[:,0]].astype(np.int32),24,60))
    if 'N' in use:
        nl=np.clip((D['sz']>0).sum(1),2,4)-2; G.append((nl[:,None].astype(np.int32)*100+cs[0]*10+cs[1],300,40))
    if 'K' in use:   # 級と決勝
        cl=np.select([D['meta'][:,1]=='S',D['meta'][:,1]=='A'],[0,1],2); fin=np.array([x.endswith('決勝') and '準' not in x for x in D['meta'][:,3]]); G.append(((cl*2+fin)[:,None].astype(np.int32)*100+cs[0]*10+cs[1],600,40))
    return G
def qj(D,lm,j,pr,th,use):
    c,b=codes(D,j,pr); lg=lm.copy()
    for (g,s,_),t in zip(g2(D,c,b,use),th): lg+=t[g]
    p=np.exp(lg-lg.max(1,keepdims=True)); return p/p.sum(1,keepdims=True)
def learn(A,tr,use,T=4):
    X,ok=rf2(A,use); w=clogit(X[tr],ok[tr],A['run'][tr]); pr=soft(X,ok,w); g=tr&(A['run']>=0); R=sub(A,g); lm=np.log(np.maximum(base(R),1e-7)).astype(np.float32); c,b=codes(R,R['run'],pr[g]); G=g2(R,c,b,use); th=fitq(R,lm,G,R['win'],T); return w,th
def apply(E,w,th,use,m0=None):
    X,ok=rf2(E,use); pe=soft(X,ok,w); lm=np.log(np.maximum(base(E),1e-7)).astype(np.float32); Q=np.stack([qj(E,lm,np.full(len(pe),j),pe,th,use) for j in range(4)],1); pj=pe[:,:4]*(E['sz'][:,:4]>0); pj/=np.maximum(pj.sum(1,keepdims=True),1e-9); pm=(pj[...,None]*Q).sum(1); none=pj.sum(1)<.5; pm[none]=base(E)[none]; return pj,Q,pm
if __name__=='__main__':
    n=7; y=sys.argv[1]; A=load(n); A['H']=hist(A,n); d=A['meta'][:,0]; tr=d<f'{y}-01-01'; te=(d>=f'{y}-01-01')&(d<=f'{y}-12-31'); E=sub(A,te); a=np.arange(te.sum()); ref=None
    for use in sys.argv[2:]:
        t0=time.time(); w,th=learn(A,tr,use,3); pj,Q,pm=apply(E,w,th,use); l=-np.log(np.maximum(pm[a,E['win']],1e-7)); ref=l if ref is None else ref; x=ref-l; k=E['run']>=0; lr=-np.log(np.maximum(pj[a[k],np.clip(E['run'][k],0,3)],1e-4)).mean(); ev=pm*E['V']; m=(ev>=1.1)&(E['V']>=10)&(E['V']<=300); c=np.where(m,1/np.maximum(E['V'],1),0).sum(1); h=m[a,E['win']]
        print(y,use,f"目{l.mean():.4f}（基本との差 {1000*x.mean():+.2f}±{1000*x.std()/len(x)**.5:.2f}） 逃げる線{lr:.4f}｜参考 1.1以上 {int((c>0).sum())}レース 当たり{h.sum()} 回収{100*h.sum()/c.sum():.0f}%",round(time.time()-t0),'秒',flush=True)
