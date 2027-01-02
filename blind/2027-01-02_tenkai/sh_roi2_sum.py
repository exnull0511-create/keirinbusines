import pickle,numpy as np,sys
S='/tmp/claude-0/s/765423192014/scratchpad/'; R={y:pickle.load(open(S+f'sh/roi2_{y}.pkl','rb')) for y in(2024,2025,2026)}; rng=np.random.default_rng(1); ST={'同額':lambda m:np.ones(len(m)),'3段階':lambda m:np.choose(np.minimum(m,2),[3.,2.,0.])}
for st,f in ST.items():
    A={}
    for nm in('今','全部入り','両方そろった目'):
        C=[];G=[];t=[]
        for y in R: r=R[y][nm]; w=f(r['mark']); c,g=np.bincount(r['i'],w,r['n']),np.bincount(r['i'],w*r['hit']*r['V'],r['n']); C.append(c);G.append(g); t.append(f"{100*g.sum()/c.sum():.0f}")
        c,g=np.concatenate(C),np.concatenate(G); A[nm]=(c,g); q=lambda k:np.concatenate([R[y][nm][k] for y in R]); k=f(q('mark'))>0; h,e,p=q('hit')[k],q('mk')[k],q('pm')[k]; u=rng.integers(0,len(c),(300,len(c))); b=100*g[u].sum(1)/c[u].sum(1); print(f"{st} {nm}: 回収{100*g.sum()/c.sum():.0f}%（{np.quantile(b,.025):.0f}〜{np.quantile(b,.975):.0f}） 年{t} 買ったレース{(c>0).sum()} 点{k.sum()} 当{h.sum()}（市場の見込み{e.sum():.0f}の{h.sum()/e.sum():.2f}倍・うちの見込み{p.sum():.0f}） 的中{100*h.sum()/(c>0).sum():.1f}%")
print('見込み×オッズの段ごと（50〜300倍の全部の目・同額）'); B=np.array([[x for x in R[y]['band']] for y in R])
for k in range(7): x=B[:,k]; print(f"  {x[0,0]:.2f}〜{x[0,1]:.2f}: {int(x[:,2].sum())}点 当{int(x[:,3].sum())} うちの見込み{x[:,5].sum():.0f} 回収{100*x[:,4].sum()/x[:,2].sum():.0f}% 年{[f'{100*v[4]/v[2]:.0f}' for v in x]}")
