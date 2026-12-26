import json,itertools,glob,gzip,statistics as st
exec(open('grade.py').read().split("def bs")[0])
P=[''.join(map(str,c)) for c in itertools.permutations(range(1,8),3)]
F={}
for f in glob.glob('races/2026/2026-1[12]*.gz'):
    for l in gzip.open(f,'rt'):
        x=json.loads(l)
        if x['race_id'] in S: F[x['race_id']]=x
x=F[R[0]['race_id']]; print([k for k in x if 'odds' in k], type(x.get('odds')), str(x.get('odds'))[:120])
def fin(x):
    o=x.get('odds'); o=o.get('3連単') if isinstance(o,dict) else o
    return o.get('v') if isinstance(o,dict) else o
w=[];sel=[];al=[];mis=0
for r in R:
    v=fin(F[r['race_id']]); 
    if not v or len(v)!=210: mis+=1; continue
    fv=dict(zip(P,v)); r['fv']=fv; c=r['res'][0][0]
    w.append((r['res'][0][1]/100)/r['v'][c]); sel.append(sum(1/r['v'][t] for t in r['tickets'])/sum(1/fv[t] for t in r['tickets'] if fv[t])); 
    al+= [fv[t]/r['v'][t] for t in P if fv[t] and r['v'][t]<100]
    if fv[c] and abs(fv[c]*100-r['res'][0][1])>20: print('配当と確定オッズが不一致',r['no'],fv[c],r['res'][0][1])
print('欠け',mis,'当たり目の確定/直前 中央値',round(st.median(w),2),'全目(100倍未満)',round(st.median(al),2),'買い目の合成の変化(確定/直前)',round(st.median([1/x if 0 else x for x in sel]),2))
print('確定オッズで合成5倍を割ったレース',sum(1/sum(1/r['fv'][t] for t in r['tickets'] if r['fv'][t])<5 for r in R if 'fv' in r))
# 確定オッズでの見込み
e=0
for r in R:
    z=sum(1/x for x in r['fv'].values() if x); e+=sum(1/r['fv'][t] for t in r['tickets'] if r['fv'][t])/z
print('確定オッズでの見込み的中',round(e,1))
# 人気の1-2着を切った影響
def pair(r):
    h={}
    for k,x in r['q'].items(): h[k[:2]]=h.get(k[:2],0)+x
    k=max(h,key=h.get); return k,h[k]
A=[(r,*pair(r)) for r in R]
ex=[(r,k,p) for r,k,p in A if k not in {t[:2] for t in r['tickets']}]; inn=[(r,k,p) for r,k,p in A if k in {t[:2] for t in r['tickets']}]
for n,X in (('一番人気の1-2着を切った',ex),('入れた',inn)): print(n,len(X),'実際に来た',sum(r['res'][0][0][:2]==k for r,k,p in X),'見込',round(sum(p for *_,p in X),1),'自分の的中',sum(r['ret']>0 for r,*_ in X),'見込',round(sum(r['p'] for r,*_ in X),1))
for tag in ('離れ','弱','良い|良く|5/5','上り遅','上り速'):
    X=[r for r in R if any(t in r['yomi'] for t in tag.split('|'))]; print('読みに',tag,len(X),'的中',sum(r['ret']>0 for r in X),'見込',round(sum(r['p'] for r in X),1))
# 3着を絞らない場合（あと知恵）
c=p=h=0
for r in R:
    T={a+x for a in {t[:2] for t in r['tickets']} for x in '1234567' if x not in a and r['v'][a+x]<=300}; c+=100*len(T); y=r['res'][0]; h+=y[0] in T; p+=y[1] if y[0] in T else 0
print('3着全部なら',c//100,'点 的中',h,'回収',round(p/c,2))
print('払戻の上位を含む結果（100倍以上33本）のうち頭が合った',sum(r['res'][0][0][0] in {t[0] for t in r['tickets']} for r in R if r['res'][0][1]>=10000))
