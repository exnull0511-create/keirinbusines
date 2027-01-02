"""今日の分の材料：12/31・1/1 の結果を足して、今日の朝の状態を作る"""
import gzip,json,glob,sys,pickle,re,collections
S='/tmp/claude-0/s/765423192014/scratchpad/'; sys.path.insert(0,'/home/user/keirinbusines'); from ai import tenkai_buy as tb
t=gzip.open(S+'sh/live0102.gz','rt').read()
try: d=json.loads(t); rs=d.get('races',d)
except ValueError: rs=[json.loads(l) for l in t.splitlines()]
rs=list(rs.values()) if isinstance(rs,dict) else rs
with gzip.open(S+'sh/d/races/2027/2027-01-02.jsonl.gz','wt') as f:
    for r in rs: r=dict(r); r['line']={'lines':r['lines'],'tactics':r['tactics']}; r['date']='2027-01-02'; r['odds']=None; r['result']=[]; f.write(json.dumps(r,ensure_ascii=False)+'\n')
# r1・g2 用：軽い形（a.pkl と同じ並び）
out=[]
for f in [S+'data/races/2026/2026-12-31.jsonl.gz',S+'sh/d/races/2027/2027-01-01.jsonl.gz',S+'sh/d/races/2027/2027-01-02.jsonl.gz']:
    for l in gzip.open(f,'rt'):
        r=json.loads(l); e=r.get('entries') or []; L=[x for x in (r.get('line') or {}).get('lines') or [] if x]; n=len(e)
        if not 6<=n<=9 or 'ガールズ' in (r.get('race_type') or '') or sorted(c for x in L for c in x)!=list(range(1,n+1)): continue
        res=r.get('result') or []; B=[y['car'] for y in res if 'B' in (y.get('sb') or '')]
        out.append({'d':r['date'],'id':r['race_id'],'n':n,'L':L,'B':B[0] if len(B)==1 else None,'rk':{y['car']:int(y['rank']) for y in res if str(y.get('rank','')).isdigit()},'e':{x['car']:(x['name'],x.get('score'),x.get('S'),x.get('B')) for x in e}})
pickle.dump(out,open(S+'sh/add.pkl','wb')); print(collections.Counter(o['d'] for o in out))
