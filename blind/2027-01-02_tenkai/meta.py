# レースの条件（種別・開始時刻・何日目・グレード・風雨など）をまとめる
import gzip,json,glob,pickle
from multiprocessing import Pool
S='/tmp/claude-0/s/765423192014/scratchpad/'
def f(p):
    o={}
    for l in gzip.open(p,'rt'):
        r=json.loads(l)
        if len(r.get('entries') or [])==7: o[r['race_id']]={k:r.get(k) for k in('venue','race_no','race_type','close_time','grade','day','weather','wind','start_time')}|{'age':[e.get('age') for e in r['entries']],'res':[(y['car'],y.get('rank'),y.get('kimarite') or y.get('move'),y.get('sb')) for y in r.get('result') or []]}
    return o
if __name__=='__main__':
    M={}
    with Pool(2) as q:
        for o in q.imap_unordered(f,glob.glob(S+'data/races/202[456]/*.gz'),8): M.update(o)
    pickle.dump(M,open(S+'sh/out/meta.pkl','wb')); print(len(M)); print(next(iter(M.values())))
