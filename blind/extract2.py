"""S級の1レースずつ読む予想用：レース前に分かる情報だけを出す（結果・払戻・確定オッズ・着順は読まない）"""
import gzip, json, itertools, collections, glob, sys
D = 'data'; DAY = '2026-12-23'; RIDS = sys.argv[1:]
live = json.loads(gzip.open(f'{D}/live/{DAY}.json.gz', 'rt').read()); LR = {r['race_id']: r for r in live['races']}
A = json.load(open(f'{D}/assist/{DAY}.json')); K = json.load(open(f'{D}/karte/riders.json')); K = K.get('riders', K)
EK = ('car', 'name', 'class', 'style', 'pref', 'age', 'score', 'S', 'B', 'nige', 'makuri', 'comment')
def tenkai(v, n, lines):
    P = list(itertools.permutations(range(1, n + 1), 3)); lid = {c: i for i, l in enumerate(lines) for c in l}; pos = {c: j for l in lines for j, c in enumerate(l)}; sz = {c: len(l) for l in lines for c in l}
    inv = [1 / o if o else 0 for o in v]; s = sum(inv); G = collections.defaultdict(float); p1 = collections.Counter(); low = collections.defaultdict(list)
    for (a, b, c), x, o in zip(P, inv, v):
        p1[a] += x / s
        if sz.get(a) == 1: k = f'単騎{a}'
        else:
            t = 'T3' if pos[a] >= 2 else ('LB' if lid[a] == lid[b] and pos[b] == 1 else 'LX') if pos[a] == 0 else ('BL' if lid[a] == lid[b] and pos[b] == 0 else 'BX')
            k = '-'.join(map(str, lines[lid[a]])) + ' ' + t
        G[k] += x / s; low[k].append((o, f'{a}-{b}-{c}'))
    return p1, sorted(G.items(), key=lambda z: -z[1]), low, sorted(zip(v, [f'{a}-{b}-{c}' for a, b, c in P]))
for rid in RIDS:
    r0 = LR[rid]; lines = r0['lines']; es = [{k: e.get(k) for k in EK} for e in r0['entries']]; n = len(es)
    v = None; src = ''
    for f in glob.glob(f'{D}/odds_ts/{DAY}/{rid}.jsonl.gz'):
        for l in gzip.open(f, 'rt'):
            x = json.loads(l)
            if x.get('v') and x.get('min_to_close') is not None and 2 <= x['min_to_close'] <= 5: v = x['v']; src = f"締切{x['min_to_close']:.1f}分前"
    if v is None and r0.get('odds'): v = r0['odds']; src = '朝〜昼の取得分'
    print(f"\n######## {r0['venue']}{r0['race_no']}R {r0['race_type']} 締切{r0.get('close_time')} 並び{lines} 作戦{r0.get('tactics')}  オッズ:{src}")
    P = A['power'].get(rid, {}); X = A['races'].get(rid, {})
    p1, G, low, fav = tenkai(v, n, lines) if v else ({}, [], {}, [])
    for e in es:
        nm = e['name']; p = P.get(str(e['car']), {}); L = A['lead'].get(nm) or {}; k = K.get(nm) or {}
        ld = f"先頭:前受{L.get('mae',0)}→B{L.get('mae_b',0)} 他{L.get('oth',0)}→B{L.get('oth_b',0)} 主導権時3内{L.get('b_t3',0)}/{L.get('b_n',0)}" if L.get('mae', 0) + L.get('oth', 0) >= 5 else f"番手:主導権時3内{L.get('bt3',0)}/{L.get('bn',0)}"
        mt = ' '.join(f"{m['date'][8:]}{m['rank']}着{m['role'][:2]}{m['tactic']}{m['sb']}{m['kim']}" for m in A['meet'].get(nm, []) if m['date'] < DAY)
        pv = ' '.join(f"{m['rank']}{m['role'][:2]}{m['kim']}{m['sb']}" for m in (A['prev'].get(nm) or [])[-4:])
        kt = ','.join(f'{a}{b}' for a, b in sorted((k.get('tactic') or {}).items(), key=lambda z: -z[1])[:3]); wh = ','.join(f'{a}{b}' for a, b in sorted((k.get('where') or {}).items(), key=lambda z: -z[1])[:2])
        bf = k.get('bante', {}).get('follow') or {}
        print(f" {e['car']} {nm[:5]:5} {e['class']}{e['style']}{e['age']} {e['pref']} 得{e['score']} S{e['S']}B{e['B']} 逃{e['nige']}捲{e['makuri']} 「{(e['comment'] or '')[:10]}」 市場1着{p1.get(e['car'],0):.2f} 調{p.get('mark')} 勝切{p.get('kc')} {p.get('ev') or ''}")
        print(f"     {ld} | 今節[{mt}] 前節[{pv}] | 映像n{k.get('n',0)} {kt} 仕掛{wh} 番手追走{bf} 上り順{k.get('lap_rk_avg')} 牽制{k.get('bante',{}).get('block_ok',0)}/{k.get('bante',{}).get('block_try',0)}")
    print(' 連係', [(p['a'], p['b'], p['n'], p['onetwo'], p['chigire'] + p.get('hanare', 0)) for p in X.get('pairs', [])], ' 千切れ', X.get('chig'))
    for k, x in G[:7]: print(f'  展開 {k:10} {x:.1%} 安い目{sorted(low[k])[:3]}')
    print('  人気', fav[:6])
