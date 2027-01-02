import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,pickle,rat; from eng import codes,load; from miss import bought
def tick(z,P,F):
    """買った目を1点1行に：レース, 買った時のオッズ, 確定オッズ, 当たり, 傷の数, 傷1, 傷2, 傷3, 市場の見込み, 日付"""
    B,bi,bj,g,_=bought(z); pj=z['pj']; N=len(pj); k,t=np.nonzero(g); i=bi[k]; j=bj[k]; a=np.arange(N); M=pj.shape[1]; C=np.stack([codes(z,np.full(N,x),np.pad(pj,((0,0),(0,max(0,5-M)))))[0] for x in range(M)],1); c3=C[i,j,P[t,2]]; m=np.stack([c3==0,z['V'][i,t]>=200,(z['X'][i,j,6]>=0)&(z['X'][i,j,6]<3)],1); return np.column_stack([i,z['V'][i,t],F[i,t],z['win'][i]==t,m.sum(1),m,z['mk'][i,t],[int(x.replace('-','')) for x in z['meta'][i,0]]]).astype(float)
def show(t,T):
    rng=np.random.default_rng(3); print('■',t,len(np.unique(T[:,0])),'レース',len(T),'点'); u,k=np.unique(T[:,0],return_inverse=True); L=[]
    for nm,m in(('傷0',T[:,4]==0),('傷1つ',T[:,4]==1),('傷2つ以上',T[:,4]>=2),('傷1（先頭の3着残り）',T[:,5]>0),('傷2（200倍以上）',T[:,6]>0),('傷3（得点差が小さい）',T[:,7]>0)):
        q=T[m]; c=(1/q[:,1]).sum(); print(f"   {nm}: {len(q)}点 当{int(q[:,3].sum())}（市場の見込み{q[:,8].sum():.0f}） 同額{100*(q[:,2]*q[:,3]).sum()/max(len(q),1):.0f}% 均等{100*(q[:,3]*q[:,2]/q[:,1]).sum()/max(c,1e-9):.0f}%")
    w=np.clip(3-T[:,4],1,3); g=T[:,2]*T[:,3]; a=np.bincount(k,w),np.bincount(k,w*g),np.bincount(k),np.bincount(k,g); i=rng.integers(0,len(u),(1000,len(u))); X=100*a[1][i].sum(1)/a[0][i].sum(1); Y=100*a[3][i].sum(1)/a[2][i].sum(1); z=T[:,4]==0; Q=lambda v:f'{np.quantile(v,.025):.0f}〜{np.quantile(v,.975):.0f}'; print(f"   一律{100*a[3].sum()/a[2].sum():.0f}%（{Q(Y)}） → 3段階{100*a[1].sum()/a[0].sum():.0f}%（{Q(X)}） 差{100*a[1].sum()/a[0].sum()-100*a[3].sum()/a[2].sum():+.1f}（{Q(X-Y)}）")
if __name__=='__main__':
    k=sys.argv[1]
    if k=='9':
        from eng3 import learn3,apply3,OPT; from eng2 import hist; from eng import sub,base; A=load(9); A['H']=hist(A,9); d=A['meta'][:,0]; al=[]
        for n,y in enumerate(('2024','2025','2026')):
            te=(d>=f'{y}-01-01')&(d<=f'{y}-12-31'); tr=d>='2025-01-01' if y=='2024' else d<f'{y}-01-01'; E=sub(A,te); w,th=learn3(A,tr,OPT['今'],3); pj,Q,pm=apply3(E,w,th,OPT['今']); z=dict(pj=pj,Q=Q.astype(np.float32),pm=pm,V=E['V'],win=E['win'],run=E['run'],mk=base(E).astype(np.float32),sz=E['sz'],X=E['X'],ln=E['ln'],ro=E['ro'],meta=E['meta']); z['mj']=rat.scen(z)[1]; T=tick(z,A['PP'],E['V']); T[:,0]+=n*1e6; al.append(T); print(y,len(E['V']),'レース中',len(np.unique(T[:,0])),'買い')
        show('9車 3年・確定オッズ',np.concatenate(al))
    else:
        A=load(7); ix={i:n for n,i in enumerate(A['meta'][:,4])}
        for nm in('v3','v1'):
            z=dict(pickle.load(open(S+'tr/live7.pkl','rb'))[nm]); q=[ix[i] for i in z['meta'][:,4]]; z.update(X=A['X'][q].copy(),ln=A['ln'][q],ro=A['ro'][q]); show(f'7車 締切{nm[1]}分前のオッズ（41日）',tick(z,A['PP'],z['F']))
