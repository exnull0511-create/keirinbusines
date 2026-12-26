"""盲検100R の材料作り。結果は sealed.json に分けて入れ、画面には出さない。材料はその日より前の記録だけ。"""
import gzip,json,glob,random,collections,itertools,sys,re
sys.path.insert(0,'/home/user/keirinbusines'); import ai.power as W
S='/tmp/claude-0/s/752932941778/scratchpad/'; B=S+'bt/'
sb=json.load(open(S+'live26.json')); seenR={e['name'] for r in sb['races'] if (r['venue'],r['race_no']) in [('取手',6),('取手',7),('取手',8),('取手',10),('取手',12)]+[('平塚',i) for i in range(8,13)] for e in r['entries']}
bets=set("4820261201030008 8620261203010003 4820261201030012 8620261203020001 8620261203020008 8620261203020009 8620261203020012 2620261204010012 8620261203030004 5520261205010008 8620261203030008 8620261203030010 8620261203030011 5520261205010012 2620261204020008 5520261205020006 2620261204030005 2620261204030006 2620261204030012 5520261205030006 5520261205030010 2420261208010007 2420261208010012 8120261207020008 8120261207020011 2420261208020006 8120261207030010 8520261210030011 8520261210040001 8520261210040011 5320261213010006 5320261213010012 6220261212030006 6220261212030008 6220261212030009 6220261212030010 5320261213030009 2820261218030009".split())
days=[f'2026-11-{d}' for d in range(24,31)]+[f'2026-12-{d:02d}' for d in range(1,23)]
L={}
for d in days:
    T=json.load(gzip.open(f'{B}live/{d}.json.gz','rt'))
    for r in T['races']:
        if r['race_type'].startswith('S') and r['n']==7 and len(r['entries'])==7 and '締切' in str(r.get('odds_src')) and r['race_id'] not in bets and not ({e['name'] for e in r['entries']}&seenR) and r.get('lines') and len(r['odds'])==210 and sum(o is None for o in r['odds'])<=20: r['odds']=[o if o else 99999.0 for o in r['odds']]; r['date']=d; L[r['race_id']]=r
ids=sorted(L); print('対象',len(ids)); random.seed(20261227); pick=sorted(random.sample(ids,100),key=lambda i:(L[i]['date'],L[i]['close_time'])); 
NG,AG,RUN,PAIR=({},{},collections.defaultdict(list),collections.defaultdict(list)); byd=collections.defaultdict(list)
for i in pick: byd[L[i]['date']].append(i)
vid=collections.defaultdict(list); sealed={}; cards=[]; ORD={i:k for k,i in enumerate(pick)}
VD=collections.defaultdict(dict)
for f in sorted(glob.glob(B+'video_karte/*.gz')):
    for l in gzip.open(f,'rt'):
        x=json.loads(l)
        if x.get('result') and x['result'].get('riders'): VD[x['date']][x['race_id']]=x['result']
EV=collections.defaultdict(list)
for l in open(B+'neba/events.jsonl'):
    x=json.loads(l)
    for e in x.get('events') or []:
        if e.get('actual') and e.get('name'): EV[e['name']].append((x['date'],e['kind'],e.get('outcome')))
files=[f for f in sorted(glob.glob(S+'data/races/202[456]/*.gz'))+sorted(glob.glob(B+'races/2026/*.gz'))]
seen=set(); fs=[]
for f in sorted(files,key=lambda f:(f[-19:-9],'/bt/' not in f)):
    d=f[-19:-9]
    if d not in seen: seen.add(d); fs.append((d,f))
