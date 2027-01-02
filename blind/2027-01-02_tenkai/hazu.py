import pickle,numpy as np,collections
from itertools import permutations
S='/tmp/claude-0/s/765423192014/scratchpad/sh/out/'; B=pickle.load(open(S+'miss.pkl','rb')); M=pickle.load(open(S+'meta.pkl','rb')); P=np.array(list(permutations(range(7),3)))
G=('333バンク',); B3={"前橋","松戸","千葉","小田原","伊東","富山","奈良","防府"}; B5={"宇都宮","大宮","高知"}
n=len(B); Y=np.array([int(b['y']) for b in B]); cost=np.array([b['c'] for b in B],float); back=np.array([b['b'] for b in B],float); hit=back>0
stake=lambda m:{0:300,1:200}.get(len(m),0)
own=np.array([sum(q for k,q,m in b['t'] if stake(m)) for b in B]); mkp=[]; F=collections.defaultdict(lambda:np.empty(n,object)); why=np.empty(n,object); near=np.empty(n,object)
for i,b in enumerate(B):
    V=b['V']; inv=np.where(V>0,1/np.maximum(V,1e-9),0); mk=inv/inv.sum(); T=[(k,q,m) for k,q,m in b['t'] if stake(m)]; mkp.append(sum(mk[k] for k,_,_ in T)); w=P[b['win']]; q=[P[k] for k,_,_ in T]
    run=b['run']==b['j']; h=hit[i]
    why[i]='的中' if h else ('別の線が逃げた' if not run else '逃げは合った・1着が違う' if not any(x[0]==w[0] for x in q) else '1着は合った・2着が違う' if not any(x[0]==w[0] and x[1]==w[1] for x in q) else '1・2着は合った・3着が違う')
    near[i]=any(sorted(x)==sorted(w) for x in q) and not h
    m=M.get(b['id'],{}); ln,ro,sz=b['ln'].astype(int),b['ro'].astype(int),b['sz']; j=b['j']; rt=m.get('race_type') or ''; L=[s for s in sz[:4] if s>1]; solo=int((ro==3).sum())
    f=F; c=m.get('close_time') or '00:00'; fav=V[V>0].min(); f1=np.array([mk[P[:,0]==c_].sum() for c_ in range(7)]); ld=[int(x) for x in np.flatnonzero((ro==0)|(ro==3))]
    f['級'][i]='S級' if 'S級' in rt else 'チャレンジ' if 'チャレ' in rt else 'A級'
    f['種別'][i]='決勝' if '決勝' in rt and '準決勝' not in rt else '準決勝' if '準決勝' in rt else '予選' if '予' in rt else '一般・選抜など負け戦や特選'
    f['何日目'][i]={1:'初日',2:'2日目',3:'3日目'}.get(int(b['id'][10:12]),'4日目以降')
    f['バンク'][i]='333' if m.get('venue') in B3 else '500' if m.get('venue') in B5 else '400'
    f['天気'][i]='雨・雪' if m.get('weather') in('雨','雪') else '晴・曇' if m.get('weather') else '不明'
    f['時間'][i]='〜12時' if c<'12:00' else '12〜17時' if c<'17:00' else '17〜21時' if c<'21:00' else '21時〜'
    f['線の数'][i]=f'{len(L)}つ'; f['単騎'][i]=f'{min(solo,2)}人'+('以上' if solo>1 else '')
    f['逃げる線の車数'][i]=f'{int(sz[j])}車'
    f['1番人気のオッズ'][i]='〜5倍' if fav<5 else '5〜8倍' if fav<8 else '8〜12倍' if fav<12 else '12倍〜'
    f['一番売れている1着'][i]='50%〜' if f1.max()>=.5 else '35〜50%' if f1.max()>=.35 else '〜35%'
    f['逃げる見込み'][i]='〜35%' if b['p']<.35 else '35〜55%' if b['p']<.55 else '55〜75%' if b['p']<.75 else '75%〜'
    r=b['p']/max(b['m'],.02); f['割安度'][i]='1.2〜1.35' if r<1.35 else '1.35〜1.6' if r<1.6 else '1.6〜2' if r<2 else '2〜'
    f['見込み×オッズ'][i]='1.1〜1.2' if b['ev']<1.2 else '1.2〜1.35' if b['ev']<1.35 else '1.35〜1.6' if b['ev']<1.6 else '1.6〜'
    f['市場の本線と同じか'][i]='同じ線' if int(np.argmax(b['mj']))==j else '違う線'
    f['前の計算とのずれ'][i]='ほぼ同じ' if abs(b['p']-b['pjb'][j])<.05 else '上げた' if b['p']>b['pjb'][j] else '下げた'
    f['点数'][i]=f'{len(T)}点'
    hd=[int(np.flatnonzero((ln==j)&(ro==0))[0])] if ((ln==j)&(ro==0)).any() else [int(np.flatnonzero(ln==j)[0])]; d=b['X'][j,6]
    f['先頭と番手の得点差'][i]='先頭が下' if d<0 else '0〜3点上' if d<3 else '3点以上上'
    fr=collections.Counter('逃げた線の先頭' if x[0]==hd[0] else '逃げた線の番手' if ln[x[0]]==j and ro[x[0]]==1 else '別の線' for x in q).most_common(1)[0][0]; f['買い目の1着'][i]=fr
    top=int(np.argmax(b['Q']@np.eye(7)[P[:,0]])); w1=(b['Q']@np.eye(7)[P[:,0]]).max(); f['逃げたときの1着の固さ'][i]='〜35%' if w1<.35 else '35〜50%' if w1<.5 else '50%〜'
    se=np.sort(b['X'][[k for k in range(4) if sz[k]>0],0])[::-1]; f['先行争い（先行力1位と2位の差）'][i]='僅差' if len(se)>1 and se[0]-se[1]<np.float32(.25) else '差あり'
    ex=b['S'][:,6]; f['選手の記録の少なさ'][i]='少ない' if ex.min()<5 else '十分'
    sc=b['sc']; f['得点の開き'][i]='小さい（〜8点）' if sc.max()-sc.min()<8 else '8〜13点' if sc.max()-sc.min()<13 else '13点〜'
    a=[z or 0 for z in m.get('age') or [0]]; f['逃げる先頭の年齢'][i]='〜29歳' if len(a)==7 and a[hd[0]]<30 else '30代' if len(a)==7 and a[hd[0]]<40 else '40歳〜'
    fv=int(np.argmax(mk)); f['1番人気の線が逃げる線か'][i]='人気の線が逃げる' if ln[P[fv][0]]==j else '人気でない線が逃げる'
