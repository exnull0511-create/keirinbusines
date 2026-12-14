"""選手の「今日の戦力」：土台の力（ポテンシャル）× 調子 ＋ 展開の得意・苦手

考え方
  - 全レースの着順を日付順にたどり、選手ごとに2つの強さ（レーティング）を持つ。
      土台（RL）：ゆっくり動く。長い期間の実力。
      今の強さ（RS）：速く動く。直近のレースを重く見る。
      調子 ＝ RS −（土台から見込まれる今の強さ）。強い選手ほど RS が大きく振れるので、その分を差し引く
  - 今日のメンバーの中で、土台・調子・競走得点から1着の見込みを出し、3着内の見込みに直す。
    重みは 2025-01〜2026-03 で学習し、2026-04〜 の 15,648 レースで確かめた
    （土台＋調子＋得点の方が、得点だけ・土台だけより当たる。ただしオッズにはほぼ織り込まれている）。
  - 展開の得意・苦手：役割（先頭・番手・3番手・単騎）ごとに、自分のラインの先頭が主導権（B）を取ったとき／取れなかったときの
    3着内の実際と、オッズの見込みの比（2025年以降）。先頭の選手はこの差が次の期間にも続く（相関0.42）。番手はほぼ続かない（0.06）。

使い方
  python -m ai.power --data <dataブランチ> --date 2026-12-15     # assist/日付.json に power と tenkai を書き足す
  （普段は ai.assist の build_pairs から呼ばれる）

出力（assist/日付.json に追加）
  "power": {race_id: {車番: {"p1", "p3"（今日のメンバーでの1着・3着内の見込み）, "rl"（土台、1500が平均）,
                           "cond"（調子。±45で↑↓、±80で↑↑↓↓）, "mark"（↑↑↑→↓↓↓）, "rl_rk"（レース内の土台の順位）}}}
  "tenkai": {選手名: {役割: {"T": [実際3着内, 見込み, 回数], "F": [...]}}}   T＝ラインの先頭が主導権を取った、F＝取れなかった
"""
import argparse
import collections
import gzip
import itertools
import json
from datetime import date as Date
from pathlib import Path

KL, KS = 6.0, 32.0                      # 土台と今の強さの動く速さ
W_RL, W_COND, W_SC = 1.651, 0.792, 10.615   # 1着の見込みの重み（100点あたり。得点は100点あたり）
SLOPE = 2.43   # 今の強さは土台より振れ幅が大きい（全選手で RS−1500 ≒ 2.43×(RL−1500)）。その分を差し引いて調子にする


def _marks(c):
    return "↑↑" if c >= 80 else "↑" if c >= 45 else "↓↓" if c <= -80 else "↓" if c <= -45 else "→"   # 上下それぞれ約1割・約2割5分


