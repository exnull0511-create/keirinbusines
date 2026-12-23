"""結果を見ずに、レース前の情報だけで展開の見込みを作る（市場の展開×これまでの検証で出た補正）"""
import json
races = json.load(open('blind/kumamoto_pre.json')); out = []
for r in races:
    S = 'S級' in r['race_type']; R = {int(k): v for k, v in r['riders'].items()}; lines = r['lines']
    G = {k: x for k, x, _ in r['tenkai']}; tot = sum(G.values()); f = {}; why = {}
    for k in G:
        m = 1.0; w = []
        if k.startswith('単騎'):
            c = int(k[2:]); kc = R[c]['power']['kc']
            if kc is not None and kc <= -0.81: m *= .92; w.append('単騎・勝ち切り下位')
            if kc is not None and kc >= 0.71: m *= 1.06; w.append('単騎・勝ち切り上位')
        else:
            ln, t = k.split(' '); L = [int(x) for x in ln.split('-')]
            if t in ('LB', 'LX'):
                c = L[0]; m *= 1.06 if S else 1.03; w.append('先頭の1着は割安')
                ld = R[c]['lead'] or {}
                if ld.get('b_n', 0) >= 20 and ld['b_t3'] / ld['b_n'] >= .7: m *= 1.06; w.append('先行の残り脚あり')
                kc = R[c]['power']['kc']
                if kc is not None and kc >= 1.1: m *= 1.05; w.append('勝ち切り上位1割')
                if kc is not None and kc <= -0.81: m *= .95; w.append('勝ち切り下位')
            elif t in ('BL', 'BX'):
                c = L[1]; ev = R[c]['power']['ev'] or []; kc = R[c]['power']['kc']
                if any(e in ('落車明け', '失格明け') or e.endswith('ぶり') for e in ev): m *= .9; w.append('番手が落車明け・久しぶり')
                if (r.get('chig') or {}).get(str(c)): m *= .92; w.append('番手が直近に千切れ')
                if kc is not None and kc <= -0.81: m *= .95; w.append('番手の勝ち切り下位')
        f[k] = m; why[k] = w
    p = {k: (G[k] * f[k]) ** 1.05 for k in G}; s = sum(p.values()); p = {k: round(x / s * tot, 4) for k, x in p.items()}
    out.append(dict(race_id=r['race_id'], race_no=r['race_no'], race_type=r['race_type'], mkt={k: round(x, 4) for k, x in G.items()}, mine=p, why=why))
json.dump(out, open('blind/kumamoto_rule.json', 'w'), ensure_ascii=False)
for o in out:
    a = sorted(o['mkt'], key=lambda k: -o['mkt'][k])[:3]; b = sorted(o['mine'], key=lambda k: -o['mine'][k])[:3]
    print(o['race_no'], 'R 市場', [(k, o['mkt'][k]) for k in a], '\n    補正', [(k, o['mine'][k], o['why'][k]) for k in b])
