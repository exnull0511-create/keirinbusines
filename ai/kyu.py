"""急落 × 来やすい展開 × 人気の2人以外 の記録（記録だけ。推奨ではない。Shotaさんの案、2027-01-01 から）

ねらい
  締切前に急落した目は、それだけでは得にならない（もうオッズに入っている）。「過去に見込みより来ていた展開」の目が急落したときだけ
  見込みより多く来るのかを、条件を固定して、これからのレースで確かめる。条件の根拠と過去の数字は docs/tenkai_method.md の最後の節。

条件（2027-01-01 に固定。途中で変えない。変えるときは別の名前で新しく始める）
  レース … 男子5〜9車、2つ以上の線。買う時点で一番売れている1・2着の組が、同じ線の先頭と番手（順番は問わない）
  急     … 締切10分前ごろ（8.5〜12.5分前の最初の記録）より、買う時点のオッズが2割以上下がった目（0.8倍以下）
  展     … 売れ方のパターン（ai/tenkai_stats.py の pattern）ごとに、1着と2着の立場の組で、2024-01〜2026-11-18 の確定オッズの
           (実際+30)÷(市場の見込み+30) が1.05以上だった160通り。立場＝売れている線の順位（1〜3。3は3位以下）＋先・番・三（3番手以降）、単＝単騎。
           「=」は同じ線、「/」は別の線（例「2先/1先」＝2番目に売れている線の先頭が1着、一番売れている線の先頭が2着）
  人気以外 … 人気の線の先頭と番手の2人で1・2着になる目は除く
  オッズ … 買う時点で10〜300倍
  買う時点 … b1＝締切1分前ごろ（0.3〜2分前の最後の記録。本命）、b3＝締切3分前ごろ（3〜5.5分前の最後の記録。手で買える時間として）
  比較用 … 急だが展でない目（同じレース・同じオッズの範囲）。これより良くなければ、展開を重ねた意味が無い

LINE の通知（2027-01-01 に Shotaさんの依頼で追加）
  監視（collector/watch.py）が、締切4.1〜2.5分前の最初の記録で live() を呼び、条件に合う目があれば LINE に1レース1通送る
  （過去41日では b3 の記録と同じ目になる）。送る範囲は odds-watch.yml の KYU_LINE（S＝S級だけ / all＝全部 / off＝送らない）。
  送っても送らなくても、判定した目は paper_stack/line/YYYY-MM-DD.jsonl に締切前に残し、予想アシスト（docs/assist.html の loadKyu）が全部の級の分を出す：{"race_id", "label", "cls", "at", "min", "t", "line"（送る対象か）, "sent"（送れたか）}

使い方
  python -m ai.kyu types --data data   # 展の一覧を作る（1回だけ。期間が決まっているので、作り直しても同じになる）
  毎朝の記録は ai/stack.py の中で作る（python -m ai.stack --data data）

保存先（data ブランチ）
  paper_stack/kyu_types.json     {"from", "to", "min", "races", "types": ["一強・5〜10倍 2先=2番", ...]}。中身が変わったら記録を止める（TYPES_SHA で照合）
  paper_stack/YYYY-MM-DD.jsonl   "kind": "kyu" の行（急落した目があったレースだけ）
     {"race_id", "date", "venue", "race_no", "cls", "fav"（人気の先頭と番手）, "pat"（売れ方）, "min0"（10分前ごろの時点）,
      "b1" / "b3": {"min"（締切何分前）, "s"（オッズの逆数の合計。1÷オッズ÷s が市場の見込み）, "t": [[目, 買う時点のオッズ, 10分前ごろのオッズ], ...],
                    "c": 比較用の目（同じ形）, "win"（当たった目。無ければ null）, "cwin"（比較用の当たり）}, "pay": {目: 払戻（倍）}}
  paper_stack/summary.json の "kyu"   {"start", "real"（2027-01-01 から）/"past"（それより前。条件を決めるのに使った日を含む）:
     {"days", "b1", "b1_50"（50〜300倍だけ）, "b1_S"（S級だけ）, "b1_ctl"（比較用）, "b3": {"races", "pts", "hits", "exp"（市場の見込みの合計）,
      "even"（均等払戻の回収%。どの目が当たっても払戻が同じになるように買う）, "lo", "hi"（evenの偶然の幅）, "flat"（同額の回収%）}, "list": [新しい当たり10本]}}
"""
import argparse
import collections
import glob
import gzip
import hashlib
import json
import sys
from itertools import permutations
from multiprocessing import Pool
from pathlib import Path

