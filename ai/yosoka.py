"""
予想家AI。Gemini に、レース前に分かる情報（出走表・ライン・戦法・コメント・短評・予想印・選手カルテ）を読ませ、
人間の予想家のように展開を考えて、各車の着順の確率と3連単の本命の目を出させる。オッズは見せない（市場と独立した見立てにする）。
  python -m ai.yosoka run --data DIR --since 2026-10-15 --until 2026-11-30 --limit 300 --workers 4 [--class S] [--shards 3 --shard 0]
  python -m ai.yosoka eval --data DIR      # 確定オッズと比べて、当たり方と回収率を出す（手元で）
読むもの: DIR/races/（出走表と結果）、DIR/video_karte/ と video_karte_compare/（そのレースの日より前の分だけ）
保存先: DIR/yosoka/YYYY-MM-s<系統>.jsonl.gz に1行1レース
  {"race_id", "date", "at", "model", "prompt_version", "result": {"scenario", "riders": [{"car", "p1", "p2", "p3"}], "tickets": [{"combo", "p"}], "confidence"},
   "usage", "error"}
  p1/p2/p3 = 1着・2着以内・3着以内の確率。tickets = 3連単で可能性が高い目と確率（上位10点ほど）。
済んだレースは飛ばすので、止まっても続きから再開できる。
"""
import argparse
import collections
import glob
import gzip
import itertools
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))
PROMPT_VERSION = "yosoka1"

SCHEMA = {
    "type": "object",
    "properties": {
        "scenario": {"type": "string"},
        "riders": {"type": "array", "items": {"type": "object", "properties": {
            "car": {"type": "integer"}, "p1": {"type": "number"}, "p2": {"type": "number"}, "p3": {"type": "number"}},
            "required": ["car", "p1", "p2", "p3"]}},
        "tickets": {"type": "array", "items": {"type": "object", "properties": {
            "combo": {"type": "string"}, "p": {"type": "number"}}, "required": ["combo", "p"]}},
        "confidence": {"type": "number"},
    },
    "required": ["scenario", "riders", "tickets", "confidence"],
}

ENTRY_KEYS = ["car", "name", "class", "pref", "age", "term", "style", "gear", "score", "S", "B", "nige", "makuri", "sashi", "mark_cnt",
              "n1", "n2", "n3", "nout", "win_rate", "quinella_rate", "trio_rate", "mark", "comment", "short_eval"]


def load_karte(data):
    """選手名 -> [(日付, 映像の記録)]（音声つきの新しい記録を優先）"""
    ver = lambda x: int(str(x.get("prompt_version", "karte1")).replace("karte", "") or 1)
    vids = {}
    for f in glob.glob(str(data / "video_karte" / "*.jsonl.gz")) + glob.glob(str(data / "video_karte_compare" / "*.jsonl.gz")):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            x = json.loads(l)
            if x.get("result") and (x.get("check") or {}).get("top3"):
                if x["race_id"] not in vids or ver(x) >= ver(vids[x["race_id"]]):
                    vids[x["race_id"]] = x
    return vids


def karte_lines(name, date, hist, k=6):
    """その日より前の映像の記録を、新しい順に最大k走、1行ずつ短く"""
    h = sorted([t for t in hist.get(name, []) if t[0] < date], key=lambda t: t[0], reverse=True)[:k]
    out = []
    for d, v, rank in h:
        bits = [d[5:], f"{v.get('role')}", f"{v.get('tactic')}"]
        if v.get("start_where") and v["start_where"] != "仕掛けず":
            bits.append(f"{v['start_where']}から")
        if v.get("follow"):
            bits.append(f"追走:{v['follow']}")
        if v.get("block"):
            bits.append(f"ブロック:{v['block']}")
        if v.get("blocked") and v["blocked"] != "されなかった":
            bits.append(f"横:{v['blocked']}")
        if v.get("nakawari") and v["nakawari"] != "しなかった":
            bits.append(f"中割り:{v['nakawari']}")
        bits.append(f"{rank}着")
        out.append(" ".join(map(str, bits)))
    return out


