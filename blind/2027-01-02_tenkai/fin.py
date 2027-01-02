import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,rat; y=sys.argv[1]; z=dict(np.load(S+f'tr/t_{y}_7.npz')); z['mj']=np.load(S+f'tr/mj_{y}_7.npy'); R0=rat.scen(z,evmin=0)[0]; R1=rat.scen(z)[0]; G=len(z['win'])
R0=R0[R0[:,2]>0]; o=np.lexsort((-R0[:,6],R0[:,0])); T=R0[o]; T=T[np.r_[True,T[1:,0]!=T[:-1,0]]]; out=dict(top=T,comp=rat.best(R0,0,0),skip=rat.best(R1,1.1,1.2))
B=out['skip']; dt=z['meta'][B[:,0].astype(int),0]; h=B[:,4]; run=mx=0
for x in h: run=0 if x else run+1; mx=max(mx,run)
print(y,G,'レース。買ったのは',len(B),f'{100*len(B)/G:.0f}% 1日{len(B)/len(set(z["meta"][:,0])):.1f}レース 的中{100*h.mean():.1f}% 一番長い外れ続き{mx}レース 当たりの倍率の真ん中{np.median(z["V"][B[h>0,0].astype(int),z["win"][B[h>0,0].astype(int)]]):.0f}倍')
np.savez(S+f'tr/fin_{y}.npz',**out)
