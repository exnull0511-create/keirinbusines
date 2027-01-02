"""単騎ごとの記録（7車・ガールズ除く）：戦法の印、コメント、短評、決まり手、B、地区。→ tk/raw.pkl"""
import gzip,json,glob,pickle,sys
from multiprocessing import Pool
def f(p):
    o=[]
    for l in gzip.open(p,'rt'):
        r=json.loads(l); E=r.get('entries') or []; L=(r.get('line') or {}).get('lines') or []
        if not 6<=len(E)<=9 or 'ガールズ' in (r.get('race_type') or '') or not L: continue
        R={x['car']:x for x in r.get('result') or []}; T=r['line'].get('tactics') or {}
        o.append((r['race_id'],r['date'],len(E),[x for x in L if x],{e['car']:(e['name'],e.get('pref'),e.get('style'),e.get('score'),e.get('S') or 0,e.get('B') or 0,e.get('nige') or 0,e.get('makuri') or 0,e.get('sashi') or 0,e.get('mark_cnt') or 0,e.get('class'),(e.get('comment') or '')+' '+str(e.get('comment_extra') or ''),T.get(str(e['car'])),e.get('age')) for e in E},
            {c:(x.get('rank'),x.get('kimarite') or '',x.get('sb') or '',x.get('reason') or '',x.get('last_lap')) for c,x in R.items()},r.get('race_type')))
    return sorted(o)
if __name__=='__main__':
    with Pool(2) as q: A=q.map(f,sorted(glob.glob(sys.argv[1]+'/races/202[3456]/*.gz')),chunksize=8)
    pickle.dump([x for a in A for x in a],open('tk/raw.pkl','wb'),protocol=4); print(sum(map(len,A)))
