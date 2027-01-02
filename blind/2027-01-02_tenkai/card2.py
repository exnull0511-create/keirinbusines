"""練習用のカードを作る。結果は画面に出さず sealed.json に封をする"""
import sys; S='/tmp/claude-0/s/765423192014/scratchpad/'; sys.path.insert(0,S+'tr')
import numpy as np,pickle,json,gzip,glob,hashlib,collections,itertools
import re
R2=S+'tr2/'; o={(n,'v3'):pickle.load(open(R2+f'tr/live{n}.pkl','rb'))['v3'] for n in(7,9)}; seen=set(); shown='\n'.join(json.load(open(S+'tr/pr/cards.json'))); R={r['id']:r for r in pickle.load(open(S+'jk/r.pkl','rb'))}; old={c[0] for c in json.load(open(S+'tr/cards_old.json'))}
FL=collections.defaultdict(list)
for f in sorted(glob.glob(S+'tr/flow/*.json')):
    x=json.load(open(f))
    for i,r in x['races'].items():
        for m in r['memo']: FL[m['name'].replace(' ','').replace('\u3000','')].append((x['date'],r['venue'],r['race_type'],m['rank'],m['t'],i)); seen|={i} if m['t'][:30] in shown else set()
C=[]
for n in(7,9):
    d=o[n,'v3']
    for a,(dt,cl,ve,rt,i,_) in enumerate(d['meta']):
        if cl=='S' and '2026-11-25'<=dt<='2026-12-22' and i not in old and i not in seen and i not in {v['id'] for v in json.load(open(S+'tr/pr/sealed.json')).values()}: C.append((n,a,i))
rng=np.random.default_rng(777); rng.shuffle(C); raw={}
def comm(r):
    f=S+f"data/races/{r['d'][:4]}/{r['d']}.jsonl.gz"
    if f not in raw: raw[f]={x['race_id']:x for x in map(json.loads,gzip.open(f,'rt'))}
    return raw[f][r['id']]
out=[];seal={};mine=set()
for n,a,i in C:
    n,a=int(n),int(a); d=o[n,'v3']; r=R[i]; pj,Q,pm,V,mj=(d[k][a] for k in('pj','Q','pm','V','mj')); PP=list(itertools.permutations(range(1,n+1),3)); J=pj[:,None]*Q; lab=J.argmax(0); ev=pm*V; L=sorted([l for l in r['L'] if len(l)>1],key=lambda l:-float(r['lp'].get(l[0],0)))[:4]; sc=[]
    for j,l in enumerate(L):
        g=[t for t in np.argsort(-ev) if lab[t]==j and 10<=V[t]<=300 and ev[t]>=1.0][:6]; sc.append((l,pj[j],mj[j],g))
    if i in mine or not any(len(x[3]) and max(ev[t] for t in x[3])>=1.05 for x in sc): continue
    x=comm(r); E={e['car']:e for e in x['entries']}; no=len(out)+1
    s=f"#{no} {r['d'][5:]} {r['ve']}{int(i[-2:])}R {r['rt']} 並び {'/'.join(''.join(map(str,l)) for l in r['L'])}"
    for j,(l,p,m,g) in enumerate(sc): s+=f"\n 展開{'ABCD'[j]} {''.join(map(str,l))}が逃げる うち{100*p:.0f}%・市場{100*m:.0f}%："+(' '.join(f"{''.join(map(str,PP[t]))}({V[t]:.0f}倍/{ev[t]:.2f})" for t in g) or '割安な目なし')
    w1=np.array([sum((1/V[t] if V[t]>0 else 0) for t in range(len(PP)) if PP[t][0]==c) for c in range(1,n+1)]); w1/=w1.sum(); s+="\n 1着の売れ方 "+' '.join(f"{c}:{100*w1[c-1]:.0f}" for c in np.argsort(-w1)+1)
    for l in r['L']:
        for k,c in enumerate(l[:2]):
            e=r['e'][c]; nm=e[0].replace(' ','').replace('\u3000',''); z=[q for q in FL.get(nm,[]) if q[0]<r['d'] and q[5] not in {v['id'] for v in seal.values()}][-(2 if k==0 else 1):]; mine|={q[5] for q in z}; s+=f"\n  {c}{e[0].split()[0]} {e[1]} {r['tac'].get(c)} B{e[3]}"+(f"「{(E[c].get('comment') or '')[:16]}」")+''.join(f"｜{q[0][5:]} {q[3]}着:{q[4][:64]}" for q in z)
    if sum(1 for _ in out)>=15: break
    out.append(s); rk={v:c for c,v in r['rk'].items() if v in(1,2,3)}; seal[no]=dict(id=i,n=n,a=a,win=[rk[1],rk[2],rk[3]],B=r['B'],pay=float(d['F'][a][PP.index((rk[1],rk[2],rk[3]))]),kim=r['kim'])
    if len(out)==24: break
json.dump(seal,open(S+'tr/pr/sealed2.json','w')); open(S+'tr/pr/seal2.txt','w').write(hashlib.sha256(open(S+'tr/pr/sealed2.json','rb').read()).hexdigest()); json.dump(out,open(S+'tr/pr/cards2.json','w'),ensure_ascii=False); print('候補',len(C),'作った',len(out),sum(map(len,out)),'文字'); print('\n'.join(out))
