"""どの情報が「逃げた線が分かったときの目の出やすさ」を変えるか。組ごとに、その年を使わずに学んで採点"""
import numpy as np,sys,time
S='/tmp/claude-0/s/765423192014/scratchpad/'; sys.path.insert(0,S+'sh'); import e4
ex=np.load(S+'sh/extra.npz'); XI={i:k for k,i in enumerate(ex['ids'])}; ER,EC=ex['R'],ex['C']; P=e4.P
def roles(z,j):   # 0逃げ先頭 1逃げ番手 2逃げ3番手 3別先頭 4別番手以降 5単騎
    ln,ro=z['ln'].astype(int),z['ro'].astype(int); r=ln==j[:,None]; return np.where(ro==3,5,np.where(r,np.minimum(ro,2),np.where(ro==0,3,4)))
RN=['今節','今節1着','前日逃げ','前日上がり','上がり','地元','記者評価','記者印','年齢','勝率']
def rblock(z,rows,j,cols):
    c=roles(z,j); R=ER[rows][:,:7]; out=[]; h=R[...,0]
    for k in cols:
        v=R[...,k+1]; v=v-(v.mean(1,keepdims=True) if k>=4 else 0)
        for g in((0,),(1,),(3,),(2,4),(5,)): out.append(np.isin(c,g)*v)
    return np.stack(out,-1).astype(np.float32)
CN=['333','500','風','雨','2着まで','3着まで','決勝','S級','チャレンジ','初日']
def cblock(z,rows,j,cols):
    c=roles(z,j); C=EC[rows]; out=[]
    for k in cols:
        for g in(0,1,3,4,5): out.append((c==g)*C[:,k][:,None])
    return np.stack(out,-1).astype(np.float32)
GR={'力比べ':('p',None),'今節の走り':('r',[0,1,2,3]),'上がりの速さ':('r',[4]),'地元・年齢':('r',[5,8]),'記者の評価と印':('r',[6,7]),'勝率':('r',[9]),'バンク':('c',[0,1]),'風・雨':('c',[2,3]),'勝ち上がり条件・決勝':('c',[4,5,6]),'級・初日':('c',[7,8,9])}
if __name__=='__main__':
    Y=(2024,2025,2026); D={}
    for y in Y:
        z,r=e4.data(y); g=np.flatnonzero((z['run']>=0)&(z['run']<4)); g=g[np.array([i in XI for i in z['meta'][g,4]])]; zz={k:(v[g] if k!='mj' and len(v)==len(z['pj']) else v) for k,v in z.items() if k not in('pm','mk','V')}; j=zz['run'].astype(int); D[y]=(zz,r[g],np.array([XI[i] for i in zz['meta'][:,4]]),j,np.log(np.maximum(zz['Q'][np.arange(len(g)),j],1e-9)),zz['win'].astype(int))
    for nm in sys.argv[1:]:
        F={}
        for y in Y:
            z,r,rows,j,lq,w=D[y]; bl=[]
            for q in (list(GR) if nm=='全部' else nm.split('+')):
                t,c=GR[q]; bl.append(e4.rider(z,r,e4.score_of(z['meta'][:,4]))[np.arange(len(j)),j] if t=='p' else rblock(z,rows,j,c) if t=='r' else cblock(z,rows,j,c))
            F[y]=np.concatenate(bl,2)
        e4.NF=F[2026].shape[2]; s=[]; W={}
        for y in Y:
            w=e4.fit([(D[q][4],F[q],D[q][5]) for q in Y if q!=y],30.,4,6000); W[y]=w; lq,win=D[y][4],D[y][5]; a=np.arange(len(win)); p0=np.exp(lq); p0/=p0.sum(1,keepdims=True); d=np.log(e4.probs(lq,F[y],w)[a,win])-np.log(p0[a,win]); s.append((1000*d.mean(),1960*d.std()/len(d)**.5))
        print(f"{nm}（材料{e4.NF}）: 改善 "+' '.join(f"{y} {a:+.1f}±{b:.1f}" for y,(a,b) in zip(Y,s)),flush=True)
