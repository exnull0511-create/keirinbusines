import pickle,numpy as np,collections
from itertools import permutations
S='/tmp/claude-0/s/765423192014/scratchpad/sh/out/'; B=pickle.load(open(S+'miss.pkl','rb')); P=np.array(list(permutations(range(7),3))); rng=np.random.default_rng(0)
R=[]
for i,b in enumerate(B):
    iv=1/np.where(b['V']>0,b['V'],1e9); s=iv.sum(); hd=b['ro']==0; j=b['j']
    for r,(k,q,m) in enumerate(b['t']):
        a=P[k]; own=b['ln'][a]==j; ro=b['ro'][a]; w='先頭' if own[0] and ro[0]==0 else '番手' if own[0] and ro[0]==1 else '三番手' if own[0] and ro[0]==2 else '単騎' if ro[0]==3 else '別先頭' if ro[0]==0 else '別番手以降'
        lead=next((x+1 for x in range(3) if own[x] and ro[x] in(0,3)),0); R.append((int(b['y']),i,k==b['win'],q,b['V'][k],iv[k]/s,w,lead,len(m),1 in m,2 in m,3 in m,int(own.sum()),b['run']==j))
c=list(zip(*R)); y,ri,h,q,V,mk=(np.array(x) for x in c[:6]); w=np.array(c[6]); ld=np.array(c[7]); nm=np.array(c[8]); m1,m2,m3=(np.array(x) for x in c[9:12]); no=np.array(c[12]); ok=np.array(c[13]); pay=h*V; use=nm<2
def show(t,m):
    if m.sum()<200: return
    i,e=np.unique(ri[m],return_inverse=True); bk=np.bincount(e,pay[m]); ct=np.bincount(e); k=rng.integers(0,len(i),(600,len(i))); lo,hi=np.quantile(100*bk[k].sum(1)/ct[k].sum(1),[.025,.975])
    print(f"{t}: {m.sum()}点 当{h[m].sum()} 見込み比{h[m].sum()/q[m].sum():.2f} 市場比{h[m].sum()/mk[m].sum():.2f} 回収{100*pay[m].mean():.0f}({lo:.0f}〜{hi:.0f})",[round(100*pay[m&(y==t)].mean()) for t in(2024,2025,2026)],'見込み比',[round(h[m&(y==t)].sum()/q[m&(y==t)].sum(),2) for t in(2024,2025,2026)])

only=lambda a,b,c:(m1==a)&(m2==b)&(m3==c)
print('■傷が1つだけの目'); show('①先頭が3着だけ',only(1,0,0)); show('②200倍以上だけ',only(0,1,0)); show('③得点0〜3だけ',only(0,0,1))
print('■オッズの帯（傷①③なし）'); [show(f'{a}〜{b}倍',~m1&~m3&(V>=a)&(V<b)) for a,b in((50,70),(70,100),(100,140),(140,200),(200,301))]
print('■オッズの帯（全部）'); [show(f'{a}〜{b}倍',(V>=a)&(V<b)) for a,b in((50,100),(100,200),(200,301))]
d=np.array([b['d'] for b in B]); days=1096
def plan(t,st):
    c=st*1.; n=len(B); ct=np.bincount(ri,c,n); bk=np.bincount(ri,c*pay,n); z=ct>0; o=np.argsort(d[z],kind='stable'); C,K=ct[z][o],bk[z][o]; yy=np.array([int(b['y']) for b in B])[z][o]; k=rng.integers(0,len(C),(1000,len(C))); lo,hi=np.quantile(100*K[k].sum(1)/C[k].sum(1),[.025,.975]); x=np.cumsum(K-C); dd=(np.maximum.accumulate(np.r_[0,x])[1:]-x).max()
    f=lambda h:max(len(s) for s in ''.join('1' if v else '0' for v in h).split('1')); mo=np.array([e[:7] for e in d[z][o]]); mr=[100*K[mo==u].sum()/C[mo==u].sum() for u in sorted(set(mo))]
    print(f"{t}: {len(C)/days:.1f}レース/日 {(c>0).sum()/days:.0f}点/日 {C.sum()*100/days:.0f}円/日 的中{100*(K>0).mean():.1f}%（{len(C)/(K>0).sum():.0f}レースに1回・1日{(K>0).sum()/days:.2f}本） 回収{100*K.sum()/C.sum():.0f}({lo:.0f}〜{hi:.0f})",[round(100*K[yy==u].sum()/C[yy==u].sum()) for u in(2024,2025,2026)],f'へこみ{dd/100:.0f}万円 外れ続き最長{f(K>0)} 100%以上の月{sum(v>=100 for v in mr)}/36 最低の月{min(mr):.0f}')
print('■買い方'); plan('今の出し方 300/200/0',np.choose(np.minimum(nm,2),[3,2,0])); plan('傷なしだけ 300円',3*(nm==0)); plan('200倍以上だけやめる',np.choose(np.minimum(nm,2),[3,2,0])*~m2); plan('全部同じ額',np.full(len(V),2))
