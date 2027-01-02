import pickle,numpy as np,collections,math
from itertools import permutations
S='/tmp/claude-0/s/765423192014/scratchpad/sh/out/'; Z=pickle.load(open(S+'hazu.pkl','rb')); F,Y,cost,back,hit,own,mkp=(Z[k] for k in('F','Y','cost','back','hit','own','mkp')); n=len(Y); B=pickle.load(open(S+'miss.pkl','rb')); M=pickle.load(open(S+'meta.pkl','rb'))
v=np.array([M.get(b['id'],{}).get('venue') for b in B]); u=F['天気']=='不明'; print('天気不明の場',collections.Counter(v[u]).most_common(6)); dome=np.isin(v,['前橋','小倉','千葉']); F['屋根']=np.where(dome,'屋根あり','屋根なし'); F['天気']=np.where(dome,'屋根あり',F['天気'])
rng=np.random.default_rng(0); roi=lambda m:100*back[m].sum()/max(1,cost[m].sum())
def ci(m):
    i=np.flatnonzero(m); k=rng.integers(0,len(i),(600,len(i))); return np.quantile(100*back[i][k].sum(1)/cost[i][k].sum(1),[.025,.975])
e=own*hit.sum()/own.sum(); res=[]
for k,x in F.items():   # その特徴で当たり方が本当に違うか（混ぜ直した場合と比べる）
    c=np.unique(x,return_inverse=True)[1]; G=c.max()+1; f=lambda h:(((np.bincount(c,h,G)-E)**2)/E).sum(); E=np.bincount(c,e,G); t=f(hit.astype(float)); s=[f((rng.random(n)<e).astype(float)) for _ in range(400)]; res.append((np.mean(np.array(s)>=t),k))
res.sort(); print('偶然でもこれ以上の差が出る割合（小さいほど本物らしい）',[(k,round(float(p),3)) for p,k in res[:8]],'特徴の数',len(res),'5%未満',sum(p<.05 for p,_ in res))
# 2年で悪い区分を選び、残り1年で
print('■2年とも回収95%未満の区分を選び、残りの年で試す')
for y in(2024,2025,2026):
    o=[q for q in(2024,2025,2026) if q!=y]; bad=[(k,g) for k,x in F.items() for g in set(x) if (x==g).sum()>800 and all(roi((x==g)&(Y==q))<95 for q in o)]; m=np.zeros(n,bool)
    for k,g in bad: m|=F[k]==g
    print(y,len(bad),bad[:9],f'選んだ区分に入る{(m&(Y==y)).sum()}R 回収{roi(m&(Y==y)):.0f} 入らない{(~m&(Y==y)).sum()}R {roi(~m&(Y==y)):.0f}')
# 全部の特徴をまとめて、外れやすさを学ぶ（2年→残り1年）
X=np.concatenate([(F[k][:,None]==np.array(sorted(set(F[k])))[None]).astype(np.float32) for k in F],1); pr=np.zeros(n)
for y in(2024,2025,2026):
    tr=Y!=y; w=np.zeros(X.shape[1]); a=0.; off=np.log(own*.83)
    for _ in range(12):
        mu=np.exp(off+X@w+a); g=X[tr].T@(hit-mu)[tr]-60*w; H=(X[tr]*mu[tr,None]).T@X[tr]+60*np.eye(len(w)); w+=np.linalg.solve(H,g); a+=np.log(hit[tr].sum()/np.exp(off+X@w+a)[tr].sum())
    s=X@w; q=np.quantile(s[Y==y],[1/3,2/3]); pr[Y==y]=np.digitize(s[Y==y],q)
for t,nm in enumerate(('外れやすいと見た3分の1','真ん中','当たりやすいと見た3分の1')): m=pr==t; lo,hi=ci(m); print(nm,int(m.sum()),'R 的中',round(100*hit[m].mean(),2),'見込み比',round(hit[m].sum()/own[m].sum(),2),f'回収{roi(m):.0f}({lo:.0f}〜{hi:.0f})',[round(roi(m&(Y==y))) for y in(2024,2025,2026)])
for k,g in(('逃げる見込み','75%〜'),('天気','屋根あり'),('天気','雨・雪'),('天気','晴・曇')):
    m=F[k]==g; lo,hi=ci(m); print(k,g,int(m.sum()),f'当{hit[m].sum()} 見込み比{hit[m].sum()/own[m].sum():.2f} 回収{roi(m):.0f}({lo:.0f}〜{hi:.0f})',[round(roi(m&(Y==y))) for y in(2024,2025,2026)])
# 中身：逃げる線の読みが合ったとき・違ったとき
P=np.array(list(permutations(range(7),3))); ok=np.array([b['run']==b['j'] for b in B])
for nm,m in(('逃げる線が合った',ok),('違った',~ok)): print(nm,int(m.sum()),f'的中{100*hit[m].mean():.1f}% 回収{roi(m):.0f}%')
I=np.eye(7); ro=lambda b,c:('逃げた線の'+('先頭','番手','3番手以降','単騎')[int(b['ro'][c])]) if b['ln'][c]==b['j'] else ('別の線の先頭','別の線の番手','別の線の3番手以降','単騎')[int(b['ro'][c])]
for pos,nm in((0,'1着'),(1,'2着'),(2,'3着')):
    A,Ex,Mk=collections.Counter(),collections.Counter(),collections.Counter()
    for i in np.flatnonzero(ok):
        b=B[i]; pc=b['Q']@I[P[:,pos]]; A[ro(b,P[b['win'],pos])]+=1
        for c in range(7): Ex[ro(b,c)]+=pc[c]
    N=ok.sum(); print(nm,'逃げが合ったレース（実際 / うちの見込み）',{k:f'{100*A[k]/N:.1f}/{100*Ex[k]/N:.1f}' for k in A})
# 買った目の型ごと：見込みと実際
T=collections.defaultdict(lambda:[0,0,0.,0.,0.])
for b in B:
    iv=1/np.where(b['V']>0,b['V'],1e9); s=iv.sum()
    for k,q,mm in b['t']:
        if len(mm)>1: continue
        r=[('先' if b['ro'][c]==0 else '番' if b['ro'][c]==1 else '三' if b['ro'][c]==2 else '単')+('' if b['ln'][c]==b['j'] else '別') for c in P[k]]; x=T['→'.join(r)]; x[0]+=1; x[1]+=k==b['win']; x[2]+=q; x[3]+=(k==b['win'])*b['V'][k]; x[4]+=iv[k]/s
print('■買った目の型（逃げると見た線の先・番・三、別＝別の線）'); 
for k,x in sorted(T.items(),key=lambda z:-z[1][0])[:22]: print(k,x[0],'点 当',x[1],f'見込み{x[2]:.0f} 比{x[1]/x[2]:.2f} 市場比{x[1]/x[4]:.2f} 回収{100*x[3]/x[0]:.0f}')
