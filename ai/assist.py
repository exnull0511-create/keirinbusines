"""
予想アシスト用のデータ作り（予想アシストのページ docs/assist.html が読む）。
1. オッズの動き（moves_for）：オッズ監視が保存するたびに live/moves.json を作る。
   {"updated_at", "races": {race_id: {"base_at", "base_min", "now_at", "now_min",
      "riders": [{"car", "p0", "p1"}]（1着の見込み：最初に見た時点 / 今）,
      "up": [{"combo", "o0", "o1"}]（買われている目：オッズが下がった）, "down": [...]（見放された目：オッズが上がった）,
      "n", "v"（今の3連単オッズ全部。予想アシストの買い目の採点に使う）}}}
   10〜300倍の目だけ。オッズは3連単、車番の順列順（itertools.permutations）。
2. 連係・対戦の実績（build_pairs）：当日の出走表と、2024-01 以降の過去のレースから assist/YYYY-MM-DD.json を作る。
   {"date", "races": {race_id: {
      "pairs": [{"a", "b", "n", "onetwo", "both3", "b_ahead", "a_win", "chigire", "vid"}],   ライン内で前後に並ぶ2人（a が前）。過去に同じ並びで走った回数と結果
      "h2h": {車番: [{"vs", "n", "w", "l"}]}}}}                                                  同じレースを走った相手との先着・後着
   オッズ監視が朝に出走表を保存したあと作る（背景で動く）。
  手元で試す: python -m ai.assist pairs --data DIR --date 2026-12-03
"""
import argparse
import collections
import gzip
import itertools
import json
from datetime import date as Date
from pathlib import Path

import numpy as np

_PERM = {}


def perms(n):
    if n not in _PERM:
        _PERM[n] = list(itertools.permutations(range(1, n + 1), 3))
    return _PERM[n]


def win_probs(n, v):
    o = np.asarray(v, float)
    q = np.where(o > 0, 1 / np.where(o > 0, o, 1), 0)
    q = q / q.sum() if q.sum() else q
    w = np.zeros(n + 1)
    for (a, _, _), x in zip(perms(n), q):
        w[a] += x
    return w


def moves_for(n, base, now, k=5):
    """base / now = (時刻, 締切まで何分, オッズ配列)。1着の見込みの変化と、動いた目の上位"""
    if len(base[2]) != len(perms(n)) or len(now[2]) != len(perms(n)):
        return None
    w0, w1 = win_probs(n, base[2]), win_probs(n, now[2])
    rows = []
    for p, a, b in zip(perms(n), base[2], now[2]):
        if a and b and a > 0 and b > 0 and 10 <= b < 300:
            rows.append(("-".join(map(str, p)), a, b, b / a))
    up = sorted([r for r in rows if r[3] <= 0.85], key=lambda r: r[3])[:k]
    down = sorted([r for r in rows if r[3] >= 1.25], key=lambda r: -r[3])[:k]
    f = lambda r: {"combo": r[0], "o0": round(r[1], 1), "o1": round(r[2], 1)}
    return {"base_at": base[0], "base_min": round(base[1], 1), "now_at": now[0], "now_min": round(now[1], 1),
            "riders": [{"car": c, "p0": round(float(w0[c]), 3), "p1": round(float(w1[c]), 3)} for c in range(1, n + 1)],
            "up": [f(r) for r in up], "down": [f(r) for r in down]}


def _rank(x):
    try:
        return int(x)
    except Exception:
        return 99


def build_pairs(data, d, todays):
    """当日の各レースについて、ライン内で前後に並ぶ2人の過去の連係と、同じレースの相手との対戦成績"""
    data = Path(data)
    names = {e["name"] for r in todays for e in r.get("entries", [])}
    # 過去のレースを軽く読む（必要な項目だけ）
    pair = collections.defaultdict(list)    # (前, 後) -> [(前の着, 後の着, race_id, 後の選手の車番)]
    seen = collections.defaultdict(dict)    # 選手 -> {race_id: 着}
    for f in sorted((data / "races").glob("*/*.jsonl.gz")):
        if f.name[:10] >= d.isoformat():
            continue
        for line in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(line)
            if not r.get("result"):
                continue
            ent = {e["car"]: e["name"] for e in r.get("entries", [])}
            if not names & set(ent.values()):
                continue
            rk = {y["car"]: _rank(y.get("rank")) for y in r["result"]}
            for c, nm in ent.items():
                if nm in names:
                    seen[nm][r["race_id"]] = rk.get(c, 99)
            for l in (r.get("line") or {}).get("lines") or []:
                for a, b in zip(l, l[1:]):
                    na, nb = ent.get(a), ent.get(b)
                    if na in names and nb in names:
                        pair[(na, nb)].append((rk.get(a, 99), rk.get(b, 99), r["race_id"], b))
    # 映像の記録で、後ろの選手が番手（2番目）として千切れたか
    vid = {}
    for f in list((data / "video_karte").glob("*.jsonl.gz")) + list((data / "video_karte_compare").glob("*.jsonl.gz")):
        for line in gzip.open(f, "rt", encoding="utf-8"):
            x = json.loads(line)
            if x.get("result"):
                vid[x["race_id"]] = {v.get("car"): v for v in x["result"].get("riders", [])}
    out = {}
    for r in todays:
        ent = {e["car"]: e["name"] for e in r.get("entries", [])}
        pairs = []
        for l in (r.get("line") or {}).get("lines") or []:
            for a, b in zip(l, l[1:]):
                h = pair.get((ent.get(a), ent.get(b)), [])
                # 過去の同じ並びで、後ろの選手が映像で「千切れた」と記録された回数（映像を分析したレースの中で）
                vv = [vid[x[2]].get(x[3]) for x in h if x[2] in vid and vid[x[2]].get(x[3])]
                ch, nv = sum(v.get("follow") == "千切れた" for v in vv), len(vv)
                pairs.append({"a": a, "b": b, "n": len(h),
                              "onetwo": sum({x[0], x[1]} == {1, 2} for x in h),
                              "both3": sum(x[0] <= 3 and x[1] <= 3 for x in h),
                              "a_win": sum(x[0] == 1 for x in h),
                              "b_ahead": sum(x[1] < x[0] for x in h), "chigire": ch, "vid": nv})
        h2h = {}
        for c, nm in ent.items():
            rows = []
            for c2, nm2 in ent.items():
                if c2 == c:
                    continue
                common = set(seen.get(nm, {})) & set(seen.get(nm2, {}))
                if not common:
                    continue
                w = sum(seen[nm][rid] < seen[nm2][rid] for rid in common)
                rows.append({"vs": c2, "n": len(common), "w": w, "l": len(common) - w})
            if rows:
                h2h[c] = sorted(rows, key=lambda x: -x["n"])
        out[r["race_id"]] = {"pairs": pairs, "h2h": h2h}
    p = data / "assist" / f"{d.isoformat()}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"date": d.isoformat(), "races": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return p


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("pairs")
    q.add_argument("--data", type=Path, required=True)
    q.add_argument("--date", required=True)
    a = ap.parse_args(argv)
    d = Date.fromisoformat(a.date)
    live = json.loads(gzip.open(a.data / "live" / f"{a.date}.json.gz", "rt", encoding="utf-8").read())
    todays = [{**r, "line": {"lines": r.get("lines"), "tactics": r.get("tactics")}} for r in live["races"]]
    print(build_pairs(a.data, d, todays))


if __name__ == "__main__":
    main()
