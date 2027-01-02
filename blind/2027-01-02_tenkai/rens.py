"""練習帳のデータを作る：3年分の展開予想（学んでいない年で採点したもの）の買い目と結果を、月ごとの JSON にする。python3 rens.py <races の親> <保存先>"""
import gzip,json,glob,pickle,sys,collections
from itertools import permutations
from multiprocessing import Pool
import numpy as np
S='/tmp/claude-0/s/765423192014/scratchpad/sh/out/'; P=list(permutations(range(1,8),3)); P0=np.array(P)-1
def f(p):
    o={}
    for l in gzip.open(p,'rt'):
        r=json.loads(l)
        if len(r.get('entries') or [])==7: o[r['race_id']]=(r['slug'],r['venue'],r['race_no'],(r.get('race_type') or '').strip(),[x for x in r['line']['lines'] if x] if (r.get('line') or {}).get('lines') else [],[[str(q['combo']).replace('=','-'),q['payout']/100] for q in r.get('refund') or [] if q.get('bet')=='3連単' and q.get('payout')],[y['car'] for y in r.get('result') or [] if 'B' in (y.get('sb') or '')])
    return o
if __name__=='__main__':
    M={}
    with Pool(3) as q:
        for o in q.imap_unordered(f,glob.glob(sys.argv[1]+'/races/202[456]/*.gz'),8): M.update(o)
    out=collections.defaultdict(list); spend=back=hit=run=0
    for b in pickle.load(open(S+'miss.pkl','rb')):
        t=[["-".join(map(str,P[k])),round(float(b['V'][k]),1),{0:300,1:200}.get(len(m),0)] for k,_,m in b['t']]; t=[x for x in t if x[2] and x[1]<200]
        if not t: continue
        s,v,no,ty,L,pay,B=M[b['id']]; c=[int(x)+1 for x in np.flatnonzero(b['ln']==b['j'])]; ln=next((x for x in L if sorted(x)==c),c); w=np.bincount(P0[:,0],b['Q'],7); o=np.argsort(-w)[:2]
        assert pay and len(B)==1,(b['id'],pay,B)
        out[b['d'][:7]].append(dict(i=b['id'],d=b['d'],s=s,v=v,n=no,y=ty,L=L,l=ln,p=round(b['p'],3),m=round(b['m'],3),w=[[int(x)+1,round(float(w[x]),2)] for x in o],t=t,r=pay,b=B[0]))
        pp=dict(map(tuple,pay)); g=sum(x[2]*pp.get(x[0],0) for x in t); spend+=sum(x[2] for x in t); back+=g; hit+=g>0; run+=B[0] in ln
    idx=[]
    for m,v in sorted(out.items()):
        v.sort(key=lambda x:(x['d'],x['i'])); open(f'{sys.argv[2]}/{m}.json','w').write(json.dumps(v,ensure_ascii=False,separators=(',',':'))); idx.append([m,len(v)])
    n=sum(x[1] for x in idx); json.dump(dict(months=idx,races=n,hit=hit,roi=round(100*back/spend,1),run=round(run/n,3)),open(f'{sys.argv[2]}/index.json','w')); print(n,'レース 当たり',hit,'回収',100*back/spend,'読み',run/n)
