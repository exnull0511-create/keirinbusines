"""人気の買い目が来なくなる原因：その選手が先頭の線が「同じ売れ方」をした過去のレースを、逃げたか・何が原因で来なかったかで分けて数える。
予想アシスト（docs/assist.html の「逃げる線と、人気が来なくなる原因」）が読む。推奨ではなく、読みの材料。

考え方（2026-12-31、Shotaさんの整理）
  どの線が逃げるか → 売れている目は逃げる線の目か → 同じ選手が同じ売れ方をした過去のレースで、来なかった原因は何か。
  対象は、線の取り分（3連単オッズから見た、その線から1着が出る見込み）が40%以上で、一番人気の1・2着がその線の先頭と番手だったレース（2024-01〜。ガールズ以外）。
  売れ方     一番人気の1・2着が 先頭→番手なら「前から」(0)、番手→先頭なら「番手から」(1)
  逃げた線   残り1周を先頭で通った線（カマシも含む）。公式記録のB（最終バック先頭）の選手が捲っていなければ、その線。
             Bの先頭選手が捲っていたら、短評で逃げたと読める線が1本だけならその線、それ以外は「分からない」（全体の約1割）。番手捲りは前の選手が逃げたとみなす。
             映像の隊列があるS級の602レースでは、分かると判定した551レースの95%で一致。短評から「逃げた・捲った」を読むのは、決まり手と98〜99%一致。
  原因（1〜10）
     1 逃げ切ったが番手が2着を外す   2 番手が差して、逃げた前が沈む   3 別の線に捲られる        4 逃げたが直線で別の線に差される   5 自分の線の3番手以下が1着
     6 逃げずに前だけ届く             7 逃げずに番手だけ届く           8 逃げた線の先頭に残られる  9 逃げた線の番手・3番手に行かれる  10 第三の線・単騎に行かれる
  検証は docs/tenkai_method.md の「逃げた線と、来なくなる原因」。原因の一番手が当たるのは約3割で、目を機械的に買っても回収は100%に届かない。

使い方
  普段は ai.power の build が、朝の予想アシスト用データを作るときに呼ぶ（その日より前のレースだけを使う）。
  python -m ai.kuzure --data DIR --date 2026-12-31     # すでにある assist/日付.json に足す（ほかの項目はそのまま）

出力（assist/日付.json の power[race_id][ラインの先頭の車番]["ks"]。2車以上のラインの先頭だけ）
  {"s": [前から, 番手から]  それぞれ（1走も無ければ null）
        {"n": 対象のレース数, "r": [逃げた数, そのうち人気の1・2着で決まった数], "o": [逃げなかった数, 同], "c": [原因1〜10の数],
         "w": {原因: [[短評から分かった理由, 数], …]},   "m": {原因: 先頭か番手に短評があったレース数},
         "ex": {原因: [{"d" 日付, "v" 場, "no", "id", "c" レース名, "p" 3連単の倍率, "R" 逃げた線の先頭（分からなければ null）,
                        "o": [[選手, 役割, 短評], …] 1〜3着, "h": [先頭の着, 短評], "b": [番手の選手, 着, 短評],
                        "vs": [今日の相手で一緒に走っていた選手], "f": 映像の流れがありそうなら1}]}},   原因ごとに2つまで
   "b": [今日の番手の選手が人気の線の番手で、前が1着だった数, そのうち2着を外した数, 外したときの短評の数, そのうち離れた・切れた],
   "bs": [人気の線の番手で、その線が逃げたとき [走, 人気の2人で決着, 番手が1着], 逃げなかったとき [同]],
   "bp": 番手の力（人気の線でなくても、2車以上の線の番手だった全レース）[[数, できた数, 市場の見込み%] × 3]
         前が1着のとき2着に続いた／前と1・2着のとき差して1着／前が3着以下のとき2着以内,
   "e": [先頭が人気の線の先頭だった数, 来た数−市場の見込みの合計, 番手が人気の線の番手だった数, 同],
   "x": {別のラインの先頭（単騎も）の車番: [別の線で当たった数, そのうち相手が2着以内]},
   "r": {別のライン（2車以上）の先頭の車番: [人気の線を相手に逃げた数, 本人3着内, その番手3着内]}}
"""
from __future__ import annotations

