"""人気の買い目が来なくなる形：その選手が先頭の線が人気だったのに来なかった過去のレースを、来なくなり方で4つに分けて数える。
予想アシスト（docs/assist.html の「人気の買い目が来なくなる形」）が読む。推奨ではなく、読みの材料。

考え方
  「荒れるかどうか」ではなく「人気の1・2着（先頭と番手）が、どういう流れになると来なくなるか」を、その選手の実例で見せる。
  対象は、線の取り分（3連単オッズから見た、その線から1着が出る見込み）が40%以上で、一番人気の1・2着がその線の先頭と番手だったレース（2024-01〜。ガールズ以外）。
    ① 先頭だけ1着、番手が2着に来ない          ② 別の線に主導権（最終バック先頭＝公式記録のB）を取られて、先頭も番手も勝てない
    ③ 番手だけ1着、先頭が2着に来ない          ④ 自分の線が主導権を取ったのに、先頭も番手も勝てない（捲られる・差される）
  検証（2026-12-31。約6.2万レース、うち来なかった3.7万）：
    選手ごとの癖は翌年も残る（2024〜25年に②が多かった上位2割の選手は 58%→翌年48%、下位2割は 16%→27%。①③④も同じ向き）。ただし平均に近づく。
    「外れるならどの形か」の見込み（画面の KATA_W。癖＋主導権の見込み）は、2025年で決めて2026年の11,868レースで確かめると見込みと実際がほぼ同じ（②を56%と見て53%）。
    映像の流れがあるのは2026年9月以降のS級だけ。それ以外は公式記録と短評。A級は短評の無い日が多い。

使い方
  普段は ai.power の build が、朝の予想アシスト用データを作るときに呼ぶ（その日より前のレースだけを使う）。
  python -m ai.kuzure --data DIR --date 2026-12-31     # すでにある assist/日付.json に足す（ほかの項目はそのまま）

出力（assist/日付.json の power[race_id][ラインの先頭の車番]["kz"]。2車以上のラインの先頭だけ）
  {"n": 対象のレース数, "ok": 人気の1・2着で決まった数, "t": [①, ②, ③, ④],
   "hn": [番手の短評があるレース数, そのうち離れた・切れた],  "n3": [3車以上で人気の1・2着が決まった数, そのうち3番手が3着],
   "b": {"n", "t3", "w"}   今日の番手の選手が、人気の線の番手だったレース数・3着内・③の数,
   "x": {別のラインの先頭（単騎も）の車番: [別の線で当たった数, そのうち相手が2着以内]},
   "r": {別のライン（2車以上）の先頭の車番: [人気の線を相手に主導権を取った数, 本人3着内, その番手3着内]},
   "ex": {"1"〜"4": [{"d" 日付, "v" 場, "no", "id", "c" レース名, "p" 3連単の倍率, "B" 主導権を取った選手,
                      "o": [[選手, 役割, 短評], …] 1〜3着, "h": [先頭の着, 短評], "b": [番手の選手, 着, 短評],
                      "vs": [今日の相手で一緒に走っていた選手], "f": 映像の流れがありそうなら1}]}}   形ごとに2つまで
"""
from __future__ import annotations

import argparse
import gzip
import itertools
import json
import re
from pathlib import Path

import numpy as np

MIN_W = 0.40            # 線の取り分がこれ以上なら「人気の線」
FLOW_SINCE = "2026-09-09"   # レースの流れ（flow/）がある最初の日
HANARE = re.compile("離|切れ|追えず|口空|千切")
_P = {}


def _perm(n):
    if n not in _P:
        a = np.array(list(itertools.permutations(range(1, n + 1), 3)))
        _P[n] = (a, a[:, 0], a[:, 0] * 10 + a[:, 1], {tuple(x): i for i, x in enumerate(a.tolist())})
    return _P[n]


def info(r):
    """1レースを読む。人気の線が無い・結果や主導権の記録が足りないレースは None"""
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
    B = next((y["car"] for y in r["result"] if "B" in (y.get("sb") or "")), None)
    h, m = X[:2]
    if set(f[:2]) == {h, m}:
        t = 0
    elif f[0] == h:
        t = 1
    elif f[0] == m:
        t = 3
    elif B is None:
        return None
    else:
        t = 4 if B in X else 2
    w = ix.get(tuple(f[:3]))
    return {"X": X, "L": L, "f": f, "B": B, "t": t, "p": v[w] if w is not None else None,
            "nm": {e["car"]: e["name"] for e in r["entries"]}, "rs": {y["car"]: y.get("reason") or "" for y in r["result"]}}


