"""各時点の隊列（S級の映像）：どの時点まで分かれば1着が当たるか。残り脚（前で風を受けた回数・直前に動いたか）と、最終バック→ゴールの変化"""
import pickle,collections,numpy as np
S='/tmp/claude-0/s/765423192014/scratchpad/'; R=[r for r in pickle.load(open(S+'sh/v.pkl','rb')) if r[0]['n'] in(7,9) and all(sum(len(g) for g in(r[2].get(k) or []))==r[0]['n'] for k in('akaban','dasho','home','back'))]; n=len(R); print('使えるレース',n,collections.Counter(r[0]['n'] for r in R),R[0][0]['d'],R[-1][0]['d'])
K=('akaban','dasho','home','back'); SELF={'先行','カマシ','捲り','巻き返し'}; PH={'打鐘前':0,'打鐘':1,'最終ホーム':2,'最終1〜2角':3}; ok=np.zeros((n,9),bool); off=np.full((n,9),-9.); y=np.zeros(n,int); pos=np.zeros((n,9,4)); out=np.zeros((n,9,4)); fr=np.zeros((n,9,4)); sh=np.zeros((n,9,4)); role=np.zeros((n,9,4)); rk=np.full((n,9),9); ru=np.zeros((n,9,5)); att=np.zeros((n,9,4))
for a,(o,v,t) in enumerate(R):
    for c in o['e']: ok[a,c-1]=1; off[a,c-1]=np.log(max(o['w1'][c-1],1e-4)); rk[a,c-1]=o['rk'].get(c,9)
    y[a]=next(c for c,r in o['rk'].items() if r==1)-1; ln={c:l for l in o['L'] for c in l}
    for k,kk in enumerate(K):
        p=0; prev=[]
        for g in t[kk]:
            for z,c in enumerate(g): pos[a,c-1,k]=p; out[a,c-1,k]=z>0; fr[a,c-1,k]=p==0; sh[a,c-1,k]=any(q in ln[c] for q in prev)
            p+=len(g); prev=g
    for l in o['L']:
        r=o['B'] in l if o['B'] else False
        for k,c in enumerate(l): ru[a,c-1,4 if len(l)==1 else (min(k,1) if r else 2+min(k,1))]=1
        h=v.get(l[0]); e=h and h['tactic'] in SELF; q=PH.get(h['start_where'],9) if h else 9
        for k,c in enumerate(l): att[a,c-1,min(k,1)]=bool(e and q<=2); att[a,c-1,2+min(k,1)]=bool(e and q>2)
N_=np.array([r[0]['n'] for r in R])[:,None]
def fit(X,off,y,ok,l2):
    w=np.zeros(X.shape[2]); a=np.arange(len(y))
    for _ in range(15): u=np.where(ok,off+X@w,-1e9); p=np.exp(u-u.max(1,keepdims=True)); p/=p.sum(1,keepdims=True); mu=(p[...,None]*X).sum(1); w+=np.linalg.solve(np.einsum('im,imj,imk->jk',p,X,X)-mu.T@mu+l2*np.eye(len(w)),(X[a,y]-mu).sum(0)-l2*w)
    return w
f=np.arange(n)*6//n
def cv(nm,X,ref=None,l2=3.):
    L=np.zeros(n); C=np.zeros(n); D=np.zeros(n); X=X*ok[...,None]
    for i in range(6):
        b=f==i; w=fit(X[~b],off[~b],y[~b],ok[~b],l2) if X.shape[2] else np.zeros(0); u=np.where(ok[b],off[b]+X[b]@w,-1e9); p=np.exp(u-u.max(1,keepdims=True)); p/=p.sum(1,keepdims=True); L[b]=np.log(np.maximum(p[np.arange(b.sum()),y[b]],1e-9)); C[b]=p.argmax(1)==y[b]; D[b]=(np.argsort(-p,1)[:,:2]==y[b][:,None]).any(1)
    print(f"  {nm}: 1番手が1着{100*C.mean():.1f}% 2番手まで{100*D.mean():.1f}% 見込み{100*np.exp(L.mean()):.1f}%"+('' if ref is None else f" 市場との差{1000*(L-ref).mean():+.0f}±{1960*(L-ref).std()/n**.5:.0f}")); return L