import argparse
import gzip
import itertools
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np

MIN_W = 0.40            # 線の取り分がこれ以上なら「人気の線」
FLOW_SINCE = "2026-09-09"   # レースの流れ（flow/）がある最初の日
HANARE = re.compile("離|切れ|追えず|口空|千切")
NIGE = re.compile("先行|逃|突張|突っ張|カマ|叩き|赤板|打鐘|鐘|HS|駆け|ロング")
MAKURI = re.compile("捲(?!ら|れ逃|られ)")
# 短評から読む細かい理由（上から順に最初に当てはまるもの）。先頭の選手・番手の選手で別
WHY_H = [("捲られた・被された", "捲られ|被|飲ま"), ("突っ張られた・叩けなかった", "突っ?張られ|叩けず|叩ず|叩かれ|叩れ|合され|合わされ|カマされ|出られ"),
         ("捲りが不発・張られた", "不発|張られ|捲れず|進まず|併され|阻まれ|届かず|振られ|切れず"),
         ("位置が悪い・仕掛け遅れ", "後方|置かれ|詰ま|包まれ|逸し|後手|動けず|[5-9]番手"), ("末を欠いた", "末欠|末を|失速|粘れず|残れず|保たず|一杯|後退|つぶれ")]
WHY_B = [("番手が離れた", "離|切れ(?!て|替)|追えず|口空|千切|遅れ|外し"), ("番手を競られた・阻まれた", "競|奪|捌|飛び?付かれ|絡|降|割|入られ|阻まれ|掬われ|飲まれ"),
         ("落車・接触", "落車|接触"), ("前が不発・仕掛け遅れ", "不発|共倒|目標.*(捲|叩|後手|動|全然)|前.*(遅|後手|追込策)|一緒"), ("番手が前に届かず", "前だけ届|前は届|前は1着|前残|伸びず|一杯|差せ")]
_P = {}


def _perm(n):
    if n not in _P:
        a = np.array(list(itertools.permutations(range(1, n + 1), 3)))
        _P[n] = (a, a[:, 0], a[:, 0] * 10 + a[:, 1], {tuple(x): i for i, x in enumerate(a.tolist())})
    return _P[n]


def how(t):
    """短評から、逃げたか捲ったか"""
    return "捲" if MAKURI.search(t) else "逃" if NIGE.search(t) else ""


def ran(L, res):
    """(逃げた線, 最終バック先頭の線)。分からなければ None"""
    B = [y for y in res if "B" in (y.get("sb") or "")]
    if len(B) != 1:
        return None, None
    b = B[0]
    l = next(l for l in L if b["car"] in l)
    k = b.get("kimarite")
    if not (k == "捲" or k != "逃" and how(b.get("reason") or "") == "捲") or b["car"] != l[0]:
        return l, l
    by = {y["car"]: y.get("reason") or "" for y in res}
    w = [m for m in L if m is not l and how(by.get(m[0], "")) == "逃"]
    return (w[0] if len(w) == 1 else None), l


def cause(X, L, f, res):
    """(来なかった原因 0〜10。0は人気の1・2着で決まった, 人気の線は逃げたか True/False/None, 逃げた線)。記録が足りなければ None"""
    h, m = X[:2]
    a, l = ran(L, res)
    r = h in a if a is not None else False if l is not None and h in l else None
    if set(f[:2]) == {h, m}:
        return 0, r, a
    if l is None:
        return None
    w = f[0]
    if w in X[2:]:
        c = 5
    elif w == h:
        c = 1 if r else 6
    elif w == m:
        c = 2 if r else 7
    elif r is None:            # 別の線が捲って先頭に替わり、誰が逃げたか分からない
        c = 3
    elif r:
        c = 3 if next(y.get("kimarite") for y in res if y["car"] == w) == "捲" else 4
    else:
        riv = [x for x in L if x is not X]
        z = a if a is not None else riv[0] if len(riv) == 1 else []   # 自分の線が捲って届かなかったレース
        c = 8 if z and w == z[0] else 9 if w in z else 10
    return c, r, a


