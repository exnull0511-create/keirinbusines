"""力比べ：AとB・BとCの結果から、AとCを比べられるか。7車3年。逃げた線の先頭 x と、別の線の先頭 y：y が x より先着したか"""
import pickle,collections,numpy as np,math
S='/tmp/claude-0/s/765423192014/scratchpad/'; O=[o for o in pickle.load(open(S+'tr2/sk/a.pkl','rb')) if o['n']==7 and o['B']]; O.sort(key=lambda o:(o['d'],o['id']))
N=collections.defaultdict(float); M=collections.defaultdict(float); G=collections.defaultdict(float)   # 逃げて粘る力・追って抜く力・役割を分けない力
nr=collections.defaultdict(lambda:[0,0.]); mr=collections.defaultdict(lambda:[0,0.]); H={}; OPP=collections.defaultdict(dict); rows=[]; W=[]; A0=.15; sg=lambda z:1/(1+math.exp(-z)); buf=[]; cur=None
def flush():
    for x,y,w,d in buf:
        e=w-sg(A0+M[y]-N[x]); kx=.35/(1+nr[x][0]/12)+.06; ky=.35/(1+mr[y][0]/12)+.06; N[x]-=kx*e; M[y]+=ky*e; e2=w-sg(A0+G[y]-G[x]); G[y]+=.1*e2; G[x]-=.1*e2
        nr[x][0]+=1; nr[x][1]+=w; mr[y][0]+=1; mr[y][1]+=w; h=H.setdefault((min(x,y),max(x,y)),[0,0]); h[0]+=1; h[1]+=(w if y>x else 1-w); OPP[x][y]=d; OPP[y][x]=d
    buf.clear()
import random; rnd=random.Random(0)
for q,o in enumerate(O):
    if o['d']!=cur: flush(); cur=o['d']
    bl=next((l for l in o['L'] if o['B'] in l),None)
    if not bl: continue
    x=bl[0]; nx=o['e'][x][0]; sc=lambda c:o['e'][c][1] or np.nan; f=np.zeros((7,6)); f[x-1,0]=1
    for c in bl[1:2]: f[c-1,1]=1
    for l in o['L']:
        if l is bl: continue
        y=l[0]; ny=o['e'][y][0]
        if x not in o['rk'] or y not in o['rk']: continue
        w=float(o['rk'][y]<o['rk'][x]); h=H.get((min(nx,ny),max(nx,ny)),[0,0]); hw=(h[1] if ny>nx else h[0]-h[1]); gap=M[ny]-N[nx]
        com=-1
        if o['d']>='2026-01-01' and rnd.random()<.05: com=sum(1 for z in OPP[nx] if z in OPP[ny] and OPP[nx][z]>='2025-06')
        rows.append((int(o['d'][:4]),w,gap,G[ny]-G[nx],(mr[ny][1]+4*.54)/(mr[ny][0]+4)+(nr[nx][1]+4*.54)/(nr[nx][0]+4)-1.08,(sc(y)-sc(x)),math.log(max(o['w1'][y-1],1e-4)/max(o['w1'][x-1],1e-4)),math.log(max((o['w1']+o['w2']+o['w3'])[y-1],1e-3)/max((o['w1']+o['w2']+o['w3'])[x-1],1e-3)),h[0],(hw+1)/(h[0]+2)-.5,min(nr[nx][0],mr[ny][0]),com,len(l)==1)); buf.append((nx,ny,w,o['d']))
        f[y-1,2]=gap
        for c in l[1:2]: f[c-1,3]=gap
    gs=[M[o['e'][l[0]][0]]-N[nx] for l in o['L'] if l is not bl]; f[x-1,4]=max(gs or [0]); 
    for c in bl[1:2]: f[c-1,5]=max(gs or [0])
    win=next((c for c,r in o['rk'].items() if r==1),None)
    if win: W.append((int(o['d'][:4]),win-1,np.log(np.maximum(o['w1'],1e-4)),f))
