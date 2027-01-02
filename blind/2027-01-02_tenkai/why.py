import sys; S='/tmp/claude-0/s/765423192014/scratchpad/'; sys.path.insert(0,S+'tr')
import numpy as np,buy,pickle; from eng import codes; y=sys.argv[1]; z=dict(np.load(S+f'tr/t_{y}_7.npz')); N=len(z['win']); a=np.arange(N); z['PP']=np.load(S+'tr/d7.npz')['PP']
# ① 市場の展開の見込みを、うちの見込みを使わずに逆算（同じ重みから始めて、あてはまるまで繰り返す）
I=np.random.default_rng(0).choice(N,5000,False); Q=z['Q'][I].astype(float); ok=z['sz'][I][:,:4]>0; mk=z['mk'][I]; w=ok/ok.sum(1,keepdims=True)
for _ in range(60): J=w[...,None]*Q; J/=np.maximum(J.sum(1,keepdims=True),1e-12); w=(mk[:,None]*J).sum(2)
run=z['run'][I]; k=(run>=0)&(run<4); b=np.arange(len(I)); L=lambda p:-np.log(np.clip(p[b[k],run[k]],.01,1)).mean(); pj=z['pj'][I]
print(y,'逃げる線の外れ具合 うち',round(L(pj),4),'市場の目から逆算',round(L(w),4),'半々',round(L((pj+w)/2),4)); rt=pj/np.maximum(w,.02); rn=(run[:,None]==np.arange(4))
for lo,hi in((0,.7),(.7,.9),(.9,1.1),(1.1,1.4),(1.4,99)): m=ok&(rt>=lo)&(rt<hi); print(f'   割安度{lo}〜{hi}：{m.sum()}本 うち{100*pj[m].mean():.0f} 市場{100*w[m].mean():.0f} 実際{100*rn[m].mean():.0f}')
# ② 1レース1展開の買い目は、どの決まり方か
pj,Q,pm,V=z['pj'],z['Q'],z['pm'],z['V']; J=pj[...,None]*Q; lab=J.argmax(1); ev=pm*V; good=(V>=10)&(V<=300)&(ev>=1.05); best=np.zeros(N)-1; val=np.zeros(N); tk=np.zeros_like(good)
for j in range(4):
    m=(lab==j)&good; T=np.argsort(-np.where(m,ev,0),1)[:,:5]; g=np.take_along_axis(m,T,1); e=np.where(g,np.take_along_axis(ev,T,1),0).sum(1)/np.maximum(g.sum(1),1); u=e>val; val[u]=e[u]; best[u]=j; r=np.nonzero(u)[0]; tk[r]=False; rr,cc=np.nonzero(g[r]); tk[r[rr],T[r][rr,cc]]=True
tk[val<1.1]=False; i,t=np.nonzero(tk); c,_=codes(z,np.maximum(best,0).astype(int),np.pad(pj,((0,0),(0,1)))); NM=['逃先','逃番','逃3','人先','人番','人3','他先','他番','他3','単騎']; f=c[i[:,None],z['PP'][t]]; key=f[:,0]*100+f[:,1]*10+f[:,2]; hit=z['win'][i]==t
np.save(S+f'tr/f_{y}.npy',np.stack([key,hit,1/V[i,t],z['mk'][i,t],i,V[i,t]*hit],1)); print('買ったレース',len(set(i)),'点',len(i),'当たり',hit.sum())
