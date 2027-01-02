# 本番の計算（ai/tenkai_all.py の train）をそのまま動かし、買ったレースごとの日付・掛け金・払戻を取り出す（重みは保存しない）
import sys,inspect,pickle
sys.path.insert(0,'/home/user/keirinbusines')
from ai import tenkai_all as z
s=inspect.getsource(z.train)
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
rep('        T[y] = (E,','        DT[y] = [(q[0]["d"], q[0]["id"] if "id" in q[0] else q[3]["id"]) for q, k in zip(R, g) if k]\n        T[y] = (E,')
rep('                r += [1, *Z[-1], Z[-1][1] > 0]\n','                r += [1, *Z[-1], Z[-1][1] > 0]\n                OUT.append(dict(y=y,i=i,d=DT[y][i][0],id=DT[y][i][1],c=Z[-1][0],b=Z[-1][1],j=g["j"],p=g["p"],m=g["m"],ev=g["ev"],t=g["t"],win=int(h[i]),run=int(E["run"][i]),pj=J2[0][i],mj=J2[3][i],pjb=J[0][i],Q=J2[1][i,g["j"]],pmw=float(J2[2][i][h[i]]),V=E["V"][i],X=E["X"][i],ln=E["ln"][i],ro=E["ro"][i],sz=E["sz"][i],S=s[i],sc=c[i]))\n')
rep('    w, rw = learn(Y)\n','    return\n')
DT,OUT={},[]; z.__dict__.update(DT=DT,OUT=OUT); exec(s,z.__dict__)
if __name__=='__main__':
    import json,gzip,glob
    z.train(sys.argv[1],None); pickle.dump(OUT,open(sys.argv[2],'wb'),protocol=4); print(len(OUT))
