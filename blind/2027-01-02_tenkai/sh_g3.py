"""効いた情報を全部入れた目の出やすさ（線ごと4通り）→ 50〜300倍の回収。python g3.py 年"""
import numpy as np,sys,time,pickle
S='/tmp/claude-0/s/765423192014/scratchpad/'; sys.path.insert(0,S+'sh'); import e4,g1; t0=time.time(); y=int(sys.argv[1]) if __name__=="__main__" else 0; Y=(2024,2025,2026)
USE=[('r',[0,1,2,3]),('r',[4]),('r',[9]),('r',[6,7]),('c',[0,1])]
def block(z,r,rows,full):
    R4=e4.rider(z,r,e4.score_of(z['meta'][:,4])); out=[]
    for j in range(4) if full else [None]:
        jj=np.full(len(rows),j) if full else z['run'].astype(int); out.append(np.concatenate([R4[np.arange(len(rows)),jj]]+[g1.rblock(z,rows,jj,c) if t=='r' else g1.cblock(z,rows,jj,c) for t,c in USE],2))
    return np.stack(out,1) if full else out[0]
def rows_of(z): return np.array([g1.XI[i] for i in z['meta'][:,4]])
def tr(q):
    z,r=e4.data(q); g=np.flatnonzero((z['run']>=0)&(z['run']<4)); zz={k:v[g] for k,v in z.items() if k not in('pm','mk','V','mj')}; j=zz['run'].astype(int); return np.log(np.maximum(zz['Q'][np.arange(len(g)),j],1e-9)),block(zz,r[g],rows_of(zz),False),zz['win'].astype(int)
if __name__=='__main__':
    A=[tr(q) for q in Y if q!=y]; e4.NF=A[0][1].shape[2]; w=e4.fit(A,30.,4,6000); del A; np.save(S+f'sh/w_all_{y}.npy',w); z,r=e4.data(y); F=block(z,r,rows_of(z),True); Q=np.stack([e4.probs(np.log(np.maximum(z['Q'][:,j],1e-9)),F[:,j],w) for j in range(4)],1).astype(np.float32); pm=(z['pj'][...,None]*Q).sum(1); bad=z['pj'].sum(1)<.5; pm[bad]=z['mk'][bad]
    a=np.arange(len(Q)); h=z['win'].astype(int); l=[np.log(np.maximum(q[a,h],1e-9)) for q in(z['mk'],z['pm'],pm)]; m=l[2]-l[0]; e=l[2]-l[1]; print(y,f"市場からの改善 今{1000*(l[1]-l[0]).mean():+.1f} → 全部入り{1000*m.mean():+.1f}±{1960*m.std()/len(m)**.5:.1f}（今との差{1000*e.mean():+.1f}±{1960*e.std()/len(m)**.5:.1f}） 材料{e4.NF}",round(time.time()-t0),'秒',flush=True); np.savez(S+f'sh/q_{y}.npz',Q=Q,pm=pm.astype(np.float32))
