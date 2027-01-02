import pickle,numpy as np
S='/tmp/claude-0/s/765423192014/scratchpad/'; A=pickle.load(open(S+'sk/a.pkl','rb')); k=0
for r in A:   # 得点なし（0）は、そのレースの平均で埋める
    v=[x[1] for x in r['e'].values() if x[1]]
    if len(v)<len(r['e']) and v:
        m=float(np.mean(v)); k+=1
        for c,x in r['e'].items():
            if not x[1]: r['e'][c]=(x[0],m)+tuple(x[2:])
print('得点なしの選手がいたレース',k,'/',len(A)); pickle.dump(A,open(S+'tr2/sk/a.pkl','wb'))
t=open(S+'sk/m1.py',encoding='utf-8').read().split("if __name__=='__main__':")[0].replace("S+'sk/a.pkl'","S+'tr2/sk/a.pkl'"); ns={}; exec(t,ns); yr=np.array([int(r['d'][:4]) for r in A]); fit,prob,feat=ns['fit'],ns['prob'],ns['feat']
W={2024:fit(np.nonzero(yr>2024)[0]),2025:fit(np.nonzero(yr==2024)[0]),2026:fit(np.nonzero(yr<2026)[0])}; LP=[]
for i,r in enumerate(A):
    F=ns['F'][i] or feat(r); H,x=F; LP.append(dict(zip([l[0] for l in H],prob(W[yr[i]],x))) if H else {})
pickle.dump((LP,W),open(S+'tr2/sk/lp.pkl','wb'))
