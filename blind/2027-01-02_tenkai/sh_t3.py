import io,contextlib
src=open('/tmp/claude-0/s/765423192014/scratchpad/sh/t2.py').read().split('# ② 形ごとの1着')[0]
with contextlib.redirect_stdout(io.StringIO()): exec(src)
# 前受けした線（公式記録のS）・周回中の位置（映像の隊列）
tri={o['id']:tr for o,_,tr in R}; S1=np.zeros((n,1)); POS=np.full(n,np.nan); q0=0
for a,(o,v,i) in enumerate(T):
    L=[l for l in o['L'] if len(l)>1]; row=(tri[o['id']].get('shuukai') or tri[o['id']].get('akaban') or []); fl={c:k for k,g in enumerate(row) for c in g}; hp=sorted([fl[l[0]] for l in L if l[0] in fl])
    for l in L:
        S1[q0]=o['S'] in l if o['S'] else 0
        if len(hp)==len(L): POS[q0]=hp.index(fl[l[0]])/max(len(L)-1,1)
        q0+=1
know=np.array([bool(T[a][0]['S']) for a in ra]); nl=np.array([sum(len(l)>1 for l in T[a][0]['L']) for a in ra]); print('前受けが分かるレース',len(set(ra[know])),'周回中の位置が分かる先頭',int((~np.isnan(POS)).sum()),'/',n)
def go(t,X,m,ref=None):
    p=np.zeros((n,4)); 
    for k in range(6): p[(fold==k)&m]=mp(multi(X[(fold!=k)&m],y4[(fold!=k)&m]),X[(fold==k)&m])
    l=np.log(np.maximum(p[np.arange(n),y4],1e-9))[m]; s=f"  {t}: 当てた型の見込み{100*np.exp(l.mean()):.1f}% 的中{100*(p[m].argmax(1)==y4[m]).mean():.1f}%"; 
    if ref is not None: d=l-ref; s+=f" 改善{1000*d.mean():+.1f}±{1960*d.std()/len(d)**.5:.1f}"
    print(s); return l
s=S1[:,:1]-.5; es=(Xs[:,9:10]); r=go('基本（作戦・B・売れ方）',Xb,know); go('＋選手の仕掛けの記録',Xs,know,r); rS=go('＋前受けが分かっていたら',np.c_[Xb,s,s*Xb[:,:1],s*(nl[:,None]-2.5)],know,r); go('＋前受け＋仕掛けの記録',np.c_[Xs,s,s*Xs[:,:1],s*(nl[:,None]-2.5),s*es],know,rS)
m=know&~np.isnan(POS); po=np.where(np.isnan(POS),.5,POS)[:,None]-.5; r=go('位置の分かるレース：基本',Xb,m); rP=go('＋周回中の位置が分かっていたら',np.c_[Xb,po,np.abs(po),po*Xb[:,:1]],m,r); go('＋位置＋仕掛けの記録',np.c_[Xs,po,np.abs(po),po*Xs[:,:1],po*es,np.abs(po)*es],m,rP)
e=Xs[:,9]; hi=e>np.median(e)
for t,z in (('前受け',S1[:,0]>0),('前受けでない',S1[:,0]==0)):
    for u,w in (('早い仕掛けが多い人',hi),('少ない人',~hi)): k=know&z&w; b=np.bincount(y4[k],minlength=4); print(f"  {t}・{u} {k.sum()}回: 打鐘まで{100*b[0]/k.sum():.0f}% ホーム〜2角{100*b[1]/k.sum():.0f}% バック以降{100*b[2]/k.sum():.0f}% 仕掛けず{100*b[3]/k.sum():.0f}%")
# 前受けは読めるか：見込みは「ライン合計のSが一番多い線」
c=t_=0
for a,(o,v,i) in enumerate(T):
    L=[l for l in o['L'] if len(l)>1]
    if not o['S'] or len(L)<2: continue
    t_+=1; c+=o['S'] in max(L,key=lambda l:sum(o['e'][x][2] or 0 for x in l))
print(f'  Sの合計が一番多い線が前受けした {100*c/t_:.0f}% ({t_}レース)')
