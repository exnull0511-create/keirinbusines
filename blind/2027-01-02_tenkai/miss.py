"""買ったレース（1レース1展開・見送りあり）の外れ方を、段ごとに、見込み（pm）と比べる。python3 miss.py 年"""
import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,rat
def bought(z,ev0=1.1,rt0=1.2,LO=10,HI=300):
    """買った目の行列（レース×目）と、選んだ展開"""
    R=rat.scen(z,LO=LO,HI=HI)[0]; B=rat.best(R,ev0,rt0); i=B[:,0].astype(int); j=B[:,1].astype(int); pj,Q,pm,V=z['pj'][i],z['Q'][i],z['pm'][i],z['V'][i]; lab=(pj[...,None]*Q).argmax(1); ev=pm*V; m=(lab==j[:,None])&(V>=LO)&(V<=HI)&(ev>=1.05); T=np.argsort(-np.where(m,ev,0),1)[:,:5]; g=np.zeros_like(m); np.put_along_axis(g,T,np.take_along_axis(m,T,1),1); return B,i,j,g,lab
if __name__=='__main__':
    y=sys.argv[1]; z=dict(np.load(S+f'tr/t_{y}_7.npz')); z['mj']=np.load(S+f'tr/mj_{y}_7.npy'); P=np.load(S+'tr/d7.npz')['PP']; B,i,j,g,lab=bought(z); n=len(i); a=np.arange(n); W=P[z['win'][i]]; pm=z['pm'][i]; Qj=z['Q'][i][a,j]; run=z['run'][i]; ok=run==j; hit=g[a,z['win'][i]]
    # 買った目の1着・1-2着・3人の組
    f1=np.zeros((n,7),bool); f2=np.zeros((n,49),bool); tr=np.zeros((n,343),bool)
    for q in range(5):
        pass
    r,c=np.nonzero(g); p=P[c]; f1[r,p[:,0]]=1; f2[r,p[:,0]*7+p[:,1]]=1; s=np.sort(p,1); tr[r,s[:,0]*49+s[:,1]*7+s[:,2]]=1; ws=np.sort(W,1)
    k1=f1[a,W[:,0]]; k2=f2[a,W[:,0]*7+W[:,1]]; k3=tr[a,ws[:,0]*49+ws[:,1]*7+ws[:,2]]
    PS=np.sort(P,1); e1=(pm*f1[:,P[:,0]]).sum(1); e2=(pm*f2[:,P[:,0]*7+P[:,1]]).sum(1); e3=(pm*tr[:,PS[:,0]*49+PS[:,1]*7+PS[:,2]]).sum(1); eh=(pm*g).sum(1); mk=z['mk'][i]
    m1=(mk*f1[:,P[:,0]]).sum(1); m2=(mk*f2[:,P[:,0]*7+P[:,1]]).sum(1); m3=(mk*tr[:,PS[:,0]*49+PS[:,1]*7+PS[:,2]]).sum(1); mh=(mk*g).sum(1); L=lambda t,x,e,m:print(f"  {t}: 実際{100*x.mean():.1f}% うちの見込み{100*e.mean():.1f} 市場{100*m.mean():.1f}｜実際/うち {x.mean()/e.mean():.2f}")
    print('■',y,n,'レース'); L('展開が合った',ok,B[:,6],B[:,7]); L('1着の人が買った中にいた',k1,e1,m1); L('1・2着の順番まで',k2,e2,m2); L('3人とも（順番は問わない）',k3,e3,m3); L('的中',hit,eh,mh)
    miss=~hit; cat=np.select([~ok&miss,ok&miss&~k1,ok&miss&k1&~k2&~k3,ok&miss&k3,ok&miss&k2],['①展開が違った','②展開は合ったが1着が違う','③1着は合ったが2着が違う','④3人は合ったが順番が違う','⑤1・2着は合ったが3着が違う'],'的中'); u,c=np.unique(cat,return_counts=True); print('  ',{x:f'{100*v/n:.0f}%' for x,v in zip(u,c)})
    ro=z['ro'][i]; ln=z['ln'][i]; w=W[:,0]; rw=np.where(ro[a,w]==3,'単騎',np.where(ln[a,w]==run,np.array(['逃げた線の先頭','逃げた線の番手','逃げた線の3番手','']) [ro[a,w]],np.array(['別の線の先頭','別の線の番手','別の線の3番手',''])[ro[a,w]])); q=miss; u,c=np.unique(rw[q],return_counts=True); print('   外れたとき誰が勝ったか',{x:f'{100*v/q.sum():.0f}%' for x,v in zip(u,c)})