sh=lambda t:{'先行':'先','カマシ':'カ','捲り':'捲','巻き返し':'巻','番手捲り':'番捲','マーク':'マ','追込':'追','切り替え':'切','仕掛けず':'無'}.get(t,t)
for d,f in fs:
    if d>days[-1]: break
    if d in byd:
        A=json.load(open(f'{B}assist/{d}.json'))
        for i in byd[d]:
            r=L[i]; a=(A.get('races') or {}).get(i) or {}; PW=(A.get('power') or {}).get(i) or {}
            P=list(itertools.permutations(range(1,8),3)); q=[1/o for o in r['odds']]; s=sum(q); q=[x/s for x in q]
            w=collections.Counter();t=collections.Counter();h=collections.Counter()
            for c,x in zip(P,q):
                w[c[0]]+=x;h[c[:2]]+=x
                for y in c:t[y]+=x
            ar=sum(x for x,o in zip(q,r['odds']) if o>=100); gr=1+sum(ar>e for e in (.261,.302,.338,.381)); nm={e['car']:e['name'] for e in r['entries']}
            o=[f"#{ORD[i]+1} {d[5:]} {r['venue']}{r['race_no']}R {r['race_type']} {r.get('odds_src')} 並び "+'/'.join(''.join(map(str,l)) for l in r['lines'])+f" 荒れ{ar:.2f}(5段階の{gr})"]
            o.append('主導権 '+' '.join(f"{x['car']}:{x['p']:.0%}" for x in (a.get('shudo') or {}).get('lines',[]))+' 連係 '+' '.join(f"{l[k]}{l[k+1]}:{len(z)}回12着{sum(z)}" for l in r['lines'] for k in range(len(l)-1) for z in [PAIR[(nm[l[k]],nm[l[k+1]])]] if z))
            role={c:(j,len(l)) for l in r['lines'] for j,c in enumerate(l)}
            for e in sorted(r['entries'],key=lambda e:e['car']):
                c=e['car'];n=e['name'];p=PW.get(str(c)) or {}; j,k=role.get(c,(0,1)); u=[f"{c}{n} {e['score']}{e['style']} S{e['S']}B{e['B']}逃{e['nige']}捲{e['makuri']}「{(e.get('comment') or '')[:14]}」 1着{w[c]:.0%} 3内{t[c]:.0%}"]
                if p: u.append(f"戦力{p.get('p3',0):.0%}"+(f" 勝切{p['kc']:+.1f}" if isinstance(p.get('kc'),(int,float)) else '')+(' '+'・'.join(map(str,p['ev'])) if p.get('ev') else ''))
                if j==0:
                    x=W.nige_view(NG.get(n))
                    if x: u.append(f"逃時{x['b'][1]}/{x['b'][0]}(見{x['b'][2]:.0f})直5:{x['b5'][1]}(見{x['b5'][2]:.1f}){ {1:'良',-1:'弱'}.get(x['rm'],'')} 他{x['o'][1]}/{x['o'][0]}(見{x['o'][2]:.0f})")
                elif k>1:
                    x=W.agari_view(AG.get(n),'番手' if j==1 else '3番手')
                    if x: u.append(f"上り{x['v']:+.2f}{ {1:'速',-1:'遅'}.get(x['m'],'')}")
                u.append('近 '+' '.join((f"伏" if rid in ORD else f"{rk}{z}") for rid,rk,z in RUN[n][-6:]))
                V=vid[n][-10:]
                if V:
                    tc=collections.Counter(sh(x['tactic']) for _,x in V if x.get('tactic')); fo=collections.Counter({'しっかり付いた':'付','少し離れた':'離','千切れた':'切'}.get(x['follow'],'') for _,x in V if x.get('follow'))
                    u.append('作戦'+''.join(f'{a_}{b_}' for a_,b_ in tc.most_common(4))+(' 追走'+''.join(f'{a_}{b_}' for a_,b_ in fo.items() if a_) if fo and j else ''))
                    if j==0:
                        z=[x for rid,x in V if rid not in ORD]
                        if z: u.append('映像:'+re.sub(r'[\d:：.．]+秒?(付近|過ぎ|あたり)?(の|から|で)?','',(z[-1].get('evidence') or ''))[:46])
                ev=[x for x in EV[n] if x[0]<d]
                if ev and (j==0): u.append('飛%d/%d 内%d'%(sum(x[1]=='飛びつき' and x[2]=='取り切った' for x in ev),sum(x[1]=='飛びつき' for x in ev),sum(x[1]!='飛びつき' for x in ev)))
                o.append('|'.join(u))
            o.append('2車 '+' '.join(f"{x[0]}{x[1]}:{y:.0%}" for x,y in h.most_common(9)))
            o.append('目 '+' '.join(f"{''.join(map(str,c))}:{v:.0f}" if v>=20 else f"{''.join(map(str,c))}:{v:.1f}" for v,c in sorted(zip(r['odds'],P))[:46]))
            cards.append((i,'\n'.join(o)))
    for l in gzip.open(f,'rt',encoding='utf-8'):
        r=json.loads(l); rid=r['race_id']
        if rid in ORD: sealed[rid]={'top':[(y.get('rank'),y['car'],y.get('sb')) for y in r.get('result') or []],'ref':[x for x in r.get('refund') or [] if x['bet']=='3連単']}
        if 'ガールズ' in (r.get('race_type') or '') or not r.get('result'): continue
        W.nige_add(NG,r); W.agari_add(AG,r)
        nm={e['car']:e['name'] for e in r['entries']}; rk={y['car']:str(y.get('rank')) for y in r['result']}
        for y in r['result']:
            if y['car'] in nm: RUN[nm[y['car']]].append((rid,str(y.get('rank')),('B' if 'B' in str(y.get('sb')) else '')+str(y.get('kimarite') or '')))
        for l_ in (r.get('line') or {}).get('lines') or []:
            for k in range(len(l_)-1):
                if l_[k] in nm and l_[k+1] in nm: PAIR[(nm[l_[k]],nm[l_[k+1]])].append({rk.get(l_[k]),rk.get(l_[k+1])}=={'1','2'})
        v=VD.get(d,{}).get(rid)
        if v and [str(c) for c in (v.get('top3') or [])]==[str(c) for c,x in sorted(((c,x) for c,x in rk.items() if x in('1','2','3')),key=lambda z:z[1])]:
            for x in v['riders']:
                if x.get('car') in nm: vid[nm[x['car']]].append((rid,x))
json.dump(cards,open(B+'cards.json','w'),ensure_ascii=False); json.dump(sealed,open(B+'sealed.json','w'),ensure_ascii=False)
json.dump({i:{'v':L[i]['odds'],'t':f"{L[i]['date']} {L[i]['venue']}{L[i]['race_no']}R"} for i in pick},open(B+'odds100.json','w'),ensure_ascii=False)
print(len(cards),'封をした結果',len(sealed),'文字数平均',sum(len(c) for _,c in cards)/len(cards),collections.Counter(L[i]['date'] for i in pick).most_common(4))
