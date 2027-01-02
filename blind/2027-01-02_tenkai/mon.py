# 本番の計算（ai/tenkai_all.py の train）をそのまま動かし、買ったレースごとの日付・掛け金・払戻を取り出す（重みは保存しない）
import sys,inspect,pickle
sys.path.insert(0,'/home/user/keirinbusines')
from ai import tenkai_all as z
s=inspect.getsource(z.train)
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
rep('        T[y] = (E,','        DT[y] = [(q[0]["d"], q[0]["id"] if "id" in q[0] else q[3]["id"]) for q, k in zip(R, g) if k]\n        T[y] = (E,')
rep('                r += [1, *Z[-1], Z[-1][1] > 0]\n','                r += [1, *Z[-1], Z[-1][1] > 0]\n                OUT.append((*DT[y][i], *Z[-1], sum(v > 0 for _, v in k)))\n')
rep('    w, rw = learn(Y)\n','    return\n')
DT,OUT={},[]; z.__dict__.update(DT=DT,OUT=OUT); exec(s,z.__dict__)
if __name__=='__main__':
    z.train(sys.argv[1],None); pickle.dump({'buy':OUT,'all':{y:[d for d,_ in v] for y,v in DT.items()}},open(sys.argv[2],'wb')); print(len(OUT))