mkp=np.array(mkp); pickle.dump(dict(F=dict(F),Y=Y,cost=cost,back=back,hit=hit,own=own,mkp=mkp,why=why,near=near),open(S+'hazu.pkl','wb'))
print('レース',n,'的中',hit.sum(),'うちの見込み',own.sum().round(),'市場',mkp.sum().round()); c=collections.Counter(why); print({k:f'{100*v/n:.1f}%' for k,v in c.most_common()}); print('3人は合ったが順番違い',round(100*near.mean(),1),'%（外れの中）'); print('逃げる線の的中 見込み',np.mean([b['p'] for b in B]).round(3),'実際',np.mean([b['run']==b['j'] for b in B]).round(3),'市場の見込み',np.mean([b['m'] for b in B]).round(3))
rng=np.random.default_rng(0); R=[]
for k,v in F.items():
    for g in sorted(set(v)):
        z=v==g
        if z.sum()<800: continue
        u=rng.integers(0,z.sum(),(500,z.sum())); cz,bz=cost[z],back[z]; lo,hi=np.quantile(100*bz[u].sum(1)/cz[u].sum(1),[.025,.975]); R.append((k,g,int(z.sum()),int(hit[z].sum()),100*hit[z].mean(),hit[z].sum()/own[z].sum(),hit[z].sum()/mkp[z].sum(),100*bz.sum()/cz.sum(),lo,hi,[round(100*back[z&(Y==y)].sum()/max(1,cost[z&(Y==y)].sum())) for y in(2024,2025,2026)]))
print('区分',len(R))
last=None
for r in R: print(('■'+r[0]) if r[0]!=last else '',f"{r[1]} {r[2]}R 当{r[3]} 的中{r[4]:.1f}% 見込み比{r[5]:.2f} 市場比{r[6]:.2f} 回収{r[7]:.0f}({r[8]:.0f}〜{r[9]:.0f}) {r[10]}",'★' if r[9]<100 or r[8]>105 else ''); last=r[0]
