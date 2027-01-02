"""似た外れ方を2年で選び、残りの年の「1レース1展開」の買い目から外す。python3 loo2.py 版"""
import sys,numpy as np
S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; Y=(2024,2025,2026); SD={}
def segs(d):
    o={}
    def b(nm,k,ed):
        for a,c in zip(ed[:-1],ed[1:]): o[f'{nm}{a}-{c}']=(d[k]>=a)&(d[k]<c)
    b('オッズ','V',[10,20,30,50,80,120,200,301]); b('逃げる見込み','pj',[0,.35,.5,.65,.8,1.1]); b('割安度','rt',[0,1,1.2,1.4,1.7,99]); b('級','cl',[0,1,2,3]); b('バンク','bank',[3,4,5,6]); b('種別','fin',[0,1,2,3]); b('線の数','nl',[1,2,3,4]); b('車数','sz',[2,3,4,8]); b('単騎数','nsin',[0,1,2,3,7]); b('作戦','tac',[0,1,2,3,4]); b('得点差','sc',[-99,-6,-3,0,3,99]); b('1着3内','w3a',[0,.35,.5,.65,.8,1.01]); b('2着3内','w3b',[0,.35,.5,.65,.8,1.01]); b('3着3内','w3c',[0,.1,.2,.35,.5,.65,1.01]); b('勝切','h1',[-9,-.15,0,.12,9]); b('2着過去','h3b',[-9,-.04,.02,.08,9]); b('3着過去','h3c',[-9,-.04,.02,.08,9])
    for x in range(10):
        for q in '123': o[f'{q}着の役{x}']=d['c'+q]==x
    return o
base=lambda d:(d['ev']>=1.05)&(d['rt']>=1.2)
def load(nm): D={y:dict(np.load(S+f'tr/tk2_{y}_{nm}.npz')) for y in Y}; return D,{y:segs(D[y]) for y in Y}
def pick(D,SG,tr,n=6,c=.88):
    sc=[]
    for k in SG[tr[0]]:
        h=[D[v]['hit'][SG[v][k]&base(D[v])].sum() for v in tr]; e=[D[v]['pm'][SG[v][k]&base(D[v])].sum() for v in tr]
        if sum(e)<30: continue
        sc.append(((sum(h)-c*sum(e))/sum(e)**.5,max(a/b for a,b in zip(h,e)),k))
    sc.sort(); return [k for z,m,k in sc if z<-1 and m<.85][:n]
def marks(SG,bad,n): 
    m=np.zeros(n,int)
    for k in bad: m+=SG[k]
    return m
def race(d,m): # 均等：払戻100円にそろえる費用と払戻をレースごとに
    r=d['r'][m]; u,k=np.unique(r,return_inverse=True); return np.bincount(k,1/d['V'][m]),np.bincount(k,d['hit'][m]),np.bincount(k),np.bincount(k,d['V'][m]*d['hit'][m])
def line(Q,rng):
    c,h,n,f=(np.concatenate(x) for x in zip(*Q)); i=rng.integers(0,len(c),(800,len(c))); a=100*h[i].sum(1)/c[i].sum(1); b=100*f[i].sum(1)/n[i].sum(1); q=lambda x:f'{np.quantile(x,.025):.0f}〜{np.quantile(x,.975):.0f}'; return f'{len(c)}R {n.sum()/len(c):.1f}点 当{int(h.sum())} 均等{100*h.sum()/c.sum():.0f}%（{q(a)}） 同額{100*f.sum()/n.sum():.0f}%（{q(b)}）'
if __name__=='__main__':
    nm=sys.argv[1]; D,SG=load(nm); rng=np.random.default_rng(1); K,X,A=[],[],[]; BAD={}
    for y in Y:
        bad=pick(D,SG,[v for v in Y if v!=y]); BAD[y]=bad; d=D[y]; mk=marks(SG[y],bad,len(d['r'])); a,k,x=(race(d,d['ch']&q) for q in(mk>=0,mk==0,mk>0)); A.append(a);K.append(k);X.append(x); f=lambda t:f'均等{100*t[1].sum()/t[0].sum():.0f} 同額{100*t[3].sum()/t[2].sum():.0f} 当{int(t[1].sum())}'; print(nm,y,'外す',bad,'｜前',f(a),'｜後',f(k),'｜外した分',f(x))
    print(nm,'前',line(A,rng)); print(nm,'後',line(K,rng)); print(nm,'外した分',line(X,rng)); obs=sum(k[1].sum() for k in K)/sum(k[0].sum() for k in K)
    # 偶然の確かめ：でたらめに同じ数の区分を選んだら、残りの回収はどれくらいになるか
    ks=[k for k in SG[2024]]; g=[]
    for _ in range(300):
        H=C=0
        for y in Y: b=list(rng.choice(ks,len(BAD[y]),replace=False)); d=D[y]; m=d['ch']&(marks(SG[y],b,len(d['r']))==0); H+=d['hit'][m].sum(); C+=(1/d['V'][m]).sum()
        g.append(H/C)
    g=np.array(g); print(nm,f'でたらめに選んだとき 真ん中{100*np.median(g):.0f}%・上位5%が{100*np.quantile(g,.95):.0f}%・今回{100*obs:.0f}%以上になる割合{100*(g>=obs).mean():.1f}%')