def role(x, c):
    if c in x["X"]:
        return ("先頭", "番手", "3番手")[min(x["X"].index(c), 2)]
    l = next(l for l in x["L"] if c in l)
    if len(l) == 1:
        return "単騎"
    return ("主導権の線の" if x["B"] in l else "別の線の") + ("先頭", "番手", "3番手")[min(l.index(c), 2)]


def _sei(n):
    return (n or "").split(" ")[0]


def _line_of(r, c):
    return next((l for l in (r.get("line") or {}).get("lines") or [] if c in l), None)


def view(ix, get, lines, ent, L):
    """今日のライン L が人気になったときに見せる記録"""
    head, sec = ent[L[0]], ent[L[1]]
    riv = {l[0]: ent[l[0]] for l in lines if l is not L and l[0] in ent}
    a = [(r, x) for r in ix.get(head, []) for x in [get(r)] if x and x["nm"][x["X"][0]] == head]
    t = [sum(x["t"] == k for _, x in a) for k in range(5)]
    cm = [x["rs"].get(x["X"][1], "") for _, x in a]
    n3 = [x for _, x in a if x["t"] == 0 and len(x["X"]) > 2]
    b = [x for r in ix.get(sec, []) for x in [get(r)] if x and x["nm"][x["X"][1]] == sec]
    ex = {}
    for k in (1, 2, 3, 4):
        c = []
        for r, x in a:
            if x["t"] != k:
                continue
            h, m = x["X"][:2]
            pos = lambda c: x["f"].index(c) + 1 if c in x["f"] else 0
            names = set(x["nm"].values())
            c.append({"d": r["date"], "v": r.get("venue"), "no": r.get("race_no"), "id": r["race_id"], "c": r.get("race_type") or "", "p": x["p"],
                      "B": _sei(x["nm"].get(x["B"])), "o": [[_sei(x["nm"][q]), role(x, q), x["rs"].get(q, "")] for q in x["f"][:3]],
                      "h": [pos(h), x["rs"].get(h, "")], "b": [_sei(x["nm"][m]), pos(m), x["rs"].get(m, "")],
                      "vs": [_sei(n) for n in riv.values() if n in names], "f": int("S級" in (r.get("race_type") or "") and r["date"] >= FLOW_SINCE)})
        # 今日の相手と走ったレース、映像の流れがあるレース、新しいレースの順に2つ
        c.sort(key=lambda e: (bool(e["vs"]), e["f"], e["d"]), reverse=True)
        if c:
            ex[str(k)] = c[:2]
    meet, lead = {}, {}
    ids = {r["race_id"]: r for r in ix.get(head, [])}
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
                if not x or x["nm"].get(x["B"]) != name or x["B"] in x["X"]:
                    continue
                l = _line_of(r, x["B"])
                z[0] += 1
                z[1] += x["B"] in x["f"][:3]
                z[2] += len(l) > 1 and l[1] in x["f"][:3]
            if z[0]:
                lead[str(c)] = z
    return {"n": len(a), "ok": t[0], "t": t[1:], "hn": [sum(bool(c) for c in cm), sum(bool(HANARE.search(c)) for c in cm)],
            "n3": [len(n3), sum(x["X"][2] == x["f"][2] for x in n3)],
            "b": {"n": len(b), "t3": sum(x["X"][1] in x["f"][:3] for x in b), "w": sum(x["t"] == 3 for x in b)}, "x": meet, "r": lead, "ex": ex}


def build(ix, todays):
    """ix: 選手名 → その選手が走った過去のレース（その日より前だけ・古い順）。→ {race_id: {先頭の車番: 記録}}"""
    cache, out = {}, {}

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
                out.setdefault(r["race_id"], {})[str(L[0])] = view(ix, get, lines, ent, L)
            except Exception as e:   # 1つの失敗で全体を止めない
                print(f"! 来なくなる形の作成に失敗 {r['race_id']} {L} {type(e).__name__} {e}", flush=True)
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
                J["power"][rid][c]["kz"] = v
                n += 1
    p.write_text(json.dumps(J, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(a.date, "来なくなる形", len(K), "レース", n, "本のライン", flush=True)


if __name__ == "__main__":
    main()
