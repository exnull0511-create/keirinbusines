import gzip,json,glob,pickle,collections,re,numpy as np,time
from multiprocessing import Pool
S='/tmp/claude-0/s/765423192014/scratchpad/'; MK={'◎':5,'○':4,'×':3,'▲':3,'△':2,'注':1}
def day(f):
    out=[]
    for l in gzip.open(f,'rt'):
        try: r=json.loads(l)
        except ValueError: continue
        e=r.get('entries') or []; res=r.get('result') or []
        if not 6<=len(e)<=9 or 'ガールズ' in (r.get('race_type') or ''): continue
        out.append((r['race_id'],r['date'],r.get('venue'),r.get('race_type') or '',r.get('advance_rule') or '',r.get('weather') or '',r.get('wind_speed'),[(x['car'],x['name'],x.get('pref'),x.get('evaluation'),MK.get(x.get('mark') or '',0),x.get('win_rate'),x.get('trio_rate'),x.get('age')) for x in e],{x['car']:(int(x['rank']) if str(x.get('rank','')).isdigit() else 9,x.get('last_lap'),'B' in (x.get('sb') or '')) for x in res}))
    return out
if __name__=='__main__':
    t=time.time(); fs=sorted(glob.glob(S+'data/races/*/*.jsonl.gz'),key=lambda f:f[-19:])
    with Pool(4) as p: A=[r for d in p.map(day,fs,chunksize=16) for r in d]
    print(len(A),round(time.time()-t),'秒',flush=True); A.sort(key=lambda r:(r[1],r[0])); import sys; sys.path.insert(0,'/home/user/keirinbusines')
    src=open('/home/user/keirinbusines/ai/similar.py').read(); VP={a:(b,int(c)) for a,b,c in re.findall(r'"([^"]+)": \("([^"]+)", (\d+)\)',src)}; print('場',len(VP),[v for v in collections.Counter(r[2] for r in A) if v not in VP])
    AG=collections.defaultdict(lambda:[0.,0.]); M=collections.defaultdict(list); buf=[]; cur=None; ids=[]; RX=[]; CX=[]
    for r in A:
        if r[1]!=cur:
            for nm,mt,dt,x in buf:
                if x[2] is not None: a=AG[nm]; a[0]=a[0]*.93+x[2]; a[1]=a[1]*.93+1
                M[nm]=[q for q in M[nm] if q[0]==mt][-3:]+[(mt,)+x]
            buf=[]; cur=r[1]
        i,d,ve,rt,adv,we,wi,es,rs=r; mt=i[:10]; vp,bk=VP.get(ve,('',400)); f=np.zeros((9,11),np.float32)
        ev=[x[3] for x in es if isinstance(x[3],(int,float))]; em=np.mean(ev) if ev else 0
        for c,nm,pref,e,mk,w,tr,age in es:
            q=[z for z in M.get(nm,[]) if z[0]==mt]; a=AG[nm]
            f[c-1]=[len(q)>0,sum(z[1]<=3 for z in q)-.43*len(q),sum(z[1]==1 for z in q)-.14*len(q),(q[-1][3] is not None and bool(q[-1][4])) if q else 0,(q[-1][3] or 0) if q else 0,np.clip(a[0]/(a[1]+3),-1,1)*3,pref==vp,((e if isinstance(e,(int,float)) else em)-em)/3,mk/5,((age or 35)-35)/10,(w or 0)/20]
        ids.append(i); RX.append(f); K=re.match(r'1着(?:〜(\d)着)?',adv); k=int(K.group(1) or 1) if K else 0
        CX.append([bk<=340,bk>=480,(wi or 0)>=3,'雨' in we or '雪' in we,k in(1,2),k>=3,'決勝' in rt and '準' not in rt,rt.startswith('S級'),rt.startswith('チャレンジ'),int(i[10:12])==1])
        laps=[z[1] for z in rs.values() if z[1]]; m=np.mean(laps) if len(laps)>=5 else None
        for c,nm,*_ in es:
            z=rs.get(c)
            if z: g=float(np.clip(m-z[1],-1,1)) if m and z[1] else None; buf.append((nm,mt,d,(z[0],g,g,z[2])))
    np.savez(S+'sh/extra.npz',ids=np.array(ids),R=np.stack(RX),C=np.array(CX,np.float32)); print('平均',np.stack(RX)[:,:7].mean((0,1)).round(2),np.array(CX,float).mean(0).round(2),round(time.time()-t),'秒')
