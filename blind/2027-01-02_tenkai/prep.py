"""7車・6車・9車の全レースを数の表にする。役割は線ごとに（先頭0・番手1・3番手以降2・単騎3）、目は順列順。保存 tr/d{n}.npz"""
import pickle,numpy as np,itertools,sys
S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; n=int(sys.argv[1])
O=pickle.load(open(S+'sk/a.pkl','rb')); LP=pickle.load(open(S+'sk/lp.pkl','rb'))[0]
I=[i for i,o in enumerate(O) if o['n']==n and o['B'] and all(any(v==k for v in o['rk'].values()) for k in(1,2,3))]
PP=np.array(list(itertools.permutations(range(n),3))); K={tuple(p):j for j,p in enumerate(PP)}; N=len(I); M=5
V=np.zeros((N,len(PP)),np.float32); ln=np.full((N,n),-1,np.int8); ro=np.zeros((N,n),np.int8); lp=np.zeros((N,M)); sz=np.zeros((N,M),np.int8); run=np.full(N,-1,np.int8); win=np.zeros(N,np.int16); X=np.zeros((N,M,9)); meta=[]
for a,i in enumerate(I):
    o=O[i]; V[a]=o['v']; L=sorted([l for l in o['L'] if len(l)>1],key=lambda l:-float(LP[i].get(l[0],0)))[:M]; T=[l[0] for l in o['L'] if len(l)==1]
    for j,l in enumerate(L):
        sz[a,j]=len(l); lp[a,j]=LP[i].get(l[0],0)
        for k,c in enumerate(l): ln[a,c-1]=j; ro[a,c-1]=min(k,2)
        e=o['e'][l[0]]; b2=o['e'][l[1]]; t=o['tac'].get(l[0])
        X[a,j]=[t=='先行',t in('押え先','カマシ'),t=='自在',e[3],e[2],len(l),e[1]-b2[1],sum(1 for q in L if q is not l and o['tac'].get(q[0])=='先行'),o['w1'][[c-1 for c in l]].sum()]
        if o['B'] in l: run[a]=j
    for c in T: ro[a,c-1]=3
    rk={v:k for k,v in o['rk'].items() if v in(1,2,3)}; win[a]=K[rk[1]-1,rk[2]-1,rk[3]-1]; meta.append((o['d'],o['cl'],o['ve'],o['rt'],o['id'],i))
np.savez(S+f'tr/d{n}.npz',V=V,ln=ln,ro=ro,lp=lp,sz=sz,run=run,win=win,X=X,meta=np.array(meta),PP=PP); print(n,N,'逃げたのが線でない',(run<0).mean().round(3),'線の数',np.bincount((sz>0).sum(1)))