from ai.tenkai_stats import pattern

START = "2027-01-01"                    # この日から条件を固定して記録
T_FROM, T_TO, T_MIN, T_K = "2024-01-01", "2026-11-18", 1.05, 30
TYPES_SHA = "87223e22fa66d0d2"   # 展の一覧の照合用
DROP, LO, HI = 0.8, 10, 300
WIN = {"b1": (0.3, 2.0), "b3": (3.0, 5.5)}
PERMS = {n: list(permutations(range(1, n + 1), 3)) for n in range(5, 10)}


def roles(lines, v, n):
    """オッズから、選手ごとの立場と売れ方のパターン → ({車番: 立場}, パターン)。使えなければ None"""
    inv = [1 / x if x and x > 0 else 0 for x in v]
    s = sum(inv)
    if s <= 0:
        return None
    lid = {c: i for i, l in enumerate(lines) for c in l}
    W = [0.0] * len(lines)
    for k, q in zip(PERMS[n], inv):
        W[lid[k[0]]] += q / s
    rank = {i: min(j + 1, 3) for j, i in enumerate(sorted(range(len(lines)), key=lambda i: -W[i]))}
    ro = {c: "単" if len(l) == 1 else f"{rank[i]}{'先番三'[min(j, 2)]}" for i, l in enumerate(lines) for j, c in enumerate(l)}
    return ro, pattern(W, min(x for x in v if x and x > 0))


def race_lines(r):
    """並び。全員そろっていなければ None"""
    L = [l for l in ((r.get("line") or {}).get("lines") or []) if l]
    n = len(r.get("entries") or [])
    return L if n in PERMS and sorted(c for l in L for c in l) == list(range(1, n + 1)) else None


def is_girls(r):
    t = r.get("race_type") or ""
    return "ガールズ" in t or "L級" in t


def _count(f):
    """1日分：{(パターン, 型): [実際, 市場の見込み]} と、使ったレース数"""
    E, n0 = collections.defaultdict(lambda: [0, 0.0]), 0
    for line in gzip.open(f, "rt", encoding="utf-8"):
        r = json.loads(line)
        o = (r.get("odds") or {}).get("3連単") or {}
        v, n, L = o.get("v"), o.get("n"), race_lines(r)
        if is_girls(r) or not v or not L or n not in PERMS or len(v) != len(PERMS[n]) or n != len(r["entries"]):
            continue
        res = sorted((y for y in r.get("result") or [] if str(y.get("rank")).isdigit()), key=lambda y: int(y["rank"]))[:3]
        g = roles(L, v, n)
        if len(res) < 3 or not g:
            continue
        ro, pt = g
        lid = {c: i for i, l in enumerate(L) for c in l}
        ty = lambda a, b: ro[a] + ("=" if lid[a] == lid[b] else "/") + ro[b]
        inv = [1 / x if x and x > 0 else 0 for x in v]
        s = sum(inv)
        for k, q in zip(PERMS[n], inv):
            E[(pt, ty(k[0], k[1]))][1] += q / s
        E[(pt, ty(res[0]["car"], res[1]["car"]))][0] += 1
        n0 += 1
    return dict(E), n0


def sha(types):
    return hashlib.sha256("\n".join(sorted(types)).encode()).hexdigest()[:16]


def make_types(data):
    fs = [f for f in sorted(glob.glob(str(Path(data) / "races" / "*" / "*.jsonl.gz"))) if T_FROM <= Path(f).name[:10] <= T_TO]
    T, n = collections.defaultdict(lambda: [0, 0.0]), 0
    with Pool() as p:
        for E, k in p.imap(_count, fs, chunksize=8):
            n += k
            for key, (a, b) in E.items():
                T[key][0] += a
                T[key][1] += b
    ty = sorted(f"{p} {t}" for (p, t), (h, e) in T.items() if (h + T_K) / (e + T_K) >= T_MIN)
    out = Path(data) / "paper_stack" / "kyu_types.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"from": T_FROM, "to": T_TO, "min": T_MIN, "races": n, "types": ty}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"来やすい展開の一覧 {len(ty)}通り（{n}レースから） 照合用 {sha(ty)} → {out}", flush=True)


