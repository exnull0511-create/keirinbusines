import sys,json,gzip,time,re,subprocess,urllib.request,urllib.parse,pickle,collections,numpy as np
S='/tmp/claude-0/s/765423192014/scratchpad/'; sys.path[:0]=['/home/user/keirinbusines',S+'sh']
from ai import tenkai_buy as tb
import e4,g1
rt=np.load(S+'sh/rate_now.npz'); RI={i:k for k,i in enumerate(rt['ids'])}; RF=rt['F']; ex=np.load(S+'sh/extra_now.npz'); XI={i:k for k,i in enumerate(ex['ids'])}; g1.ER,g1.EC=ex['R'],ex['C']
import g3
W=np.load(S+'sh/w_all_2024.npy'); e4.NF=W.shape[1]; RW=pickle.load(open(S+'sh/runw.pkl','rb'))[0][2024]
def elo():
    O=pickle.load(open(S+'tr2/sk/a.pkl','rb')); h={o['id'] for o in O}; O+=[o for o in pickle.load(open(S+'sh/add.pkl','rb')) if o['id'] not in h]; O.sort(key=lambda o:(o['d'],o['id'])); L=collections.defaultdict(float); C=collections.Counter(); cur=None; buf=[]
    for o in O:
        if o['d']!=cur:
            for x,e in buf: L[x]+=(.5/(1+C[x]/10)+.06)*e; C[x]+=1
            buf=[]; cur=o['d']
        H=[l for l in o['L'] if len(l)>1]
        if o['B'] and len(H)>1 and any(o['B'] in l for l in H): v=np.array([L[o['e'][l[0]][0]] for l in H]); p=np.exp(v-v.max()); p/=p.sum(); buf+=[(o['e'][l[0]][0],(o['B'] in l)-q) for l,q in zip(H,p)]
    return L
L0=elo(); Q=[json.loads(l) for l in gzip.open(S+'sh/d/races/2027/2027-01-02.jsonl.gz','rt')]; R=tb.load(S+'sh/d'); R.day('2027-01-02'); h=open('/home/user/keirinbusines/docs/assist.html').read(); KEY=re.search(r'SBKEY *= *"([^"]+)"',h)[1]; SB=re.search(r'SB *= *"(https[^"]+)"',h)[1]
def odds(u):
    q=urllib.request.Request(f"{SB}/functions/v1/odds?url={urllib.parse.quote(u,safe='')}",headers={'apikey':KEY,'User-Agent':'curl/8'}); return json.load(urllib.request.urlopen(q,timeout=25))
def predict(r,v):
    o=tb.light(r,v,past=False); D=tb.table([o],[tb.lead(o,R.w)],[R.hab.feat(o)]); pj,Q1,pm,mj,C=tb.judge(D,R.run,R.th); i=r['race_id']; rows=np.array([XI[i]]); rr=RF[[RI[i]]]; sc=np.array([[o['e'][c]['score'] for c in range(1,8)]],np.float32)
    z=dict(pj=pj,ln=D['ln'],ro=D['ro'],H=D['H'],X=D['X'],sz=D['sz'],meta=np.array([['','','','',i,'']])); e4.score_of=lambda ids:sc; F=g3.block(z,rr,rows,True)
    Q2=np.stack([e4.probs(np.log(np.maximum(Q1[:,j],1e-9)),F[:,j],W) for j in range(4)],1); ln,ro=D['ln'].astype(int),D['ro'].astype(int); ok=D['sz'][:,:4]>0; hd=np.stack([((ln==j)&(ro==0)).argmax(1) for j in range(4)],1); a=np.zeros((1,1),int); E=g1.ER[rows]; B=g1.EC[rows]; el=np.array([[L0[o['e'][c+1]['name']] for c in hd[0]]]); el=el-(el*ok).sum()/ok.sum(); lp=np.log(np.maximum(pj,1e-3)); sen=D['X'][:,:4,0]
    G=np.stack([lp,el,E[a,hd,3],E[a,hd,4],E[a,hd,5],E[a,hd,10],E[a,hd,1],sen*B[:,:1],(D['sz'][:,:4]>=3)*B[:,:1],sen*B[:,4:5],rr[a,hd,0],rr[a,hd,1]],-1); u=np.where(ok,lp+G@RW,-1e9); p2=np.exp(u-u.max()); p2/=p2.sum(); pm2=(p2[...,None]*Q2).sum(1); mk=tb.market(D); x=ok/ok.sum()
    for _ in range(40): x=x*np.einsum('ijk,ik->ij',Q2,mk/np.maximum(np.einsum('ij,ijk->ik',x,Q2),1e-12)); x/=x.sum()
    J=(p2,Q2,pm2,x,C); return o,D,J,tb.choose(D,J,0),(pj,pm),mk,rr[0]
if __name__=='__main__':
    want=[(a.split(':')[0],int(a.split(':')[1])) for a in sys.argv[1:]]; P=tb.P; out={}
    for r in Q:
        if (r['venue'],r['race_no']) not in want: continue
        try: f=odds(r['url']); v=[x or 0 for x in f['v']]; assert len(v)==210
        except Exception as e: print('!',r['venue'],r['race_no'],e); continue
        time.sleep(2); o,D,J,c,(pj0,pm0),mk,rr=predict(r,v); p2,Q2,pm2,mj,C=(x[0] for x in J); L=D['lines'][0]; V=D['V'][0]; nm={c:o['e'][c]['name'].split()[0] for c in o['e']}
        print(f"=== {r['venue']}{r['race_no']}R {r['race_type']} 締切{r['close_time']} オッズ{f.get('at')} 票{f.get('votes')} 並び{o['L']}"); w1=lambda q,c:100*q[P[:,0]==c-1].sum()
        for j,l in enumerate(L[:4]): print(f"  線{l} {'・'.join(nm[c] for c in l)}：逃げる うち{100*p2[j]:.0f}%（前の計算{100*pj0[0,j]:.0f}） 市場{100*mj[j]:.0f}% ｜この線が逃げたら1着 "+' '.join(f"{c}:{w1(Q2[j],c):.0f}%" for c in range(1,8)))
        print('  1着 うち（市場） '+' '.join(f"{c}{nm[c]}{w1(pm2,c):.0f}({w1(mk[0],c):.0f})" for c in range(1,8))); ev=pm2*V; g=np.flatnonzero((V>=50)&(V<=300)); g=g[np.argsort(-ev[g])][:8]; lab=(p2[:,None]*Q2).argmax(0); print('  50〜300倍で割安な順 ',[(tb.NAME[k],float(V[k]),f"{100*pm2[k]:.2f}%",round(float(ev[k]),2),'逃'+str(L[lab[k]][0])) for k in g])
        print('  選んだ展開',None if not c else (L[c['j']],round(c['p'],2),round(c['m'],2),round(c['ev'],2),[(tb.NAME[k],float(V[k]),round(100*q,2),round(float(q*V[k]),2),m) for k,q,m in c['t']]))
        out[r['race_id']]={'at':f.get('at'),'pick':None if not c else {'line':L[c['j']],'p':c['p'],'m':c['m'],'t':[(tb.NAME[k],float(V[k]),q,m) for k,q,m in c['t']]}}
    json.dump(out,open(S+'sh/now_out.json','w'),ensure_ascii=False)
