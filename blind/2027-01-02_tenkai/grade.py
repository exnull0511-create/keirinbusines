import sys; S='/tmp/claude-0/s/765423192014/scratchpad/'; sys.path.insert(0,S+'tr')
import json,numpy as np,pickle,itertools,hashlib
sf,pf=sys.argv[1:3]; b=open(S+'tr/pr/'+sf,'rb').read(); print('封の確認',hashlib.sha256(b).hexdigest()==open(S+'tr/pr/'+sf.replace('sealed','seal').replace('.json','.txt')).read()); Z=json.loads(b); o=pickle.load(open(S+'tr/live_RWFN2.pkl','rb')); R={r['id']:r for r in pickle.load(open(S+'jk/r.pkl','rb'))}
L=[];T=dict(me=[0,0,0,0,0],ai=[0,0,0,0,0])
def add(k,v,f,tk,win,PP):
    ix=[PP.index(tuple(map(int,t))) for t in tk]; c=sum(1/v[t] for t in ix); h=win in ix; T[k][0]+=1; T[k][1]+=len(ix); T[k][2]+=h; T[k][3]+=c; T[k][4]+=(f[win]/v[win]) if h else 0; return h,(f[win] if h else 0)
for l in open(S+'tr/pr/'+pf):
    no,ps,jd,tk,y=l.rstrip('\n').split('|'); z=Z[no]; d=o[z['n'],'v3']; a=z['a']; r=R[z['id']]; PP=list(itertools.permutations(range(1,z['n']+1),3)); win=PP.index(tuple(z['win'])); H=sorted([m for m in r['L'] if len(m)>1],key=lambda m:-float(r['lp'].get(m[0],0)))[:4]; run=next((m[0] for m in r['L'] if r['B'] in m),None); P={int(q.split(':')[0]):float(q.split(':')[1]) for q in ps.split()}; e={m[0]:d['pj'][a][j] for j,m in enumerate(H)}; mk={m[0]:d['mj'][a][j] for j,m in enumerate(H)}
    if run in P: L.append([-np.log(max(q.get(run,0),.01)) for q in(P,e,mk)])
    J=d['pj'][a][:,None]*d['Q'][a]; lab=J.argmax(0); ev=d['pm'][a]*d['V'][a]; best=None
    for j in range(len(H)):
        g=[t for t in np.argsort(-ev) if lab[t]==j and 10<=d['V'][a][t]<=300 and ev[t]>=1.05][:5]
        if g and np.mean(ev[g])>=1.1 and d['pj'][a][j]/max(d['mj'][a][j],.02)>=1.2 and (best is None or np.mean(ev[g])>best[0]): best=(np.mean(ev[g]),[''.join(map(str,PP[t])) for t in g])
    h=add('me',d['V'][a],d['F'][a],tk.split(),win,PP) if jd=='買' else None; k=add('ai',d['V'][a],d['F'][a],best[1],win,PP) if best else None
    top=max(P,key=P.get); print(f"#{no} 結果 {'-'.join(map(str,z['win']))} {z['pay']:.0f}倍 逃げ{r['B']}（線{run}） 私の本線{top}{'○' if top==run else '×'} 本人{100*P.get(run,0):.0f}%・物差し{100*e.get(run,0):.0f}・市場{100*mk.get(run,0):.0f}｜私 {jd} {tk} {'的中' if h and h[0] else ''}｜物差し {'買 '+' '.join(best[1]) if best else '見'} {'的中' if k and k[0] else ''}｜{y}")
L=np.array(L); print('逃げる線の外れ具合（小さいほど良い） 私',L[:,0].mean().round(3),'物差し',L[:,1].mean().round(3),'市場',L[:,2].mean().round(3),len(L)); [print(k,'買ったレース',v[0],'点',v[1],'当たり',v[2],'均等回収',round(100*v[4]/max(v[3],1e-9)),'%') for k,v in T.items()]
