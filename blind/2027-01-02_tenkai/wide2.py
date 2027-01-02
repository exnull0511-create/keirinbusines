import pickle,numpy as np
S='/tmp/claude-0/s/765423192014/scratchpad/tr2/tr/'; Y=[pickle.load(open(S+f'wd_{y}.pkl','rb')) for y in(2024,2025,2026)]; L=pickle.load(open(S+'wd_v3.pkl','rb')); rng=np.random.default_rng(0)
def q(B,nb=300):
    i=rng.integers(0,len(B),(nb,len(B))); e=100*B[i,3].sum(1)/B[i,2].sum(1); return 100*B[:,3].sum()/B[:,2].sum(),np.quantile(e,.025),np.quantile(e,.975)
def show(t,k):
    Z=[y[0][k] for y in Y]; B=np.concatenate(Z); days=sum(y[2] for y in Y); r=q(B); s=mx=0
    for h in B[:,4]: s=0 if h else s+1; mx=max(mx,s)
    l=L[0][k]; x=q(l) if len(l)>5 else(0,0,0); print(f"{t}: {len(B)/days:.1f}R/日 {B[:,1].mean():.1f}点 合成{np.median(1/B[:,2]):.1f} 的中{100*B[:,4].mean():.1f}% 外れ続き{mx} 均等{r[0]:.0f}%（{r[1]:.0f}〜{r[2]:.0f}） 年{[round(100*z[:,3].sum()/z[:,2].sum()) for z in Z]} 同額{100*B[:,5].sum()/B[:,1].sum():.0f}%｜実{x[0]:.0f}%（{x[1]:.0f}〜{x[2]:.0f}）{len(l)}R当{int(l[:,4].sum())}（市{l[:,6].sum():.0f}）")
for nm,t in(('得','割安な順'),('来','来そうな順')):
    for lo in(10,50):
        for K in(5,10,15,20):
            for F in(0,10) if lo==10 else (0,): show(f'{t} {lo}倍〜 {K}点まで 合成{F}以上',(nm,lo,K,F))
for lo in(10,50):
    for e in(1.05,1.0,.95,.9): show(f'見込み{e}以上を全部（20点まで） {lo}倍〜',('線',lo,e))
    for k in(6,8,10): show(f'見込み1.0以上が{k}点そろう展開だけ {lo}倍〜',('束',lo,k))
for K in(10,15,20): show(f'比べる用：毎レース10倍以上を売れ順に{K}点',('売',10,K))
