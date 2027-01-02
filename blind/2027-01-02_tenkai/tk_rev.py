"""単騎が実際にどう動いたか（短評から）と、3着内。事前の戦法の印で当てられるか（7車・ガールズ除く。短評がある分だけ）"""
import pickle,re,collections
A=[x for x in pickle.load(open('tk/raw.pkl','rb')) if x[2]==7]; K=(('自分で動いた','捲|カマ|先行|逃|スパート|仕掛|叩|3半|2角'),('逃げた線に付いた','先手|番手|3番手|4番手|切替|追上|好位|続|マーク'),('中団','中団'),('後方','後方|ドン尻|立遅|機無|苦戦|失敗'))
C=collections.defaultdict(lambda:[0,0,0]); M=collections.defaultdict(collections.Counter); tot=0
for id,d,N,L,E,R,ty in A:
    for l in L:
        c=l[0]; x=R.get(c)
        if len(l)>1 or not x or not x[3]: continue
        k=next((k for k,p in K if re.search(p,x[3])),'ほか'); rk=int(x[0]) if str(x[0]).isdigit() else 9; v=C[k]; v[0]+=1; v[1]+=rk==1; v[2]+=rk<=3; tot+=1
        t=E[c][12]; M['自力型' if t in('カマシ','押え先','先行','まくり') else t if t in('追上','自在') else 'ほか'][k]+=1
for k,v in C.items(): print(k,v[0],f'{v[0]/tot:.0%}','1着',f'{v[1]/v[0]:.0%}','3着内',f'{v[2]/v[0]:.0%}')
for t,c in M.items(): n=sum(c.values()); print(t,n,{k:f'{v/n:.0%}' for k,v in c.most_common()})
