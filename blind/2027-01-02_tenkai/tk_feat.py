"""単騎の動きの材料（前日までの結果と、その日の出走表・並び・コメントだけ）。7車で単騎のいるレースだけ。→ tk/feat.pkl {race_id: (単騎の車番→材料の表 (7,K), 単騎が逃げたか, 地区の一致 (7,4線))}"""
import pickle,collections,re,numpy as np
REG={}
for k,v in {'北':'北海道 青森 岩手 宮城 秋田 山形 福島','関':'茨城 栃木 群馬 埼玉 東京 新潟 長野 山梨','南':'千葉 神奈川 静岡','中':'愛知 岐阜 三重 富山 石川 福井','近':'滋賀 京都 大阪 兵庫 奈良 和歌山','国':'鳥取 島根 岡山 広島 山口','四':'徳島 香川 愛媛 高知','九':'福岡 佐賀 長崎 熊本 大分 宮崎 鹿児島 沖縄'}.items():
    for p in v.split(): REG[p]=k
CP=(('自力','自力|先行|逃げ|仕掛け|カマ|捲|まく|攻め'),('前々','前々|前で|前から|積極'),('位置','位置|取れた|流れ|後ろ|付け|追走|ライン|さん|君|くん|見て'))
NAMES=['追上','自力型の印','まくり','イン待追込','自力と言う','前々と言う','位置と言う','逃げる癖','捲る癖','先手の後ろの癖','後方の癖','中団の癖','単騎の経験','逃げの回数','捲りの回数','差しの回数','マークの回数','Sの回数','Bの回数','単騎の勝ち越し1着','単騎の勝ち越し3着内','年齢']
def main():
    A=pickle.load(open('tk/raw.pkl','rb')); pm={}
    for y in('2024','2025','2026'):
        d=pickle.load(open(f'tk/d_{y}.pkl','rb')); V=d['D']['V']; q=np.where(V>0,1/np.maximum(V,1e-9),0); q/=q.sum(1,keepdims=True)
        from itertools import permutations
        P=np.array(list(permutations(range(7),3))); I=np.eye(7)[P]
        m1,m3=q@I[:,0],q@I.sum(1)
        for i,a,b in zip(d['id'],m1,m3): pm[i]=(a,b)
    H=collections.defaultdict(lambda:np.zeros(9)); out={}; A.sort(key=lambda x:(x[1],x[0])); day=None; buf=[]
    for id,d,N,L,E,R,ty in A:
        if d!=day:
            for k,v in buf: H[k]=H[k]*.97+v
            buf=[]; day=d
        so=[l[0] for l in L if len(l)==1]; B=[c for c,x in R.items() if 'B' in x[2]]
        if N==7 and id in pm and so:
            F=np.zeros((7,len(NAMES)),np.float32); 
            for c in so:
                e=E[c]; h=H[e[0]]; t=e[12]; s=e[11]; cl=next((k for k,p in CP if re.search(p,s)),''); z=max(e[6]+e[7]+e[8]+e[9],1); g=h[3]
                F[c-1]=[t=='追上',t in('カマシ','押え先','先行'),t=='まくり',t in('イン待','イン切','追込'),cl=='自力',cl=='前々',cl=='位置',
                    (h[1]+.03*8)/(h[0]+8)*5,(h[2]+.06*8)/(h[0]+8)*5,(h[4]+.23*4)/(g+4)*2,(h[5]+.2*4)/(g+4)*2,(h[6]+.07*4)/(g+4)*3,min(h[0],20)/20,e[6]/10,e[7]/10,e[8]/10,e[9]/10,min(e[4],20)/10,min(e[5],20)/10,h[7]/(h[0]+8)*3,h[8]/(h[0]+8)*3,((e[13] or 38)-38)/10]
            top=[l for l in L if len(l)>1]
            out[id]=(F,so,B[0] if len(B)==1 else None,{c:REG.get(e[1],'?') for c,e in E.items()})
        for c in so:
            x=R.get(c)
            if not x: continue
            t=x[3]; rk=int(x[0]) if str(x[0]).isdigit() else 9; v=np.zeros(9); v[0]=1; v[1]=c in B; v[2]='捲' in x[1] or '捲' in t
            if t: v[3]=1; v[4]=bool(re.search('先手|番手|切替|追上|続|マーク|好位',t)); v[5]=bool(re.search('後方|ドン尻|立遅|苦戦|機無',t)); v[6]='中団' in t
            if id in pm: v[7]=(rk==1)-pm[id][0][c-1]; v[8]=(rk<=3)-pm[id][1][c-1]
            buf.append((E[c][0],v))
    pickle.dump(out,open('tk/feat.pkl','wb'),protocol=4); print(len(out),'レース')
if __name__=='__main__': main()