def info(r):
    """1レースを読む。人気の線が無い・結果や逃げの記録が足りないレースは None"""
    L = [x for x in ((r.get("line") or {}).get("lines") or []) if x]
    o = (r.get("odds") or {}).get("3連単") or {}
    v, n = o.get("v") or [], o.get("n") or 0
    if not 5 <= n <= 9 or len(v) != n * (n - 1) * (n - 2) or sorted(c for x in L for c in x) != list(range(1, n + 1)):
        return None
    _, first, pair, ix = _perm(n)
    q = np.array([1 / x if x and x > 0 else 0.0 for x in v])
    s = q.sum()
    if not s:
        return None
    a, b = divmod(int(np.bincount(pair, q).argmax()), 10)
    X = next((x for x in L if len(x) > 1 and {a, b} == set(x[:2])), None)
    if not X or np.bincount(first, q, n + 1)[X].sum() / s < MIN_W:
        return None
    f = [y["car"] for y in sorted((y for y in r["result"] if str(y.get("rank")).isdigit()), key=lambda y: int(y["rank"]))]
    if len(f) < 3:
        return None
    k = cause(X, L, f, r["result"])
    if k is None:
        return None
    w = ix.get(tuple(f[:3]))
    return {"X": X, "L": L, "f": f, "c": k[0], "ran": k[1], "Z": k[2], "s": int(a != X[0]), "e": (k[0] == 0) - float(np.bincount(pair, q, 100)[[X[0] * 10 + X[1], X[1] * 10 + X[0]]].sum() / s), "p": v[w] if w is not None else None,
            "nm": {e["car"]: e["name"] for e in r["entries"]}, "rs": {y["car"]: y.get("reason") or "" for y in r["result"]}}


def role(x, c):
    l = next(l for l in x["L"] if c in l)
    if len(l) == 1:
        return "単騎" + ("で逃げ" if l is x["Z"] else "")
    p = ("先頭", "番手", "3番手")[min(l.index(c), 2)]
    if l is x["X"]:
        return p
    return ("逃げた線の" if l is x["Z"] else "別の線の") + p


def _odds2(r):
    """3連単オッズから見た (1着の見込み {車番}, 1・2着の見込み {1着×10+2着})。オッズが足りなければ None"""
    o = (r.get("odds") or {}).get("3連単") or {}
    v, n = o.get("v") or [], o.get("n") or 0
    if not 5 <= n <= 9 or len(v) != n * (n - 1) * (n - 2):
        return None
    _, first, pair, _ = _perm(n)
    q = np.array([1 / x if x and x > 0 else 0.0 for x in v])
    s = q.sum()
    return (np.bincount(first, q, n + 1) / s, np.bincount(pair, q, 100) / s) if s else None


def ban_obs(r):
    """1レースの各ライン（2車以上）の番手の出来事 {番手の車番: [(力の番号, できたか, 市場の見込み), …]}。人気の線でなくても数える
    0 前が1着のとき2着に続いたか   1 前と番手で1・2着のとき差して1着か   2 前が3着以下のとき2着以内に来たか"""
    z = _odds2(r)
    if not z:
        return {}
    p1, p2 = z
    n = len(p1) - 1
    rk = {y["car"]: int(y["rank"]) for y in r["result"] if str(y.get("rank")).isdigit()}
    out = {}
    for l in (r.get("line") or {}).get("lines") or []:
        if len(l) < 2 or max(l[:2]) > n:
            continue
        h, b = l[:2]
        rh, rb, hb, bh = rk.get(h, 9), rk.get(b, 9), p2[h * 10 + b], p2[b * 10 + h]
        a = out.setdefault(b, [])
        if rh == 1 and p1[h] > 0.02:
            a.append((0, rb == 2, hb / p1[h]))
        if {rh, rb} == {1, 2} and hb + bh > 0.005:
            a.append((1, rb == 1, bh / (hb + bh)))
        if rh > 2:
            t = p1[h] + sum(p2[c * 10 + h] for c in range(1, n + 1))
            if t < 0.98:
                a.append((2, rb <= 2, (p1[b] - bh + sum(p2[c * 10 + b] for c in range(1, n + 1) if c != h)) / (1 - t)))
    return out


def _sei(n):
    return (n or "").split(" ")[0]


def _line_of(r, c):
    return next((l for l in (r.get("line") or {}).get("lines") or [] if c in l), None)