def build_prompt(r, hist):
    ent = [{k: e.get(k) for k in ENTRY_KEYS} for e in r["entries"]]
    ln = r.get("line") or {}
    kt = {e["name"]: karte_lines(e["name"], r["date"], hist) for e in r["entries"]}
    kt = {k: v for k, v in kt.items() if v}
    return f"""あなたは経験豊富な競輪の予想家です。次のレースを、レース前に分かる情報だけで予想してください。
場: {r['venue']}　{r.get('grade')}　{r.get('meet_name')}　{r.get('race_type')}　{r['race_no']}R
勝ち上がり条件: {r.get('advance_rule') or 'なし'}
並び（予想）: {json.dumps(ln.get('lines'), ensure_ascii=False)}　各車の戦法: {json.dumps(ln.get('tactics'), ensure_ascii=False)}
出走表（score=競走得点、S/B=スタート・バック回数、nige/makuri/sashi/mark_cnt=決まり手の回数、n1〜n3/nout=着順の回数、mark=新聞の予想印、comment=選手コメント、short_eval=短評）:
{json.dumps(ent, ensure_ascii=False)}
選手カルテ（直近のレース映像から。新しい順。立場 戦法 仕掛け位置 番手の追走・ブロック 横に来られた時 中割り 着順）:
{json.dumps(kt, ensure_ascii=False) if kt else 'なし'}

考え方：
- まず展開を組み立てる。誰が主導権を取りに行くか、どのラインが叩き合う・競るか、番手が仕事をするか、捲りが届くか、
  勝ち上がり条件や地元・同地区の連係で誰が無理をするか。崩れるならどう崩れるか（荒れる筋書き）も考える。
- 人気（予想印・得点）に引っ張られず、自分の読みで確率を付ける。
出力：
- scenario: 展開の読みを200字以内で。
- riders: 全車について p1（1着の確率）、p2（2着以内）、p3（3着以内）。p1の合計は1、p2の合計は2、p3の合計は3になるように。
- tickets: 3連単で起こりやすい目を10点、"1-2-3" の形で、それぞれの確率（その目ずばりの確率）つき。確率の高い順。
- confidence: この予想の自信（0〜1）。"""


def check_ok(res, n):
    try:
        cars = sorted(x["car"] for x in res["riders"])
        return cars == list(range(1, n + 1))
    except Exception:
        return False


def run(a):
    from collector.video import Gemini
    data = a.data
    vids = load_karte(data)
    races = {}
    for f in sorted(glob.glob(str(data / "races" / "*" / "*.jsonl.gz"))):
        d = Path(f).name[:10]
        if not (a.since <= d <= a.until) and not (d < a.since and d >= "2026-09-01"):
            continue
        for l in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(l)
            races[r["race_id"]] = r
    # 選手ごとの映像の記録（日付・記録・着順）
    hist = collections.defaultdict(list)
    for rid, x in vids.items():
        r = races.get(rid)
        if not r:
            continue
        ent = {e["car"]: e["name"] for e in r["entries"]}
        rk = {y["car"]: y["rank"] for y in r.get("result") or []}
        for v in x["result"]["riders"]:
            if v.get("car") in ent:
                hist[ent[v["car"]]].append((r["date"], v, rk.get(v["car"])))
    out_dir = data / "yosoka"
    out_dir.mkdir(parents=True, exist_ok=True)
    done = set()
    for f in out_dir.glob("*.jsonl.gz"):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            x = json.loads(l)
            if x.get("result") and x.get("prompt_version") == PROMPT_VERSION:
                done.add(x["race_id"])
    todo = [r for r in races.values() if a.since <= r["date"] <= a.until and r.get("entries") and r.get("result")
            and (not a.cls or any(str(e.get("class", "")).startswith(a.cls) for e in r["entries"]))
            and r["race_id"] not in done and int(r["race_id"]) % a.shards == a.shard]
    todo.sort(key=lambda r: r["race_id"], reverse=True)
    todo = todo[: a.limit]
    print("対象", len(todo), "レース（済み", len(done), "）", flush=True)
    gem = Gemini(os.environ["GEMINI_API_KEY"], a.model, a.interval)
    lock = threading.Lock()
    t0 = time.time()
    stat = collections.Counter()

    def one(r):
        if time.time() - t0 > a.minutes * 60:
            return
        res, usage, err = gem.ask(None, build_prompt(r, hist), SCHEMA)
        ok = res is not None and check_ok(res, len(r["entries"]))
        rec = {"race_id": r["race_id"], "date": r["date"], "at": datetime.now(JST).isoformat(timespec="seconds"), "model": a.model,
               "prompt_version": PROMPT_VERSION, "result": res if ok else None, "usage": usage, "error": None if ok else (err or "形式が合わない")}
        with lock:
            # 系統ごとに別のファイルにする（同時に data ブランチへ保存しても、ぶつからないように）
            with gzip.open(out_dir / f"{r['date'][:7]}-s{a.shard}.jsonl.gz", "at", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            stat["ok" if ok else "ng"] += 1
            stat["tok"] += usage.get("totalTokenCount", 0)
            n = stat["ok"] + stat["ng"]
            if n % 20 == 0:
                print(f"  {n}件 成功{stat['ok']} 失敗{stat['ng']} 平均{stat['tok'] // max(n, 1)}トークン {int(time.time() - t0)}秒", flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, todo))
    print("完了", dict(stat), flush=True)