Z=np.array(rows,float); Z[np.isnan(Z)]=0; yr=Z[:,0]; y=Z[:,1]; print('組',len(Z),'抜いた割合',y.mean().round(3)); t=yr==2026; print(f"2026年の組で、過去に同じ立場で直接戦ったことがある {100*(Z[t,8]>0).mean():.0f}% 2回以上{100*(Z[t,8]>1).mean():.0f}%｜過去半年〜1年の共通の相手（抜き取り）真ん中{np.median(Z[Z[:,11]>=0,11]):.0f}人 0人{100*(Z[Z[:,11]>=0,11]==0).mean():.0f}%")
def lr(X,y,l2=1.):
    X=np.c_[np.ones(len(X)),X]; w=np.zeros(X.shape[1])
    for _ in range(12): p=1/(1+np.exp(-X@w)); w+=np.linalg.solve((X*(p*(1-p))[:,None]).T@X+l2*np.eye(len(w)),X.T@(y-p)-l2*w)
    return w
def run(nm,c,ref=None,sel=None):
    L=[]; C=[]
    for Y in(2025,2026):
        a=yr<Y; b=yr==Y
        if sel is not None: b=b&sel
        w=lr(Z[a][:,c],y[a]); p=1/(1+np.exp(-np.c_[np.ones(b.sum()),Z[b][:,c]]@w)); L.append(np.log(np.where(y[b]>0,p,1-p))); C.append((p>.5)==(y[b]>0))
    L=np.concatenate(L); s=f"  {nm}: 先着を当てた{100*np.concatenate(C).mean():.1f}% 見込み{100*np.exp(L.mean()):.2f}%"
    if ref is not None: d=L-ref; s+=f" 改善{1000*d.mean():+.1f}±{1960*d.std()/len(d)**.5:.1f}"
    print(s); return L
b=run('何も見ない',[8][:0]); run('得点の差',[5],b); run('生の勝率（相手の強さを見ない）',[4],b); r=run('役割別の力比べ（相手の強さ込み）',[2],b); run('役割を分けない力比べ',[3],b); a=run('得点＋役割別の力比べ',[5,2],b); m=run('市場だけ',[6,7],b); run('市場＋役割別の力比べ',[6,7,2],m); run('市場＋得点',[6,7,5],m); run('市場＋力比べ＋直接対決',[6,7,2,9],m)
for nm,s in(('直接戦ったことがない組',Z[:,8]==0),('直接戦った組',Z[:,8]>0)):
    print(nm); q=run('得点の差',[5],None,s); run('得点＋力比べ',[5,2],q,s); run('得点＋力比べ＋直接対決',[5,2,9],q,s); u=run('市場',[6,7],None,s); run('市場＋力比べ',[6,7,2],u,s)
g=Z[:,2]; t=yr>=2025; k=np.quantile(g[t],[.2,.4,.6,.8]); i=np.digitize(g,k); print('力の差5段（追う側が弱い→強い） 抜いた割合',[f"{100*y[t&(i==j)].mean():.0f}%" for j in range(5)])
# 1着：逃げる線が分かっていたら → さらに力比べを足したら
yw=np.array([w[0] for w in W]); ww=np.array([w[1] for w in W]); off=np.stack([w[2] for w in W]); F=np.stack([w[3] for w in W]); ar=np.arange(len(yw))
def fitw(X,off,y):
    w=np.zeros(X.shape[2]); a=np.arange(len(y))
    for _ in range(8): u=off+X@w; p=np.exp(u-u.max(1,keepdims=True)); p/=p.sum(1,keepdims=True); mu=(p[...,None]*X).sum(1); w+=np.linalg.solve(np.einsum('im,imj,imk->jk',p,X,X)-mu.T@mu+np.eye(len(w)),(X[a,y]-mu).sum(0)-w)
    return w
def ev(nm,c,ref=None):
    L=[];C=[]
    for Y in(2025,2026):
        a=yw<Y;b=yw==Y; w=fitw(F[a][:,:,c],off[a],ww[a]) if c else np.zeros(0); u=off[b]+(F[b][:,:,c]@w if c else 0); u=u-u.max(1,keepdims=True); p=np.exp(u); p/=p.sum(1,keepdims=True); L.append(np.log(p[np.arange(b.sum()),ww[b]])); C.append(p.argmax(1)==ww[b])
    L=np.concatenate(L); print(f"  1着 {nm}: 的中{100*np.concatenate(C).mean():.1f}% 見込み{100*np.exp(L.mean()):.2f}%"+('' if ref is None else f" 改善{1000*(L-ref).mean():+.1f}±{1960*(L-ref).std()/len(L)**.5:.1f}")); return L
m=ev('市場だけ',[]); r=ev('＋逃げた線が分かる',[0,1],m); ev('＋逃げた線＋力比べ',[0,1,2,3,4,5],r)
