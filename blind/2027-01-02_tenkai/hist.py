"""選手ごとの過去（その日より前だけ）：勝ち切り・3着内・逃げの癖・先行の線がいるときの逃げ・逃げたとき/逃げないときの先頭の着。全部 実際−市場(見込み)の差を半年強で薄めながら足す"""
import pickle,numpy as np,collections
S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; O=pickle.load(open(S+'sk/a.pkl','rb')); LP=pickle.load(open(S+'sk/lp.pkl','rb'))[0]
from datetime import date
HL=300.; day=lambda d:date.fromisoformat(d).toordinal(); H=collections.defaultdict(lambda:np.zeros(14)); last={}; out={}; buf=[]; cur=None
def dec(k,t):
    v=H[k]; 
    if k in last and t>last[k]: v*=.5**((t-last[k])/HL)
    last[k]=t; return v
for i,o in enumerate(O):
    t=day(o['d'])
    if cur!=t:
        for k,ix,x in buf: dec(k,t)[ix]+=x
        buf=[]; cur=t
    n=o['n']; f=np.zeros((n,6),np.float32); hd={l[0]:l for l in o['L'] if len(l)>1}; role={c:(0 if k==0 else 1 if k==1 else 2) if len(l)>1 else 3 for l in o['L'] for k,c in enumerate(l)}
    for c in range(1,n+1):
        k=o['e'][c][0]; v=dec(k,t); w1,w2,w3=(float(o[q][c-1]) for q in('w1','w2','w3')); m3=min(w1+w2+w3,1); r=o['rk'].get(c,9)
        f[c-1]=[np.log((v[0]+2)/(v[1]+2)),np.log((v[2]+5)/(v[3]+5)),v[4]/(v[5]+8),v[6]/(v[7]+8),np.log((v[8]+1.5)/(v[9]+1.5)),np.log((v[10]+1.5)/(v[11]+1.5))]
        buf.append((k,[0,1,2,3],np.array([r==1,w1,r in(1,2,3),m3],float)))
        if c in hd and o['B'] and LP[i].get(c) is not None:
            e=(o['B'] in hd[c])-float(LP[i][c]); sen=any(q!=c and o['tac'].get(q)=='先行' for q in hd); buf.append((k,[4,5],np.array([e,1.])))
            if sen: buf.append((k,[6,7],np.array([e,1.])))
            buf.append((k,[8,9] if o['B'] in hd[c] else [10,11],np.array([r==1,w1],float)))
    out[o['id']]=f
pickle.dump(out,open(S+'tr/hist.pkl','wb')); x=np.concatenate([v for v in list(out.values())[30000:]]); print(x.shape,np.quantile(x,[.05,.25,.5,.75,.95],0).round(2).T)
