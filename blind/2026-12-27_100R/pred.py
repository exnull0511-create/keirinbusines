"""使い方: python3 pred.py < 予想（1行: 番号|買/見|買い目|読み）。合成を確かめて pred.jsonl に追記（書いた番号は直せない）"""
import json,sys,itertools,datetime
C=json.load(open('cards.json'));O=json.load(open('odds100.json'));P=[''.join(map(str,c)) for c in itertools.permutations(range(1,8),3)]
try: done={json.loads(l)['no'] for l in open('pred.jsonl')}
except FileNotFoundError: done=set()
out=open('pred.jsonl','a')
for l in sys.stdin:
    l=l.strip()
    if not l: continue
    no,jd,tk,yomi=l.split('|',3); no=int(no); i=C[no-1][0]; v=dict(zip(P,O[i]['v'])); T=[]
    for g in tk.split():
        for c in itertools.product(*[('1234567' if x=='全' else x) for x in g.split('-')]):
            if len(set(c))==3 and ''.join(c) not in T: T.append(''.join(c))
    big=[t for t in T if v[t]>300]; T=[t for t in T if v[t]<=300]; g=1/sum(1/v[t] for t in T); q=sum(1/v[t] for t in T)/sum(1/x for x in v.values())
    msg=f"{no} {jd} {len(T)}点 合成{g:.2f} 見込{q:.1%}"+(f" 300倍超を除く{big}" if big else '')
    if no in done: print(msg,'※済なので無視'); continue
    if g<5: print(msg,'★5倍未満・未保存'); continue
    out.write(json.dumps({'no':no,'race_id':i,'race':O[i]['t'],'judge':jd,'tickets':T,'gosei':round(g,2),'p':round(q,4),'yomi':yomi,'at':datetime.datetime.now(datetime.timezone.utc).isoformat()[:19]},ensure_ascii=False)+'\n'); print(msg)
