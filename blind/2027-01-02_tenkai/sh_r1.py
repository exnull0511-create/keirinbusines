"""選手ごとの役割別の力（相手の強さ込み）を前日までの結果で積み、レースごとに保存。
0 逃げて粘る 1 追って抜く 2 番手から差す 3 逃げて番手に差されない 4 番手で別線に負けない 5 全体の力 6 その役割の経験数"""
import pickle,collections,numpy as np,math,time
S='/tmp/claude-0/s/765423192014/scratchpad/'; t0=time.time(); O=pickle.load(open(S+'tr2/sk/a.pkl','rb')); O.sort(key=lambda o:(o['d'],o['id'])); R=collections.defaultdict(lambda:[0.]*6); C=collections.defaultdict(lambda:[0]*6)
sg=lambda z:1/(1+math.exp(-max(min(z,20),-20))); buf=[]; cur=None; out={}
def up(a,ia,b,ib,w,c0):   # a が勝ったら w=1
    buf.append((a,ia,b,ib,w,c0))
def flush():
    for a,ia,b,ib,w,c0 in buf:
        ra,rb=R[a],R[b]; ca,cb=C[a],C[b]; e=w-sg(c0+ra[ia]-rb[ib]); ra[ia]+=(.35/(1+ca[ia]/12)+.05)*e; rb[ib]-=(.35/(1+cb[ib]/12)+.05)*e; ca[ia]+=1; cb[ib]+=1
    buf.clear()
for o in O:
    if o['d']!=cur: flush(); cur=o['d']
    n=o['n']; nm={c:o['e'][c][0] for c in o['e']}; f=np.zeros((9,7),np.float32)
    ro={c:(3 if len(l)==1 else min(k,2)) for l in o['L'] for k,c in enumerate(l)}
    for c in nm: r=R[nm[c]]; k=C[nm[c]]; f[c-1,:6]=r; f[c-1,6]=k[0]+k[1]+k[2]
    out[o['id']]=f; rk=o['rk']; bl=next((l for l in o['L'] if o['B'] in l),None) if o['B'] else None; g=lambda c:rk.get(c,99)
    if bl:
        x=bl[0]
        for l in o['L']:
            if l is bl: continue
            y=l[0]
            if y in rk or x in rk: up(nm[y],1,nm[x],0,float(g(y)<g(x)),-.9)
            if len(bl)>1 and (y in rk or bl[1] in rk): up(nm[bl[1]],4,nm[y],1,float(g(bl[1])<g(y)),.9)
        if len(bl)>1 and (bl[1] in rk or x in rk): up(nm[bl[1]],2,nm[x],3,float(g(bl[1])<g(x)),-.1)
    cs=list(nm)
    w=[c for c in cs if c in rk]
    for i,a in enumerate(w):   # 全体の力：着順が上の人が下の人に勝った（1人あたりの重みは小さく）
        for b in w[i+1:]:
            ra,rb=R[nm[a]][5],R[nm[b]][5]; e=(g(a)<g(b))-sg(ra-rb); buf.append((nm[a],5,nm[b],5,float(g(a)<g(b)),0.))
flush(); ids=list(out); np.savez(S+'sh/rate.npz',ids=np.array(ids),F=np.stack([out[i] for i in ids])); pickle.dump({'R':dict(R),'C':dict(C)},open(S+'sh/rate_last.pkl','wb')); print(len(ids),round(time.time()-t0),'秒'); F=np.stack([out[i] for i in ids[-20000:]]); print('ばらつき',F[:,:7,:6].std((0,1)).round(2))
