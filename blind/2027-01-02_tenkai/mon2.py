import pickle,json,numpy as np,collections
S='/tmp/claude-0/s/765423192014/scratchpad/sh/out/'; Z=pickle.load(open(S+'mon.pkl','rb')); B=Z['buy']; M=collections.OrderedDict(); rng=np.random.default_rng(0)
al=collections.Counter(d[:7] for v in Z['all'].values() for d in v)
for d,_,c,b,n in sorted(B): M.setdefault(d[:7],[]).append((c,b,n))
out=[]
for m,v in M.items():
    a=np.array(v,float); out.append(dict(m=m,all=al[m],races=len(a),hit=int((a[:,1]>0).sum()),hr=round(100*(a[:,1]>0).mean(),2),roi=round(100*a[:,1].sum()/a[:,0].sum(),1),spend=int(a[:,0].sum()*1),back=round(a[:,1].sum())))
    print(out[-1])
Y={}
for y in('2024','2025','2026',''):
    a=np.array([(c,b) for d,_,c,b,_ in B if d.startswith(y)],float); Y[y or 'all']=dict(races=len(a),hit=int((a[:,1]>0).sum()),hr=round(100*(a[:,1]>0).mean(),2),roi=round(100*a[:,1].sum()/a[:,0].sum(),1))
r=np.array([o['roi'] for o in out]); print(Y,'100%以上の月',(r>=100).sum(),'最大',r.max(),'最小',r.min(),'中央',np.median(r))
# ずっと回収101%のまま偶然だけで月がどれくらいぶれるか（レースをかき混ぜて同じ数の月に分ける）
a=np.array([(c,b) for *_,c,b,_ in B],float); sz=[o['races'] for o in out]; s=[]
for _ in range(300):
    p=rng.permutation(len(a)); k=np.split(a[p],np.cumsum(sz)[:-1]); s.append([100*q[:,1].sum()/q[:,0].sum() for q in k])
s=np.array(s); print('偶然だけの月のぶれ 95%',np.quantile(s,[.025,.975]).round(),'100以上の月数',(s>=100).sum(1).mean().round(1),'標準偏差 実際',r.std().round(1),'偶然',s.std(1).mean().round(1))
json.dump({'m':out,'y':Y},open(S+'mon.json','w'))
