import pickle,numpy as np
R=[pickle.load(open(f'tk/res2_{y}.pkl','rb')) for y in('2024','2025','2026')]; rng=np.random.default_rng(0)
def ci(x,k=2000): m=np.array([x[rng.integers(0,len(x),len(x))].mean() for _ in range(k//4)]); return np.round(np.percentile(m,[2.5,97.5]),2)
cat=lambda k:np.concatenate([r[k] for r in R]); yy=np.concatenate([[r['y']]*len(r['win']) for r in R]); print('レース',len(yy))
print('◆当て方（1レースあたり、千分率。大きいほど良い）')
for v in'AEFDG': d=1000*(cat('l'+v)-cat('mk')); print(v,'市場との差',round(d.mean(),1),ci(d),{r['y']:round(1000*(r['l'+v]-r['mk']).mean(),1) for r in R})
for v in'EFDG': d=1000*(cat('l'+v)-cat('lA')); print(v,'−A',round(d.mean(),2),ci(d),{r['y']:round(1000*(r['l'+v]-r['lA']).mean(),2) for r in R})
k=(cat('run')>=0)&(cat('run')<4); d=1000*(cat('cB')-cat('cA'))[k]; print('逃げた線が分かっているとき B−A',round(d.mean(),2),ci(d),{r['y']:round(1000*(r['cB']-r['cA'])[(r['run']>=0)&(r['run']<4)].mean(),2) for r in R})
V=cat('V')
for lo,hi in((0,10),(10,50),(50,200),(200,1e9)): g=(V>=lo)&(V<hi); print(f'  当たり目{lo}〜{hi:.0f}倍',g.sum(),{v:(round(1000*(cat("l"+v)-cat("lA"))[g].mean(),2),ci(1000*(cat("l"+v)-cat("lA"))[g])) for v in'EFD'})
print('◆単騎が逃げる見込み'); s,t=cat('s'),cat('isolo'); print('実際',t.mean().round(4),'見込み',s.mean().round(4))
for lo,hi in((0,.01),(.01,.03),(.03,.06),(.06,.12),(.12,.25),(.25,1)): g=(s>=lo)&(s<hi); print(f'  {lo:.0%}〜{hi:.0%}',g.sum(),'見込み',s[g].mean().round(3),'実際',t[g].mean().round(3))
o=np.argsort(s); rk=np.empty(len(s)); rk[o]=np.arange(len(s)); n1=t.sum(); print('  見分け（0.5＝でたらめ、1＝完全）',round((rk[t].sum()-n1*(n1-1)/2)/(n1*(len(t)-n1)),3))
print('◆買った結果（50〜200倍・画面と同じ条件・単騎のいるレース）')
f=lambda b:100*b[:,1].sum()/b[:,0].sum()
BA=cat('bA'); pr={}
ix=[rng.integers(0,len(BA),len(BA)) for _ in range(600)]
for v in'AEFDG': b=cat('b'+v); m=np.array([f(b[i]) for i in ix]); pr[v]=m; w=b[:,0]>0; print(v,'レース',w.sum(),'点',int(b[:,3].sum()),'当たり',(b[:,1]>0).sum(),'回収',round(f(b),1),np.round(np.percentile(m,[2.5,97.5])),{r['y']:round(f(r['b'+v])) for r in R},'逃げの読み',round((b[w,2]==cat('run')[w]).mean(),3),'差',np.round(np.percentile(m-pr['A'],[2.5,97.5])))
a,b=cat('bA'),cat('bD'); print('Aだけ買った',((a[:,0]>0)&(b[:,0]==0)).sum(),round(f(a[(a[:,0]>0)&(b[:,0]==0)])),'Dだけ買った',((b[:,0]>0)&(a[:,0]==0)).sum(),round(f(b[(b[:,0]>0)&(a[:,0]==0)])))
