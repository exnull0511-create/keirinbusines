import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,rat; y=sys.argv[1]; z=dict(np.load(S+f'tr/t_{y}_7.npz')); z['mj']=np.load(S+f'tr/mj_{y}_7.npy')
for lo,hi in((10,300),(50,300),(30,300)):
    B=rat.best(rat.scen(z,LO=lo,HI=hi)[0],1.1,1.2); rat.rep(f'{y} {lo}〜{hi}倍',B)
    if lo!=30: [rat.rep(f'{y} {lo}〜{hi}倍 {t}',B[np.isin(z["meta"][B[:,0].astype(int),1],[k])]) for k,t in(('S','S級'),('A','A級'),('C','チャレンジ'))]
