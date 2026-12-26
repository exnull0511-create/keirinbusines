import json,random,itertools,collections
R=sorted((json.loads(l) for l in open('pred.jsonl')),key=lambda r:r['no']);S=json.load(open('sealed.json'));O=json.load(open('odds100.json'))
P=[''.join(map(str,c)) for c in itertools.permutations(range(1,8),3)]
for r in R:
    s=S[r['race_id']]; v=dict(zip(P,O[r['race_id']]['v'])); q={k:1/x for k,x in v.items()}; z=sum(q.values()); r['v']=v; r['q']={k:x/z for k,x in q.items()}
    r['res']=[(str(x['combo']).replace('-',''),x['payout'],x.get('pop')) for x in s['ref']]
    r['ret']=sum(p for c,p,_ in r['res'] if c in r['tickets']); r['cost']=100*len(r['tickets']); r['hit']=r['ret']>0
    r['ar']=sum(x for k,x in r['q'].items() if v[k]>=100); r['gr']=1+sum(r['ar']>e for e in (.261,.302,.338,.381))
print('結果なし',[r['no'] for r in R if not r['res']],'複数払戻',[r['no'] for r in R if len(r['res'])>1])
def bs(X,f,n=20000):
    random.seed(1);a=sorted(f(random.choices(X,k=len(X))) for _ in range(n));return a[int(n*.025)],a[int(n*.975)]
roi=lambda X:sum(r['ret'] for r in X)/sum(r['cost'] for r in X)
even=lambda X:sum((1000*r['ret']/100/r['v'][r['res'][0][0]]*r['gosei']) if r['hit'] else 0 for r in X)/(1000*len(X))
def show(n,X):
    if not X:return
    e=sum(r['p'] for r in X);k=sum(r['hit'] for r in X);lo,hi=bs(X,roi)
    sd=sum(r['p']*(1-r['p']) for r in X)**.5
    print(f"{n:10} {len(X):3}R {sum(len(r['tickets']) for r in X)}点 的中{k} 見込{e:.1f}±{sd:.1f} 比{k/e:.2f} 投資{sum(r['cost'] for r in X)} 払戻{sum(r['ret'] for r in X)} 回収{roi(X):.0%} (95%幅 {lo:.0%}〜{hi:.0%}) 最大除く{(sum(r['ret'] for r in X)-max(r['ret'] for r in X))/sum(r['cost'] for r in X):.0%} 均等払戻{even(X):.0%}")
show('全部',R);show('買う',[r for r in R if r['judge']=='買']);show('見送り',[r for r in R if r['judge']=='見'])
for g in range(1,6): show(f'荒れ{g}',[r for r in R if r['gr']==g])
show('買×荒4,5',[r for r in R if r['judge']=='買' and r['gr']>=4])
print('\n当たり');[print(r['no'],r['race'],r['judge'],r['res'][0],'荒',r['gr'],len(r['tickets']),'点',r['yomi']) for r in R if r['hit']]
n=e=0;e2=n2=n3=0
for r in R:
    if not r['res']: continue
    c=r['res'][0][0];hd={t[0] for t in r['tickets']};e+=sum(x for k,x in r['q'].items() if k[0] in hd);n+=c[0] in hd
    h2={t[:2] for t in r['tickets']};e2+=sum(x for k,x in r['q'].items() if k[:2] in h2);n2+=c[:2] in h2;n3+=c[:2] in h2 and c not in r['tickets']
print(f'\n頭が合った {n} 見込{e:.1f} / 1-2着の並びが合った {n2} 見込{e2:.1f} / うち3着だけ外した {n3}')
fav=[(max(r['q'],key=r['q'].get),r) for r in R]; print('1番人気の3連単を100円ずつ 的中',sum(c==r['res'][0][0] for c,r in fav if r['res']),'回収',sum(r['res'][0][1] for c,r in fav if r['res'] and c==r['res'][0][0])/100/len(R))
print('100倍以上の決着',sum(r['res'][0][1]>=10000 for r in R if r['res']),'見込',round(sum(r['ar'] for r in R),1))
bal=0;low=0;pk=0;run=0;mx=0
for r in R:
    bal+=r['ret']-r['cost'];pk=max(pk,bal);low=max(low,pk-bal);run=0 if r['hit'] else run+1;mx=max(mx,run)
print('最長の連敗',mx,'一番へこんだ幅',low)
json.dump([{k:r[k] for k in('no','race_id','race','judge','tickets','gosei','p','yomi','at','res','ret','cost','gr')} for r in R],open('graded.json','w'),ensure_ascii=False)
