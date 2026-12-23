"""熊本の今日のレースの「レース前に分かる情報だけ」を出す。結果・払戻・確定オッズ・着順は読まない（キーごと捨てる）"""
import gzip, json, itertools, collections, glob, sys
D = 'data'; DAY = '2026-12-23'; VEN = '熊本'
live = json.loads(gzip.open(f'{D}/live/{DAY}.json.gz', 'rt').read())
A = json.load(open(f'{D}/assist/{DAY}.json'))
K = json.load(open(f'{D}/karte/riders.json')); K = K.get('riders', K)
SAFE = ('race_id', 'venue', 'race_no', 'race_type', 'grade', 'start_time', 'close_time', 'lines', 'tactics', 'n')
EK = ('car', 'name', 'class', 'style', 'pref', 'age', 'score', 'S', 'B', 'nige', 'makuri', 'comment')
out = []
for r0 in live['races']:
    if r0.get('venue') != VEN: continue
    r = {k: r0.get(k) for k in SAFE}; r['entries'] = [{k: e.get(k) for k in EK} for e in r0.get('entries', [])]
    rid = r['race_id']; n = len(r['entries'])
    # 締切前のオッズ（監視の記録）。締切2〜5分前の最後の時点
    snap = None
    for f in glob.glob(f'{D}/odds_ts/{DAY}/{rid}.jsonl.gz'):
        for l in gzip.open(f, 'rt'):
            x = json.loads(l)
            if x.get('v') and x.get('min_to_close') is not None and 2 <= x['min_to_close'] <= 5: snap = x
    if snap:
        v = snap['v']; P = list(itertools.permutations(range(1, n + 1), 3)); lines = r['lines']
        lid = {c: i for i, l in enumerate(lines) for c in l}; pos = {c: j for l in lines for j, c in enumerate(l)}; sz = {c: len(l) for l in lines for c in l}
        inv = [1 / o if o else 0 for o in v]; s = sum(inv); G = collections.defaultdict(float); p1 = collections.Counter(); low = collections.defaultdict(list)
        for (a, b, c), x, o in zip(P, inv, v):
            p1[a] += x / s
            if sz.get(a) == 1: k = f'単騎{a}'
            else:
                t = 'T3' if pos[a] >= 2 else ('LB' if lid[a] == lid[b] and pos[b] == 1 else 'LX') if pos[a] == 0 else ('BL' if lid[a] == lid[b] and pos[b] == 0 else 'BX')
                k = '-'.join(map(str, lines[lid[a]])) + ' ' + t
            G[k] += x / s; low[k].append((o, f'{a}-{b}-{c}'))
        r['odds_at'] = snap.get('at'); r['min'] = snap['min_to_close']
        r['p1'] = {c: round(p1[c], 3) for c in range(1, n + 1)}
        r['tenkai'] = [(k, round(x, 3), sorted(low[k])[:3]) for k, x in sorted(G.items(), key=lambda z: -z[1])[:8]]
        r['fav'] = sorted(zip(v, [f'{a}-{b}-{c}' for a, b, c in P]))[:8]
    P = A['power'].get(rid, {}); X = A['races'].get(rid, {})
    r['riders'] = {}
    for e in r['entries']:
        nm = e['name']; k = K.get(nm) if isinstance(K, dict) else None
        r['riders'][e['car']] = dict(power={x: P.get(str(e['car']), {}).get(x) for x in ('p1', 'p3', 'mark', 'kc', 'ev')}, lead=A['lead'].get(nm),
            meet=[(m['date'], m['race_type'], m['rank'], m['role'], m['tactic'], m['sb'], m['kim'], m['lap_rk']) for m in A['meet'].get(nm, []) if m['date'] < DAY],
            karte=dict(tactic=k.get('tactic'), where=k.get('where'), bante=k.get('bante', {}).get('follow'), cond=(k.get('cond') or {}).get('mark')) if k else None)
    r['pairs'] = [(p['a'], p['b'], p['n'], p['onetwo'], p['chigire'] + p.get('hanare', 0), p['vid']) for p in X.get('pairs', [])]; r['chig'] = X.get('chig')
    out.append(r)
json.dump(out, open('blind/kumamoto_pre.json', 'w'), ensure_ascii=False)
print(len(out), 'レース', [(r['race_no'], r['race_type'], 'オッズあり' if r.get('tenkai') else 'オッズなし') for r in out])
