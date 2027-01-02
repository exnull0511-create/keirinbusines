import pickle,numpy as np
R=[pickle.load(open(f'tk/res2_{y}.pkl','rb')) for y in('2024','2025','2026')]; FE=pickle.load(open('tk/feat.pkl','rb')); rng=np.random.default_rng(0)
cat=lambda k:np.concatenate([r[k] for r in R]); b=cat('bA'); s,t,run,yy=cat('s'),cat('isolo'),cat('run'),np.concatenate([[r['y']]*len(r['win']) for r in R]); ids=sum([r['id'] for r in R],[])
p0=np.concatenate([np.load(f'tk/j_{y}_{y}.npz')['p'].sum(1)[[i for i,k in enumerate(pickle.load(open(f'tk/d_{y}.pkl','rb'))['id']) if k in FE and FE[k][2]]] for y in('2024','2025','2026')]); ok=p0>.5; print('線の見込みが無いレース',(~ok).sum(),'単騎が逃げた',t[~ok].mean().round(3))
sel=s[ok]; u=t[ok]; rk=np.empty(len(sel)); rk[np.argsort(sel)]=np.arange(len(sel)); n1=u.sum(); print('線のあるレース',ok.sum(),'逃げた',u.mean().round(4),'見分け',round((rk[u].sum()-n1*(n1-1)/2)/(n1*(len(u)-n1)),3))
w=b[:,0]>0; f=lambda g:100*b[g,1].sum()/b[g,0].sum()
def show(n,g):
    g=np.flatnonzero(g&w); m=[f(g[rng.integers(0,len(g),len(g))]) for _ in range(500)]; print(n,len(g),'単騎が逃げた',f'{t[g].mean():.1%}','読み',f'{(b[g,2]==run[g]).mean():.1%}','当たり',(b[g,1]>0).sum(),'回収',round(f(g)),np.round(np.percentile(m,[2.5,97.5])),{y:round(f(g[yy[g]==y])) for y in('2024','2025','2026')})
for lo,hi in((0,.02),(.02,.05),(.05,.1),(.1,.2),(.2,1)): show(f'単騎の逃げ見込み{lo:.0%}〜{hi:.0%}',(s>=lo)&(s<hi))
com=np.array([FE[i][0][:,4].max() for i in ids])>0; mk=np.array([(FE[i][0][:,1]+FE[i][0][:,2]).max() for i in ids])>0
show('単騎のコメントが自力',com); show('　それ以外',~com); show('印が先行・カマシ・押え先・まくり',mk); show('　それ以外',~mk)
e=cat('bG'); w2=e[:,0]>0; print('G 逃げ込み',w2.sum())
