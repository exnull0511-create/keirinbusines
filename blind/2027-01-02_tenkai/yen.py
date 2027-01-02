import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np; Y=(2024,2025,2026); rng=np.random.default_rng(5)
PL={'一律':lambda m:np.full(len(m),2.),'一律・傷2つ以上は見送り':lambda m:np.where(m>=2,0,2.),'3段階 300・200・100円':lambda m:np.clip(3-m,1,3).astype(float),'3段階・傷2つ以上は見送り（300・200・0円）':lambda m:np.clip(3-m,0,3)*(m<2)*1.,'逆向き（100・200・300円。比べる用）':lambda m:np.clip(1+m,1,3).astype(float)}
for nm in sys.argv[1:]:
    Ts=[]
    for y in Y:
        d=dict(np.load(S+f'tr/tk2_{y}_{nm}.npz')); c=d['ch']; m=(d['c3']==0)*1+(d['V']>=200)+((d['sc']>=0)&(d['sc']<3)); Ts.append([v[c] for v in(d['r'],d['V'],d['hit'],m,d['date'])])
    print('■7車',nm); m=np.concatenate([t[3] for t in Ts]); V=np.concatenate([t[1] for t in Ts]); h=np.concatenate([t[2] for t in Ts])
    for a,t in((0,'傷0'),(1,'傷1つ'),(2,'傷2つ以上')): q=(m==a) if a<2 else m>=2; print(f"   {t}: {q.sum()}点 当{h[q].sum()} 同額{100*(V*h)[q].sum()/q.sum():.0f}%",[f"{100*(x[1]*x[2])[(x[3]==a) if a<2 else x[3]>=2].sum()/((x[3]==a) if a<2 else x[3]>=2).sum():.0f}" for x in Ts])
    base=None
    for t,f in PL.items():
        C=[];G=[];yr=[];days=0;D=[]
        for r,v,hh,mm,dt in Ts:
            w=f(mm); o=np.lexsort((r,dt)); w,v2,h2,r2,d2=w[o],v[o],hh[o],r[o],dt[o]; u,k=np.unique(np.char.add(d2.astype(str),np.char.mod('%06d',r2)),return_inverse=True); c=np.bincount(k,w)*100; g=np.bincount(k,w*v2*h2)*100; C.append(c);G.append(g);yr.append(round(100*g.sum()/c.sum())); du,dk=np.unique(d2,return_inverse=True); days+=len(du); D.append(np.bincount(dk,w*100))
        c,g=np.concatenate(C),np.concatenate(G); p=np.cumsum(g-c); dd=(np.maximum.accumulate(np.r_[0,p])[1:]-p).max(); i=rng.integers(0,len(c),(600,len(c))); b=100*g[i].sum(1)/c[i].sum(1); dy=np.concatenate(D); print(f"   {t}: {100*g.sum()/c.sum():.0f}%（{np.quantile(b,.025):.0f}〜{np.quantile(b,.975):.0f}） 年{yr} 1日{dy.mean():,.0f}円（{(c>0).sum()/days:.0f}レース） 3年の損益{(g-c).sum():+,.0f}円 一番深いへこみ{dd:,.0f}円")