def evaluate(a):
    """確定オッズと比べる。市場の確率 q、予想家の確率 p（各車の着順確率から作る3連単の確率）を比べ、
    当たりの目への確率の付け方（対数スコア）と、p×オッズが大きい目を買った時の回収率を出す。"""
    import numpy as np
    recs = {}
    for f in glob.glob(str(a.data / "yosoka" / "*.jsonl.gz")):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            x = json.loads(l)
            if x.get("result"):
                recs[x["race_id"]] = x
    rows = []
    for f in sorted(glob.glob(str(a.data / "races" / "*" / "*.jsonl.gz"))):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(l)
            if r["race_id"] not in recs:
                continue
            t = (r.get("odds") or {}).get("3連単")
            if not t or not r.get("result"):
                continue
            n = t["n"]
            perms = list(itertools.permutations(range(1, n + 1), 3))
            o = np.array([x or 0 for x in t["v"]], float)
            q = np.where(o > 0, 1 / np.where(o > 0, o, 1), 0); q /= q.sum()
            res = recs[r["race_id"]]["result"]
            P = {x["car"]: x for x in res["riders"]}
            p1 = np.array([max(P.get(c, {}).get("p1", 0), 1e-4) for c in range(1, n + 1)]); p1 /= p1.sum()
            p2 = np.array([max(P.get(c, {}).get("p2", 0) - P.get(c, {}).get("p1", 0), 1e-4) for c in range(1, n + 1)]); p2 /= p2.sum()
            p3 = np.array([max(P.get(c, {}).get("p3", 0) - P.get(c, {}).get("p2", 0), 1e-4) for c in range(1, n + 1)]); p3 /= p3.sum()
            # 各車の1着・2着・3着の確率から、3連単の確率を作る（ハービルの式を着順ごとの重みで）
            p = np.array([p1[a - 1] * p2[b - 1] / (1 - p2[a - 1]) * p3[c - 1] / max(1 - p3[a - 1] - p3[b - 1], 1e-3) for a, b, c in perms])
            p /= p.sum()
            tk = {x["combo"]: x["p"] for x in res.get("tickets", [])}
            # 予想家が挙げた10点の確率をそのまま使い、残りの確率を他の目に上の式の比率で配る版
            ix = {"-".join(map(str, pm)): i for i, pm in enumerate(perms)}
            pt = p.copy()
            named = [ix[c] for c in tk if c in ix]
            if named:
                rest = max(1 - sum(min(max(tk[c], 0), 1) for c in tk if c in ix), 0.05)
                mask = np.ones(len(p), bool); mask[named] = False
                pt[mask] = p[mask] / p[mask].sum() * rest
                for c in tk:
                    if c in ix:
                        pt[ix[c]] = max(tk[c], 1e-4)
                pt /= pt.sum()
            rk = {y["car"]: str(y["rank"]) for y in r["result"]}
            win = "-".join(str(next((c for c, x in rk.items() if x == s), 0)) for s in "123")
            wi = next((i for i, pm in enumerate(perms) if "-".join(map(str, pm)) == win), None)
            if wi is None:
                continue
            rows.append(dict(date=r["date"], q=q, p=p, pt=pt, o=o, wi=wi, perms=perms, tk=tk, win=win,
                             cls="S" if any(str(e.get("class", "")).startswith("S") for e in r["entries"]) else "A"))
    print("比べたレース", len(rows))
    if not rows:
        return
    # 前半（〜11/15）で混ぜ方を選び、後半（11/16〜）で確かめる
    for part, sel in (("前半 〜11/15", [x for x in rows if x["date"] < "2026-11-16"]), ("後半 11/16〜", [x for x in rows if x["date"] >= "2026-11-16"])):
        if not sel:
            continue
        L = lambda key, w=1.0: np.mean([np.log(max((x["q"] ** (1 - w) * x[key] ** w / (x["q"] ** (1 - w) * x[key] ** w).sum())[x["wi"]], 1e-6)) for x in sel])
        print(f"[{part}] {len(sel)}レース 市場 {L('p', 0):.3f} 予想家(着順確率) {L('p'):.3f} 予想家(10点の確率) {L('pt'):.3f} "
              + " ".join(f"混ぜる{w} {L('pt', w):.3f}" for w in (0.05, 0.1, 0.2)))
    ll = lambda key: np.mean([np.log(max(x[key][x["wi"]], 1e-6)) for x in rows])
    print(f"当たりの目への確率の付け方（対数、大きいほど良い） 市場 {ll('q'):.3f}  予想家 {ll('p'):.3f}")
    for w in (0.1, 0.2, 0.3, 0.5):
        for x in rows:
            m = x["q"] ** (1 - w) * x["p"] ** w
            x["m"] = m / m.sum()
        print(f"  混ぜる（予想家の重み{w}） {ll('m'):.3f}")
    print("予想家の本命10点に正解が入った割合", round(np.mean([x["win"] in x["tk"] for x in rows]), 3),
          "／市場の人気上位10点に入った割合", round(np.mean([x["wi"] in np.argsort(-x["q"])[:10] for x in rows]), 3))
    for w in (0.2, 0.3, 0.5, 1.0):
        for lo, hi, thr in ((10, 300, 1.1), (10, 300, 1.3), (50, 300, 1.2)):
            n = h = 0
            pay = 0.0
            for x in rows:
                m = x["q"] ** (1 - w) * x["p"] ** w
                m /= m.sum()
                ev = m * x["o"] * 0.75 / 0.75   # 期待値 = 確率 × オッズ
                sel = np.where((x["o"] >= lo) & (x["o"] < hi) & (ev >= thr))[0]
                n += len(sel)
                if x["wi"] in sel:
                    h += 1
                    pay += x["o"][x["wi"]]
            print(f"  重み{w} {lo}〜{hi}倍 期待値{thr}以上: {n}点 {h}的中 回収{pay / n * 100:.0f}%" if n else f"  重み{w} {lo}〜{hi}倍 期待値{thr}: なし")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("run")
    q.add_argument("--data", type=Path, required=True)
    q.add_argument("--since", default="2026-10-15")
    q.add_argument("--until", default="2026-11-30")
    q.add_argument("--class", dest="cls", default="S", help="S / A / 空（全部）")
    q.add_argument("--limit", type=int, default=300)
    q.add_argument("--workers", type=int, default=4)
    q.add_argument("--shards", type=int, default=1)
    q.add_argument("--shard", type=int, default=0)
    q.add_argument("--minutes", type=float, default=300)
    q.add_argument("--interval", type=float, default=0.5)
    q.add_argument("--model", default=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"))
    e = sub.add_parser("eval")
    e.add_argument("--data", type=Path, required=True)
    a = ap.parse_args(argv)
    run(a) if a.cmd == "run" else evaluate(a)


if __name__ == "__main__":
    main()