def ratings(data, until):
    """until より前の全レースから、選手ごとの土台・今の強さ・走った数と、展開別の成績を作る"""
    data = Path(data)
    races = []
    for f in sorted((data / "races").glob("*/*.jsonl.gz")):
        if f.name[:10] >= until:
            continue
        for line in gzip.open(f, "rt", encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if "ガールズ" in r.get("race_type", "") or not r.get("result"):
                continue
            es = r.get("entries") or []
            fin = {y.get("car"): int(y["rank"]) for y in r["result"] if str(y.get("rank", "")).isdigit()}
            if len(es) < 5 or len(fin) < len(es) - 1:
                continue
            races.append((r["date"], r["race_id"], [(e["name"], fin.get(e["car"], 9)) for e in es], r))
    races.sort(key=lambda x: (x[0], x[1]))
    RL = collections.defaultdict(lambda: 1500.0)
    RS = collections.defaultdict(lambda: 1500.0)
    NR = collections.Counter()
    ten = collections.defaultdict(lambda: collections.defaultdict(lambda: {"T": [0, 0.0, 0], "F": [0, 0.0, 0]}))
    for dt, rid, es, r in races:
        m = len(es) - 1
        dl, ds = collections.Counter(), collections.Counter()
        for (na, fa), (nb, fb) in itertools.combinations(es, 2):
            if fa == fb:
                continue
            sa = 1.0 if fa < fb else 0.0
            for R, dd, K in ((RL, dl, KL), (RS, ds, KS)):
                ea = 1 / (1 + 10 ** ((R[nb] - R[na]) / 400))
                dd[na] += K * (sa - ea) / m
                dd[nb] -= K * (sa - ea) / m
        for k, v in dl.items():
            RL[k] += v
        for k, v in ds.items():
            RS[k] += v
        for n, _ in es:
            NR[n] += 1
        if dt < "2025-01-01":
            continue
        # 展開別：オッズから3着内の見込みを出し、主導権あり／なしで実際と比べる
        n = len(r["entries"])
        v = ((r.get("odds") or {}).get("3連単") or {}).get("v") or []
        if len(v) != n * (n - 1) * (n - 2):
            continue
        p3 = collections.Counter()
        s = 0.0
        for (a, b, c), o in zip(itertools.permutations(range(1, n + 1), 3), v):
            if o and o > 0:
                q = 1 / o
                s += q
                p3[a] += q
                p3[b] += q
                p3[c] += q
        if not s:
            continue
        sb = {y.get("car"): (y.get("sb") or "") for y in r["result"]}
        rk = {y.get("car"): y.get("rank") for y in r["result"]}
        name = {e["car"]: e["name"] for e in r["entries"]}
        for L in (r.get("line") or {}).get("lines") or []:
            got = "T" if "B" in sb.get(L[0], "") else "F"
            for j, c in enumerate(L):
                if c not in name:
                    continue
                role = "単騎" if len(L) == 1 else ["先頭", "番手", "3番手"][min(j, 2)]
                t = ten[name[c]][role][got]
                t[0] += str(rk.get(c)) in ("1", "2", "3")
                t[1] += p3[c] / s
                t[2] += 1
    return RL, RS, NR, ten


def race_power(entries, RL, RS, NR):
    """今日のメンバーでの1着・3着内の見込み（3着内は1着の見込みを順に当てはめて計算）"""
    import math
    sc = [e.get("score") or 0 for e in entries]
    msc = sum(sc) / len(sc)
    rl = {e["car"]: RL[e["name"]] if NR[e["name"]] else 1500.0 for e in entries}
    cd = {e["car"]: (RS[e["name"]] - 1500 - SLOPE * (RL[e["name"]] - 1500)) if NR[e["name"]] else 0.0 for e in entries}
    mrl = sum(rl.values()) / len(rl)
    u = {e["car"]: W_RL * (rl[e["car"]] - mrl) / 100 + W_COND * cd[e["car"]] / 100 + W_SC * ((e.get("score") or msc) - msc) / 100
         for e in entries}
    mx = max(u.values())
    w = {c: math.exp(x - mx) for c, x in u.items()}
    tot = sum(w.values())
    p1 = {c: x / tot for c, x in w.items()}
    p3 = collections.Counter()
    cars = list(p1)
    # 2着・3着は差が縮まりやすいので、1着の見込みを0.8乗してから当てはめる（そのままだと強い選手の3着内が出すぎる）
    q8 = {c: p1[c] ** 0.8 for c in cars}
    for a, b, c in itertools.permutations(cars, 3):
        pa = p1[a]
        pb = q8[b] / (sum(q8.values()) - q8[a])
        pc = q8[c] / (sum(q8.values()) - q8[a] - q8[b])
        q = pa * pb * pc
        p3[a] += q
        p3[b] += q
        p3[c] += q
    order = sorted(cars, key=lambda c: -rl[c])
    return {str(c): {"p1": round(p1[c], 4), "p3": round(p3[c], 4), "rl": round(rl[c]), "cond": round(cd[c]),
                     "mark": _marks(cd[c]) if NR[next(e["name"] for e in entries if e["car"] == c)] >= 20 else "—",
                     "rl_rk": order.index(c) + 1} for c in cars}


def build(data, d, todays):
    """今日のレースの戦力と、出走選手の展開別成績を返す"""
    RL, RS, NR, ten = ratings(data, d.isoformat())
    names = {e["name"] for r in todays for e in r.get("entries", [])}
    power = {r["race_id"]: race_power(r["entries"], RL, RS, NR) for r in todays if r.get("entries")}
    tk = {n: {role: {k: [v[0], round(v[1], 2), v[2]] for k, v in x.items()} for role, x in ten[n].items()} for n in names if n in ten}
    return power, tk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=".")
    ap.add_argument("--date", default=None)
    a = ap.parse_args()
    d = Date.fromisoformat(a.date) if a.date else Date.today()
    live = json.loads(gzip.open(Path(a.data) / "live" / f"{d}.json.gz", "rt", encoding="utf-8").read())
    power, tk = build(a.data, d, live["races"])
    p = Path(a.data) / "assist" / f"{d}.json"
    out = json.loads(p.read_text()) if p.exists() else {"date": d.isoformat()}
    out["power"], out["tenkai"] = power, tk
    p.write_text(json.dumps(out, ensure_ascii=False))
    print("戦力を保存", p, len(power), "レース", flush=True)


if __name__ == "__main__":
    main()