def at(k): p=pos[:,:,k]; return np.stack([p==0,p==1,p==2,p==3,p/(N_-1),out[:,:,k],sh[:,:,k]],2).astype(float)
m=cv('市場だけ',np.zeros((n,9,0))); cv('＋逃げた線',ru,m); cv('＋逃げた線＋仕掛け',np.c_[ru,att],m)
for k,t in((0,'赤板'),(1,'打鐘'),(2,'最終ホーム'),(3,'最終バック')): cv(f'＋{t}の隊列',at(k),m)
wind=fr[:,:,:3].sum(2); wb=fr.sum(2); g1=pos[:,:,1]-pos[:,:,2]; g2=pos[:,:,2]-pos[:,:,3]; leg=np.stack([wind,np.maximum(g1,0)/3*(1-sh[:,:,2]),np.maximum(g2,0)/3*(1-sh[:,:,3]),np.maximum(-g2,0)/3,fr[:,:,3]*wind],2); cv('＋最終バックの隊列＋残り脚（前で風を受けた回数・直前の動き）',np.concatenate([at(3),leg],2),m); w=fit(np.concatenate([at(3),leg],2)*ok[...,None],off,y,ok,3.); print('   重み',dict(zip(['先頭','2番手','3番手','4番手','後ろほど','外','同じ線の後ろ','風の回数','打→ホで動いた','ホ→バで動いた','ホ→バで下げた','先頭×風'],w.round(2))))
for nn in(7,9):
    s=N_[:,0]==nn; print(f'最終バックの位置ごと {nn}車 {s.sum()}レース'); P=pos[s][:,:nn,3].astype(int); K_=rk[s][:,:nn]; mw=np.exp(off[s][:,:nn]); print('   1着',[f"{100*(K_[P==p]==1).mean():.0f}({100*mw[P==p].mean():.0f})" for p in range(nn)],'3着内',[f"{100*(K_[P==p]<=3).mean():.0f}" for p in range(nn)])
print('最終バック先頭の選手：それまでに先頭だった回数（赤板・打鐘・ホーム）ごと'); L=fr[:,:,3]>0
for c in range(4): s=L&(wind==c)&ok; print(f"   {c}回 {s.sum()}件 1着{100*(rk[s]==1).mean():.0f}% 市場{100*np.exp(off[s]).mean():.0f}% 3着内{100*(rk[s]<=3).mean():.0f}% 平均{rk[s].mean():.1f}着")
mv=g2>0; print('ホーム→バックで前に出た先頭でない選手（風を受けて動いている最中）'); 
for t,s in(('自分で2つ以上上げた',(g2>=2)&(sh[:,:,3]==0)&~L),('線に付いて2つ以上上げた',(g2>=2)&(sh[:,:,3]>0)&~L),('動いていない2〜3番手',(np.abs(g2)<1)&(pos[:,:,3]<=2)&~L),('動いていない4番手以降',(np.abs(g2)<1)&(pos[:,:,3]>2)),('下げた',g2<=-2)): s=s&ok; print(f"   {t} {s.sum()}件 1着{100*(rk[s]==1).mean():.0f}% 市場{100*np.exp(off[s]).mean():.0f}% 3着内{100*(rk[s]<=3).mean():.0f}% バック{pos[s][:,3].mean()+1:.1f}番手→{rk[s].mean():.1f}着")
win=[pos[a,y[a],3] for a in range(n)]; print('1着の最終バックの位置',[f"{i+1}番手{100*np.mean(np.array(win)==i):.0f}%" for i in range(9)]); sw=np.mean([next((pos[a,c,3]==0 for c in range(9) if rk[a,c]==1)) for a in range(n)]); ch=[len(set(np.flatnonzero(ok[a]&(pos[a,:,3]<3)))&set(np.flatnonzero(ok[a]&(rk[a]<=3)))) for a in range(n)]; print('最終バックの前3人のうち3着内に残った人数',[f"{i}人{100*np.mean(np.array(ch)==i):.0f}%" for i in range(4)])
