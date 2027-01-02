"""作戦の検証用：男子6〜9車・並びがそろったレースを軽い形にして保存"""
import json,gzip,glob,os,pickle,re,itertools,unicodedata
import numpy as np
from multiprocessing import Pool
S='/tmp/claude-0/s/765423192014/scratchpad/'
P={n:np.array(list(itertools.permutations(range(n),3))) for n in range(5,10)}
def K(rule):
    """必ず上がれる着（1着〜K着）と、抽選つきの着。規則が無ければ None"""
    if not rule: return None
    s=unicodedata.normalize('NFKC',rule); a=s.split('、')[0].split('は')[0]; m=re.match(r'1着(?:~|〜|-)(\d)着',a)
    return (int(m.group(1)) if m else 1 if re.match(r'1着',a) else None, '名' in a, s)
def day(f):
    o=[]
    for l in gzip.open(f,'rt'):
        r=json.loads(l); n=len(r.get('entries') or []); t=(r.get('odds') or {}).get('3連単'); rt=r.get('race_type') or ''
        if not 6<=n<=9 or 'ガールズ' in rt or not t or t.get('n')!=n: continue
        L=[x for x in (r.get('line') or {}).get('lines') or [] if x]
        if sorted(c for x in L for c in x)!=list(range(1,n+1)) or len(L)<2: continue
        res=r.get('result') or []; B=[y['car'] for y in res if 'B' in (y.get('sb') or '')]; Sc=[y['car'] for y in res if 'S' in (y.get('sb') or '')]
        rk={y['car']:int(y['rank']) for y in res if str(y.get('rank','')).isdigit()}
        if sorted(rk.values())[:3]!=[1,2,3]: continue
        v=np.array([x or 0 for x in t['v']],float); q=np.where(v>0,1/np.where(v>0,v,1),0); q/=q.sum(); p=P[n]
        w1=np.bincount(p[:,0],q,n); w2=np.bincount(p[:,1],q,n); w3=np.bincount(p[:,2],q,n); pr=np.zeros((n,n)); np.add.at(pr,(p[:,0],p[:,1]),q)
        E={e['car']:e for e in r['entries']}; tac={int(a):b for a,b in ((r['line'].get('tactics') or {}).items())}
        o.append(dict(d=r['date'],id=r['race_id'],ve=r['venue'],rt=rt,cl='S' if 'S級' in rt or (E[1].get('class')or'').startswith('S') else 'C' if 'チャレンジ' in rt else 'A',K=K(r.get('advance_rule')),n=n,L=L,tac=tac,B=B[0] if len(B)==1 else None,S=Sc[0] if len(Sc)==1 else None,
          rk=rk,kim={y['car']:y.get('kimarite') for y in res[:3]},w1=w1,w2=w2,w3=w3,pr=pr.astype('f4'),v=v.astype('f4'),e={c:tuple(e.get(k) for k in('name','score','S','B','nige','makuri','sashi','mark_cnt','age','pref','class')) for c,e in E.items()}))
    return o
if __name__=='__main__':
    F=sorted(glob.glob(S+'data/races/*/*.jsonl.gz'))
    with Pool(4) as p: A=p.map(day,F,chunksize=8)
    A=sorted((r for a in A for r in a),key=lambda r:(r['d'],r['id'])); pickle.dump(A,open(S+'sk/a.pkl','wb'),-1)
    import collections; print(len(F),len(A),A[0]['d'],A[-1]['d'],collections.Counter(r['cl'] for r in A)); print(collections.Counter((r['K'] or (None,0))[:2] for r in A).most_common(14))
