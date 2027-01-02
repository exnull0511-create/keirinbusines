"""eng2 を直した版：①別々の線を同じ線と取り違えない（S）②少ない形の当てすぎを強く薄める（shr 倍）。python3 eng3.py 年 名前…"""
import sys; S='/tmp/claude-0/s/765423192014/scratchpad/tr2/'; sys.path.insert(0,S+'tr')
import numpy as np,time,eng2; from eng import *; from eng2 import hist,rf2,g2
OPT={'今':(0,1,''),'薄3':(0,3,''),'線':(1,1,''),'線薄3':(1,3,''),'線薄8':(1,8,''),'線薄3単':(1,3,'u'),'薄8':(0,8,''),'薄20':(0,20,''),'薄50':(0,50,''),'線薄20':(1,20,'')}
def g3(D,c,b,opt):
    same,shr,ex=opt; G=[(g,s,l*shr) for g,s,l in g2(D,c,b,'WFN')]; P=D['PP']
    if same:
        ln=D['ln'].astype(np.int32); r=D['ro'].astype(np.int32); oth=(c>=6)   # 「それ以外の線」と単騎どうしの組だけ区別が要る
        for x,y in((0,1),(1,2),(0,2)):
            lx,ly=ln[:,P[:,x]],ln[:,P[:,y]]; sm=(lx==ly)&(lx>=0); G.append(((np.where(sm,1,0)*16+r[:,P[:,x]]*4+r[:,P[:,y]]+32*(oth[:,P[:,x]]&oth[:,P[:,y]])).astype(np.int32),64,30*shr))
        ord3=(ln[:,P[:,0]]==ln[:,P[:,1]])*1+(ln[:,P[:,1]]==ln[:,P[:,2]])*2+(ln[:,P[:,0]]==ln[:,P[:,2]])*4; G.append(((ord3*64+r[:,P[:,0]]*16+r[:,P[:,1]]*4+r[:,P[:,2]]).astype(np.int32),512,40*shr))
    return G
def learn3(A,tr,opt,T=4):
    X,ok=rf2(A,'R'); w=clogit(X[tr],ok[tr],A['run'][tr]); pr=soft(X,ok,w); g=tr&(A['run']>=0); R=sub(A,g); lm=np.log(np.maximum(base(R),1e-7)).astype(np.float32); c,b=codes(R,R['run'],pr[g]); return w,fitq(R,lm,g3(R,c,b,opt),R['win'],T)
def apply3(E,w,th,opt):
    X,ok=rf2(E,'R'); pe=soft(X,ok,w); lm=np.log(np.maximum(base(E),1e-7)).astype(np.float32); Q=[]
    for j in range(4):
        c,b=codes(E,np.full(len(pe),j),pe); lg=lm.copy()
        for (g,_,_),t in zip(g3(E,c,b,opt),th): lg+=t[g]
        p=np.exp(lg-lg.max(1,keepdims=True)); Q.append(p/p.sum(1,keepdims=True))
    Q=np.stack(Q,1); pj=pe[:,:4]*(E['sz'][:,:4]>0); pj/=np.maximum(pj.sum(1,keepdims=True),1e-9); pm=(pj[...,None]*Q).sum(1); none=pj.sum(1)<.5; pm[none]=base(E)[none]; return pj,Q,pm
if __name__=='__main__':
    import rat; y=sys.argv[1]; A=load(7); A['H']=hist(A,7); d=A['meta'][:,0]; te=(d>=f'{y}-01-01')&(d<=f'{y}-12-31'); tr=d>='2025-01-01' if y=='2024' else d<f'{y}-01-01'; E=sub(A,te); a=np.arange(te.sum()); ref=None
    for nm in sys.argv[2:]:
        t0=time.time(); w,th=learn3(A,tr,OPT[nm],3); pj,Q,pm=apply3(E,w,th,OPT[nm]); l=-np.log(np.maximum(pm[a,E['win']],1e-8)); ref=l if ref is None else ref; x=ref-l; print(f"{y} {nm}：目{l.mean():.4f} 改善{1000*x.mean():+.2f}±{1000*x.std()/len(x)**.5:.2f}",round(time.time()-t0),'秒',flush=True)
        z=dict(pj=pj,Q=Q.astype(np.float32),pm=pm,V=E['V'],win=E['win'],run=E['run'],mk=base(E).astype(np.float32),sz=E['sz']); R,mj=rat.scen(z); rat.rep(f'   {y} {nm}',rat.best(R,1.1,1.2)); sys.stdout.flush()
        if len(sys.argv)==3: np.savez(S+f'tr/n_{y}_{nm}.npz',**z,mj=mj,meta=E['meta'],ln=E['ln'],ro=E['ro'],X=E['X'],H=E['H'])
