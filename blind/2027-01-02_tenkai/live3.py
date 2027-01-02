"""締切3分前・1分前のオッズで買い、確定で払戻（41日）。重みは2024・25年だけで学んだもの"""
import numpy as np,pickle,sys
S='/tmp/claude-0/s/765423192014/scratchpad/'; zc=np.load(S+'tr2/tr/n_2026_今.npz'); ids={i:k for k,i in enumerate(zc['meta'][:,4])}; N=np.load(S+'sh/q_2026.npz'); pc2=np.load(S+'sh/pj_2026.npy'); W0=pickle.load(open(S+'sh/runw.pkl','rb'))[0][2026][0]; J={x['id']:x for x in pickle.load(open(S+'jk/r.pkl','rb'))}; P=np.load(S+'tr2/tr/d7.npz')['PP'].astype(int); L=pickle.load(open(S+'tr2/tr/live7.pkl','rb')); rng=np.random.default_rng(0)
Zc={k:zc[k] for k in('Q','pj','ln','ro','X')}; NQ=N['Q']
for key in('v3','v1'):
    z=L[key]; g=np.array([i in ids and i in J for i in z['meta'][:,4]]); r=np.array([ids[i] for i in z['meta'][g,4]]); pj,Q,V,F,mk=(z[k][g] for k in('pj','Q','V','F','mk')); win=z['win'][g].astype(int); n=len(r); a=np.arange(n); has=z['sz'][g][:,:4]>0; ln,ro,X=(Zc[k][r] for k in('ln','ro','X')); ln=ln.astype(int); ro=ro.astype(int)
    Q2=Q*(NQ[r]/np.maximum(Zc['Q'][r],1e-12)); Q2/=Q2.sum(2,keepdims=True); p2=np.where(has,np.maximum(pj,1e-3)**(1+W0)*pc2[r]/np.maximum(Zc['pj'][r],1e-3)**(1+W0),0); p2/=np.maximum(p2.sum(1,keepdims=True),1e-9); bad=pj.sum(1)<.5; pm=z['pm'][g]; pm2=(p2[...,None]*Q2).sum(1); pm2[bad]=mk[bad]
    fm=np.where(F>0,1/np.maximum(F,1e-9),0); fm/=fm.sum(1,keepdims=True); l=lambda q:np.log(np.maximum(q[a,win],1e-9)); 
    print(f"■締切{key[1]}分前 {n}レース 当て方（市場3分前から千分率）: 今{1000*(l(pm)-l(mk)).mean():+.1f} 全部入り{1000*(l(pm2)-l(mk)).mean():+.1f}±{1960*(l(pm2)-l(mk)).std()/n**.5:.1f} 確定オッズの市場{1000*(l(fm)-l(mk)).mean():+.1f}")
    v0=np.stack([J[i]['v0'] if J[i].get('v0') is not None and len(J[i]['v0'])==210 else np.zeros(210) for i in z['meta'][g,4]]); dr=np.where((v0>0)&(V>0),V/np.maximum(v0,1e-9),1.); hit=np.arange(210)[None]==win[:,None]; b=(V>=50)&(V<=300); ev=pm2*V
    def rep(t,m):
        c=m.sum(1).astype(float); w=(m*hit*F).sum(1); 
        if c.sum()==0: return
        u=rng.integers(0,n,(400,n)); q=100*w[u].sum(1)/np.maximum(c[u].sum(1),1); print(f"   {t}: {int(c.sum())}点 {int((c>0).sum())}レース 当{int((m*hit).sum())}（市場の見込み{(m*mk).sum():.1f}・うち{(m*pm2).sum():.1f}） 回収{100*w.sum()/c.sum():.0f}%（{np.quantile(q,.025):.0f}〜{np.quantile(q,.975):.0f}）")
    for lo,hi in((9,99),) if 1 else ((0,.7),(.7,.85),(.85,1),(1,1.15),(1.15,1.4),(1.4,9)): rep(f'見込み×オッズ {lo}〜{hi}',b&(ev>=lo)&(ev<hi))
    for t,q in(('2割以上下がった',dr<=.8),('0〜2割下がった',(dr>.8)&(dr<1)),('上がった',dr>=1)): rep(f'1.0以上のうち、10分前から{t}目',b&(ev>=1)&q); 
    rep('比べる用：1.0未満で2割以上下がった目',b&(ev<1)&(dr<=.8))
    def mj(Q):
        x=has/np.maximum(has.sum(1,keepdims=True),1)
        for _ in range(40): x=x*np.einsum('ijk,ik->ij',Q,mk/np.maximum(np.einsum('ij,ijk->ik',x,Q),1e-12)); x/=np.maximum(x.sum(1,keepdims=True),1e-9)
        return x
    for nm,pp,QQ,pmm in(('今の選び方',pj,Q,pm),('全部入りの選び方',p2,Q2,pm2)):
        m=mj(QQ); lab=(pp[...,None]*QQ).argmax(1); e0=pmm*V; best=np.full(n,-1.); T=np.zeros((n,210),bool); bj=np.zeros(n,int)
        for j in range(4):
            e=np.where(b&(e0>=1.05)&(lab==j),e0,-1); o=np.argsort(-e,1,kind='stable')[:,:5]; s=np.take_along_axis(e,o,1); c=(s>0).sum(1); mean=np.where(c>0,np.where(s>0,s,0).sum(1)/np.maximum(c,1),-1); q=(c>0)&(mean>=1.1)&(pp[:,j]/np.maximum(m[:,j],.02)>=1.2)&(mean>best); t=np.zeros((n,210),bool); np.put_along_axis(t,o,s>0,1); T[q]=t[q]; best[q]=mean[q]; bj[q]=j
        rep(nm+'（同額）',T)
        PP=np.array(list(__import__('itertools').permutations(range(7),3))); ro=Zc['ro'][r].astype(int); ln=Zc['ln'][r].astype(int); t3=ro[:,PP[:,2]]; l3=ln[:,PP[:,2]]; f1=(l3==bj[:,None])&((t3==0)|(t3==3)); f2=V>=200; x6=Zc['X'][r][np.arange(n),bj,6]; f3=np.repeat(((x6>=0)&(x6<3))[:,None],210,1); nk=f1.astype(int)+f2+f3
        for a,k in (('傷0',nk==0),('傷1',nk==1),('傷2以上',nk>=2),('50〜100倍',V<100),('100〜200倍',(V>=100)&(V<200)),('200〜300倍',V>=200)): rep('   '+nm+' '+a,T&k)
