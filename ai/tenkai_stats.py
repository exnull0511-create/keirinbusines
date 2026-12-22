"""
売れ方のパターンごとの「市場が見ている展開」の実績。予想アシスト（docs/assist.html）の「市場が見ている展開」の各行に出す。
  python -m ai.tenkai_stats --data DIR
毎朝の収集（collect-daily）のあとに作り直す（全期間で2〜3分）。

分け方（予想アシストの marketTenkai と同じ計算）
  売れ方のパターン … 1番売れているラインの1着の取り分 W1 と2番目 W2 で
      独占（W1≥75%）／一強（60〜75%）／二強（W1<60%・W2≥30%）／混戦（それ以外）
    × 1番人気のオッズ 5倍未満／5〜10倍／10倍以上（例「混戦・10倍以上」）
  展開 … 1着の選手の立場と、そのラインの売れ方の順位（1〜3。3は3位以下）
      LB 先頭が押し切り・番手が2着 / LX 先頭が1着・2着は別ライン / BL 番手が差す・先頭が2着 / BX 番手が1着・2着は別ライン
      T3 3番手以降が1着 / TK 単騎が1着（ラインの順位は付けない）
    キーは「順位＋型」（例 "2LB" ＝ 2番目に売れているラインの先頭が押し切り・番手が2着）か "TK"。
オッズは確定オッズ（締切前に見るオッズとは少し違う）。ガールズは除く。
保存先: DIR/assist/tenkai_stats.json
  {"updated_at", "from", "to", "lo", "hi"（買い目のオッズの範囲 30〜399倍）,
   "patterns": {パターン: {"races", "groups": {キー: {"n"（その展開に目があったレース数）, "q"（市場の見込みの平均%）,
        "occ"（実際にその展開で決まった%）, "pts"（30〜399倍の目の点数）, "ppr"（1レースあたりの点数）, "hits"（的中したレース数）,
        "hit"（的中率%＝その展開の30〜399倍を全部買って当たったレースの割合）, "roi"（回収率%）}}}}}
"""
import argparse
import collections
import glob
import gzip
import json
from datetime import datetime, timedelta, timezone
from itertools import permutations
from pathlib import Path

JST = timezone(timedelta(hours=9))
LO, HI = 30, 400   # 30倍以上・400倍未満（予想アシストの表示と同じ 30〜399倍）


def pattern(W, fav):
    """売れ方のパターン名。W: ラインごとの1着の取り分（合計1）、fav: 1番人気のオッズ"""
    ws = sorted(W, reverse=True) + [0]
    kind = "独占" if ws[0] >= 0.75 else "一強" if ws[0] >= 0.6 else "二強" if ws[1] >= 0.3 else "混戦"
    band = "5倍未満" if fav < 5 else "5〜10倍" if fav < 10 else "10倍以上"
    return f"{kind}・{band}"


def race_groups(r):
    """1レース分：(パターン, {キー: [市場の見込み, 30〜399倍の点数, 的中なら払戻（倍）]}, 決まった展開のキー)。使えなければ None"""
    o = ((r.get("odds") or {}).get("3連単") or {})
    v, n = o.get("v"), o.get("n")
    lines = [l for l in ((r.get("line") or {}).get("lines") or []) if l]
    if not v or not n or sum(len(l) for l in lines) != n:
        return None
    lid, pos, sz = {}, {}, {}
    for i, l in enumerate(lines):
        for j, c in enumerate(l):
            lid[c], pos[c], sz[c] = i, j, len(l)
    if len(lid) != n:
        return None
    inv = [1 / x if x and x > 0 else 0 for x in v]
    S = sum(inv)
    if S <= 0:
        return None
    combos = list(permutations(range(1, n + 1), 3))
    W = [0.0] * len(lines)
    for (a, b, c), q in zip(combos, inv):
        W[lid[a]] += q / S
    order = sorted(range(len(lines)), key=lambda i: -W[i])
    rank = {li: min(k + 1, 3) for k, li in enumerate(order)}
    res = sorted([x for x in r.get("result") or [] if str(x.get("rank", "")).isdigit()], key=lambda x: int(x["rank"]))
    top = tuple(x["car"] for x in res[:3]) if len(res) >= 3 else None
    G = {}
    won = None
    for (a, b, c), q, x in zip(combos, inv, v):
        same = lid[a] == lid[b]
        t = ("TK" if sz[a] == 1 else "T3" if pos[a] >= 2 else
             ("LB" if same and pos[b] == 1 else "LX") if pos[a] == 0 else ("BL" if same and pos[b] == 0 else "BX"))
        k = "TK" if t == "TK" else f"{rank[lid[a]]}{t}"
        g = G.setdefault(k, [0.0, 0, 0.0])
        g[0] += q / S
        hit = top == (a, b, c)
        if hit:
            won = k
        if x and LO <= x < HI:
            g[1] += 1
            if hit:
                g[2] += x
    fav = min(x for x in v if x and x > 0)
    return pattern(W, fav), G, won


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    a = ap.parse_args(argv)
    agg = collections.defaultdict(lambda: {"races": 0, "groups": collections.defaultdict(lambda: [0, 0.0, 0, 0, 0, 0.0])})
    days = []
    for f in sorted(glob.glob(str(a.data / "races" / "*" / "*.jsonl.gz"))):
        days.append(Path(f).name[:10])
        try:
            for l in gzip.open(f, "rt", encoding="utf-8"):
                r = json.loads(l)
                if str(r.get("race_type", "")).startswith("ガール"):
                    continue
                x = race_groups(r)
                if not x or x[2] is None:
                    continue
                pat, G, won = x
                P = agg[pat]
                P["races"] += 1
                for k, (q, pts, pay) in G.items():
                    s = P["groups"][k]
                    s[0] += 1; s[1] += q; s[2] += int(k == won); s[3] += pts; s[4] += int(pay > 0); s[5] += pay
        except Exception as e:
            print("  ! 読み込み失敗", f, e, flush=True)
    out = {"updated_at": datetime.now(JST).isoformat(timespec="minutes"), "from": days[0] if days else None,
           "to": days[-1] if days else None, "lo": LO, "hi": HI, "patterns": {}}
    for pat, P in sorted(agg.items()):
        gs = {}
        for k, (n, q, occ, pts, hits, pay) in P["groups"].items():
            gs[k] = {"n": n, "q": round(q / n * 100, 1), "occ": round(occ / n * 100, 1), "pts": pts, "hits": hits,
                     "ppr": round(pts / n, 1), "hit": round(hits / n * 100, 1), "roi": round(pay / pts * 100) if pts else None}
        out["patterns"][pat] = {"races": P["races"], "groups": gs}
        print(pat, P["races"], "レース", flush=True)
    (a.data / "assist").mkdir(parents=True, exist_ok=True)
    (a.data / "assist" / "tenkai_stats.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
