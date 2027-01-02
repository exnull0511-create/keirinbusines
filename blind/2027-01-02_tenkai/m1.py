"""逃げる線の見込み（簡易な式：線の先頭どうしの条件つきロジット）を年ごとに学習し、次の年に当てる"""
import pickle,numpy as np
S='/tmp/claude-0/s/765423192014/scratchpad/'; A=pickle.load(open(S+'sk/a.pkl','rb')); T={'先行':0,'押え先':1,'カマシ':2,'自在':3}
z=lambda x:x or 0
def feat(r):
    H=[l for l in r['L'] if len(l)>1]; e=r['e']; Ss=sum(z(e[c][2]) for c in e)+1
    X=[]
    for l in H:
        a=e[l[0]]; t=r['tac'].get(l[0]); X.append([np.log(z(a[3])+.5),np.log(z(a[4])+.5),np.log(z(a[5])+.5),(sum(z(e[c][2]) for c in l)+.3)/Ss,len(l)==2,len(l)>=4,(z(a[1])-np.mean([z(e[m[0]][1]) for m in H]))/5,(z(a[7+1])-30)/10,t=='先行',t=='押え先',t=='カマシ',t=='自在',(z(e[l[1]][1])-z(a[1]))/5])
    return H,np.array(X,float)
F=[feat(r) if r['B'] else None for r in A]
def fit(ix):
    G=[(F[i][1],[l[0] for l in F[i][0]].index(A[i]['B'])) for i in ix if F[i] and len(F[i][0])>1 and A[i]['B'] in [l[0] for l in F[i][0]]]
    m=max(len(x) for x,_ in G); k=G[0][0].shape[1]; X=np.zeros((len(G),m,k)); M=np.zeros((len(G),m),bool); Y=np.array([y for _,y in G])
    for i,(x,_) in enumerate(G): X[i,:len(x)]=x; M[i,:len(x)]=1
    w=np.zeros(k)
    for _ in range(12):
        u=np.where(M,X@w,-1e9); p=np.exp(u-u.max(1,keepdims=True)); p/=p.sum(1,keepdims=True); mu=(p[...,None]*X).sum(1); g=(X[np.arange(len(G)),Y]-mu).sum(0)-w
        H=np.einsum('im,imj,imk->jk',p,X,X)-mu.T@mu+np.eye(k); w+=np.linalg.solve(H,g)
    return w
def prob(w,x): u=x@w; p=np.exp(u-u.max()); return p/p.sum()
if __name__=='__main__':
    yr=np.array([int(r['d'][:4]) for r in A]); LP=[None]*len(A)
    W={2024:fit(np.nonzero(yr==2024)[0]),2025:fit(np.nonzero(yr==2024)[0]),2026:fit(np.nonzero(yr<2026)[0]),'all':fit(np.arange(len(A)))}
    for i,r in enumerate(A):
        H,x=feat(r); LP[i]=dict(zip([l[0] for l in H],prob(W[yr[i]],x))) if H else {}
    for y in(2024,2025,2026):
        g=[(LP[i],A[i]['B']) for i in np.nonzero(yr==y)[0] if A[i]['B'] in LP[i] and len(LP[i])>1]; print(y,'一番高い線が逃げた',round(100*np.mean([max(p,key=p.get)==b for p,b in g]),1),'%  当たり具合',round(np.exp(np.mean([np.log(p[b]) for p,b in g])),3),len(g))
    pickle.dump((LP,W),open(S+'sk/lp.pkl','wb')); print(np.round(W['all'],2))