def _why(t, W):
    return next((k for k, p in W if re.search(p, t)), None) if t else None


def _one(r, x, riv):
    """実際にあったレース1つ"""
    h, m = x["X"][:2]
    pos = lambda c: x["f"].index(c) + 1 if c in x["f"] else 0
    names = set(x["nm"].values())
    return {"d": r["date"], "v": r.get("venue"), "no": r.get("race_no"), "id": r["race_id"], "c": r.get("race_type") or "", "p": x["p"],
            "R": _sei(x["nm"].get(x["Z"][0])) if x["Z"] else None, "o": [[_sei(x["nm"][q]), role(x, q), x["rs"].get(q, "")] for q in x["f"][:3]],
            "h": [pos(h), x["rs"].get(h, "")], "b": [_sei(x["nm"][m]), pos(m), x["rs"].get(m, "")],
            "vs": [_sei(n) for n in riv.values() if n in names], "f": int("S級" in (r.get("race_type") or "") and r["date"] >= FLOW_SINCE)}


def _sell(a, riv):
    """同じ売れ方をしたレース a をまとめる"""
    if not a:
        return None
    c, w, m, ex = Counter(x["c"] for _, x in a), {}, Counter(), {}
    for r, x in a:
        k = x["c"]
        if not k:
            continue
        h, b = (x["rs"].get(q, "") for q in x["X"][:2])
        m[k] += bool(h or b)
        # 前が1着なら番手の理由、番手が1着なら前の理由。どちらも負けたら前の理由（無ければ番手）
        y = _why(b, WHY_B) if k in (1, 6) else _why(h, WHY_H) or (_why(b, WHY_B) if k not in (2, 7) else None)
        if y:
            w.setdefault(k, Counter())[y] += 1
        ex.setdefault(k, []).append(_one(r, x, riv))
    for v in ex.values():   # 今日の相手と走ったレース、映像の流れがあるレース、短評のあるレース、新しいレースの順に2つ
        v.sort(key=lambda e: (bool(e["vs"]), e["f"], bool(e["h"][1] or e["b"][2]), e["d"]), reverse=True)
    side = lambda t: [sum(x["ran"] is t for _, x in a), sum(x["ran"] is t and x["c"] == 0 for _, x in a)]
    return {"n": len(a), "r": side(True), "o": side(False), "c": [c[k] for k in range(1, 11)], "w": {str(k): v.most_common(3) for k, v in w.items()},
            "m": {str(k): v for k, v in m.items() if v}, "ex": {str(k): v[:2] for k, v in ex.items()}}


def view(ix, get, lines, ent, L, ban):
    """今日のライン L が人気になったときに見せる記録"""
    head, sec = ent[L[0]], ent[L[1]]
    riv = {l[0]: ent[l[0]] for l in lines if l is not L and l[0] in ent}
    a = [(r, x) for r in ix.get(head, []) for x in [get(r)] if x and x["nm"][x["X"][0]] == head]
    sb = [x for r in ix.get(sec, []) for x in [get(r)] if x and x["nm"][x["X"][1]] == sec]
    b = [x for x in sb if x["f"][0] == x["X"][0]]
    bm = [x["rs"].get(x["X"][1], "") for x in b if x["c"]]
    bp = [[0, 0, 0.0] for _ in range(3)]
    for r in ix.get(sec, []):
        c = next((e["car"] for e in r["entries"] if e["name"] == sec), None)
        for k, hit, p in ban(r).get(c, []):
            bp[k][0] += 1
            bp[k][1] += int(hit)
            bp[k][2] += float(p)
    side = lambda t: [sum(x["ran"] is t for x in sb), sum(x["ran"] is t and x["c"] == 0 for x in sb), sum(x["ran"] is t and x["f"][0] == x["X"][1] for x in sb)]
    meet, lead = {}, {}
    ids = {r["race_id"] for r in ix.get(head, [])}
    for c, name in riv.items():
        n = top = 0
        for r in ix.get(name, []):
            if r["race_id"] not in ids:
                continue
            cr = {e["name"]: e["car"] for e in r["entries"]}
            l = _line_of(r, cr[name])
            if not l or cr[head] in l:
                continue
            n += 1
            top += any(y.get("car") == cr[name] and str(y.get("rank")) in ("1", "2") for y in r["result"])
        if n:
            meet[str(c)] = [n, top]
        if len(next(l for l in lines if l[0] == c)) > 1:
            z = [0, 0, 0]
            for r in ix.get(name, []):
                x = get(r)
                if not x or not x["Z"] or x["Z"] is x["X"] or x["nm"].get(x["Z"][0]) != name:
                    continue
                z[0] += 1
                z[1] += x["Z"][0] in x["f"][:3]
                z[2] += len(x["Z"]) > 1 and x["Z"][1] in x["f"][:3]
            if z[0]:
                lead[str(c)] = z
    return {"s": [_sell([q for q in a if q[1]["s"] == k], riv) for k in (0, 1)],
            "b": [len(b), sum(bool(x["c"]) for x in b), sum(bool(t) for t in bm), sum(bool(HANARE.search(t)) for t in bm)], "x": meet, "r": lead,
            "bs": [side(True), side(False)], "bp": [[n, k, round(100 * e / n)] if n else [0, 0, 0] for n, k, e in bp],
            "e": [len(a), round(sum(x["e"] for _, x in a), 2), len(sb), round(sum(x["e"] for x in sb), 2)]}