def load_types(data):
    """展の一覧。無い・中身が変わっているときは None（条件が変わったまま記録しないため）"""
    try:
        ty = json.loads((Path(data) / "paper_stack" / "kyu_types.json").read_text(encoding="utf-8"))["types"]
    except (OSError, ValueError, KeyError) as e:
        print(f"! 急落の記録：展開の一覧 paper_stack/kyu_types.json を読めないので記録しない（{e}）", flush=True)
        return None
    if sha(ty) != TYPES_SHA:
        print(f"! 急落の記録：展開の一覧の中身が固定したものと違うので記録しない（{sha(ty)}）", flush=True)
        return None
    return set(ty)


def snapshots(f, n):
    """監視が記録した時系列 → [(締切まで何分, 3連単オッズ)]（古い順）"""
    pts = []
    for line in gzip.open(f, "rt", encoding="utf-8"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("v") and len(d["v"]) == len(PERMS[n]) and d.get("min_to_close") is not None:
            pts.append((d["min_to_close"], d["v"]))
    return pts


def early_of(pts):
    """10分前ごろ（8.5〜12.5分前の最初の記録）"""
    return max((p for p in pts if 8.5 <= p[0] <= 12.5), key=lambda p: p[0], default=None)


def cls_of(r):
    rt = r.get("race_type") or ""
    return "S" if "S級" in rt else "C" if "チャレンジ" in rt else "A"


def pick(L, n, early, buy, types):
    """条件に合う目を選ぶ（記録と LINE の通知で同じものを使う）。early・buy は3連単オッズの配列。
    → (人気の先頭と番手, 売れ方, オッズの逆数の合計, 展の目, 比較用の目)。目は [目, 買う時点のオッズ, 10分前ごろのオッズ]。対象外のレースは None"""
    g = roles(L, buy, n)
    if not g:
        return None
    ro, pt = g
    lid = {c: i for i, l in enumerate(L) for c in l}
    pr, s = collections.Counter(), 0.0
    rows = []
    for k, o, o0 in zip(PERMS[n], buy, early):
        if o and o > 0:
            pr[k[:2]] += 1 / o
            if o0 and o0 > 0:   # どちらの時点でも買えた目だけで見込みを数える
                s += 1 / o
                rows.append((k, o, o0))
    top = pr.most_common(1)[0][0]
    X = next((l for l in L if len(l) > 1 and set(top) == set(l[:2])), None)
    if not X:
        return None   # 人気の2人が同じ線の先頭と番手でない
    t, c = [], []
    for k, o, o0 in rows:
        if LO <= o <= HI and o / o0 <= DROP and set(k[:2]) != set(X[:2]):
            ty = f"{pt} {ro[k[0]]}{'=' if lid[k[0]] == lid[k[1]] else '/'}{ro[k[1]]}"
            (t if ty in types else c).append(["-".join(map(str, k)), o, o0])
    return X[:2], pt, s, t, c


def live(r, f, types):
    """締切前の判定（LINE の通知用）：監視の最後の記録を「買う時点」として、条件に合う目 → [[目, 今のオッズ, 10分前ごろのオッズ], ...]（無ければ空）"""
    L = race_lines(r)
    if is_girls(r) or not L or len(L) < 2:
        return []
    n = len(r["entries"])
    pts = snapshots(f, n)
    early = early_of(pts)
    g = pick(L, n, early[1], pts[-1][1], types) if early and pts[-1] is not early else None
    return sorted(g[3], key=lambda x: x[1]) if g else []


def message(label, close, mins, t):
    """LINE の文面"""
    od = lambda o: f"{o:.0f}" if o >= 100 else f"{o:g}"
    rows = [f"{k}　{od(o)}倍（10分前 {od(o0)}倍）" for k, o, o0 in t[:15]]
    if len(t) > 15:
        rows.append(f"ほか{len(t) - 15}点")
    return "\n".join([f"{label} 締切{close}（あと{mins:.0f}分）", "急落×来やすい展開 3連単", *rows, "※記録中の条件です。勝てるとは確かめられていません"])


def row(r, f, types):
    """1レース分の記録。急落した目が無ければ None"""
    L = race_lines(r)
    if is_girls(r) or not L or len(L) < 2:
        return None
    n = len(r["entries"])
    pay = {str(p.get("combo")).replace("=", "-"): p["payout"] / 100 for p in r.get("refund") or [] if p.get("bet") == "3連単" and p.get("payout")}
    if not pay:
        return None
    pts = snapshots(f, n)
    early = early_of(pts)
    if not early:
        return None
    out = {"kind": "kyu", "race_id": r["race_id"], "date": r["date"], "venue": r.get("venue"), "race_no": r.get("race_no"),
           "cls": cls_of(r), "min0": early[0], "pay": pay}
    any_ = False
    for key, (a, b) in WIN.items():
        buy = min((p for p in pts if a <= p[0] <= b), key=lambda p: p[0], default=None)
        g = pick(L, n, early[1], buy[1], types) if buy else None
        if not g:
            continue
        fav, pt, s, t, c = g
        if t or c:
            any_ = True
            hit = lambda m: next((x[0] for x in m if x[0] in pay), None)
            out.update(fav=fav, pat=pt)
            out[key] = {"min": buy[0], "s": round(s, 5), "t": t, "c": c, "win": hit(t), "cwin": hit(c)}
    return out if any_ else None


def _stat(rows, key, which="t", lo=LO, cls=None):
    import numpy as np
    M = []
    for x in rows:
        b = x.get(key)
        t = [q for q in (b or {}).get(which) or [] if q[1] >= lo]
        if t and (cls is None or x["cls"] == cls):
            M.append((len(t), sum(x["pay"].get(k, 0) for k, _, _ in t), sum(1 / o for _, o, _ in t), sum(x["pay"].get(k, 0) / o for k, o, _ in t),
                      any(k in x["pay"] for k, _, _ in t), sum(1 / o for _, o, _ in t) / b["s"]))
    s = {"races": len(M), "pts": sum(m[0] for m in M), "hits": sum(m[4] for m in M), "exp": round(sum(m[5] for m in M), 1),
         "even": None, "lo": None, "hi": None, "flat": None}
    if M:
        z = np.array(M, float)
        s["even"], s["flat"] = round(100 * z[:, 3].sum() / z[:, 2].sum()), round(100 * z[:, 1].sum() / z[:, 0].sum())
        if s["hits"] >= 5:   # 当たりが少ないうちは幅も当てにならないので出さない
            i = np.random.default_rng(0).integers(0, len(z), (2000, len(z)))
            s["lo"], s["hi"] = (int(round(100 * q)) for q in np.quantile(z[i, 3].sum(1) / z[i, 2].sum(1), [.025, .975]))
    return s


def summary(rows, days):
    """days: オッズの記録がある日（結果が出た日）"""
    out = {"start": START}
    for nm, ok in (("real", lambda d: d >= START), ("past", lambda d: d < START)):
        R = [x for x in rows if x.get("kind") == "kyu" and ok(x["date"])]
        H = [{"date": x["date"], "venue": x["venue"], "race_no": x["race_no"], "k": x["b1"]["win"], "pay": x["pay"][x["b1"]["win"]]}
             for x in R if (x.get("b1") or {}).get("win")]
        out[nm] = {"days": sum(ok(d) for d in days), "b1": _stat(R, "b1"), "b1_50": _stat(R, "b1", lo=50), "b1_S": _stat(R, "b1", cls="S"),
                   "b1_ctl": _stat(R, "b1", "c"), "b3": _stat(R, "b3"), "list": sorted(H, key=lambda h: h["date"], reverse=True)[:10]}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["types"])
    ap.add_argument("--data", default="data")
    a = ap.parse_args()
    make_types(a.data)
    sys.exit(0)
