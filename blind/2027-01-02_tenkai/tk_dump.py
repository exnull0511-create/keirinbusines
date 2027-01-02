"""本番の計算（ai/tenkai_all.py の train）を動かし、学んでいない年ごとに「全部入り」の結果を全年ぶん取り出して保存する（重みは保存しない）"""
import sys,inspect,pickle,numpy as np
sys.path.insert(0,'/home/user/keirinbusines')
from ai import tenkai_all as z
s=inspect.getsource(z.train)
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
rep('        w, rw = learn([q for q in Y if q != y])\n','''        w, rw = learn([q for q in Y if q != y])
        for q in Y:
            E, J, s_, c, b, h = T[q]
            J2 = full(E, J, s_, c, b, w, rw)
            print(y, q, flush=True)
            np.savez(f"{DIR}/j_{y}_{q}.npz", p=J2[0], Q=J2[1].astype(np.float32), x=J2[3], C=J2[4])
            if q == y:
                pickle.dump(dict(D=E, S=s_, sc=c, bank=b, win=h, id=[r[3]["id"] for r, g in zip(R, yy == q) if g]), open(f"{DIR}/d_{q}.pkl", "wb"), protocol=4)
        continue
''')
k=s.index('    Z = np.array(Z, float)'); s=s[:k]+'    return\n'
z.__dict__.update(DIR=sys.argv[2],pickle=pickle); exec(s,z.__dict__)
if __name__=='__main__': z.train(sys.argv[1],None)