def build(ix, todays):
    """ix: 選手名 → その選手が走った過去のレース（その日より前だけ・古い順）。→ {race_id: {先頭の車番: 記録}}"""
    cache, bans, out = {}, {}, {}

    def ban(r):
        k = r["race_id"]
        if k not in bans:
            try:
                bans[k] = ban_obs(r)
            except Exception:   # 記録の欠けたレースは使わない
                bans[k] = {}
        return bans[k]

    def get(r):
        k = r["race_id"]
        if k not in cache:
            try:
                cache[k] = info(r)
            except Exception:   # 記録の欠けたレースは使わない
                cache[k] = None
        return cache[k]

    for r in todays:
        lines = [l for l in r.get("lines") or (r.get("line") or {}).get("lines") or [] if l]
        ent = {e["car"]: e["name"] for e in r.get("entries") or []}
        if len(lines) < 2 or "ガールズ" in (r.get("race_type") or ""):
            continue
        for L in lines:
            if len(L) < 2 or any(c not in ent for c in L):
                continue
            try:
                out.setdefault(r["race_id"], {})[str(L[0])] = view(ix, get, lines, ent, L, ban)
            except Exception as e:   # 1つの失敗で全体を止めない
                print(f"! 来なくなる原因の作成に失敗 {r['race_id']} {L} {type(e).__name__} {e}", flush=True)
    return out


def index(data, until, names):
    """until より前のレースから、names の選手が出たものだけを 選手名 → レース（古い順）にする"""
    rs = []
    for f in sorted((Path(data) / "races").glob("*/*.jsonl.gz")):
        if f.name[:10] >= until:
            continue
        for line in gzip.open(f, "rt", encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("result") and "ガールズ" not in (r.get("race_type") or "") and any(e["name"] in names for e in r.get("entries") or []):
                rs.append(r)
    ix = {}
    for r in sorted(rs, key=lambda x: (x["date"], x["race_id"])):
        for e in r["entries"]:
            if e["name"] in names:
                ix.setdefault(e["name"], []).append(r)
    return ix


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--date", required=True)
    a = ap.parse_args(argv)
    p = a.data / "assist" / f"{a.date}.json"
    J = json.loads(p.read_text(encoding="utf-8"))
    todays = json.loads(gzip.open(a.data / "live" / f"{a.date}.json.gz", "rt", encoding="utf-8").read())["races"]
    K = build(index(a.data, a.date, {e["name"] for r in todays for e in r.get("entries") or []}), todays)
    n = 0
    for rid, x in K.items():
        for c, v in x.items():
            if c in (J.get("power") or {}).get(rid, {}):
                J["power"][rid][c].pop("kz", None)   # 前の形（4つの形）はやめた
                J["power"][rid][c]["ks"] = v
                n += 1
    p.write_text(json.dumps(J, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(a.date, "来なくなる原因", len(K), "レース", n, "本のライン", flush=True)


if __name__ == "__main__":
    main()
