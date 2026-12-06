"""
展開予想AI。Gemini に、レース前に分かる情報に加えて、スタート（S力・Sを取る見込み）・並び予想（ラインのS力順）・
選手カルテ（映像：戦法・仕掛け・番手の仕事・横・中割り・伸び・余力・飛びつき）・調子・先頭のときの戦法を渡し、
残り1周半からの隊列の変化を想像して展開を3〜4通り出させ、それぞれの起こりやすさとフォーメーションを組ませる。
最後に「当たりやすさと配当のバランスが一番良い展開」を選んで、買い目（12点まで）を決めさせる。オッズは見せない（期待値は考えない）。
  python -m ai.tenkai run --data DIR --since 2026-10-15 --until 2026-12-05 --limit 400 --workers 6 [--shards 3 --shard 0]
  python -m ai.tenkai eval --data DIR     # 確定オッズで的中率・回収率を出し、同じ点数を人気順に買った場合と比べる（手元で）
対象：映像分析をしたS級のレースで、出走選手の多く（5人以上）にそのレースより前の映像の記録があるもの。
レース前の情報だけを使う（カルテ・調子はそのレースの日より前の分、S力は 2025-06〜2026-09 のレースから）。
保存先: DIR/tenkai/YYYY-MM-s<系統>.jsonl.gz（1行1レース: race_id, date, prompt_version, result, usage, error）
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

from ai.karte import form, form_history, SEN_TYPE, JIRIKI

JST = timezone(timedelta(hours=9))
PROMPT_VERSION = "tenkai1"
ENTRY_KEYS = ["car", "name", "class", "pref", "age", "term", "style", "gear", "score", "S", "B", "nige", "makuri", "sashi", "mark_cnt",
              "n1", "n2", "n3", "nout", "mark", "comment", "short_eval"]
FORM = {"type": "object", "properties": {"first": {"type": "array", "items": {"type": "integer"}},
                                         "second": {"type": "array", "items": {"type": "integer"}},
                                         "third": {"type": "array", "items": {"type": "integer"}}},
        "required": ["first", "second", "third"]}
SCHEMA = {
    "type": "object",
    "properties": {
        "scenarios": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "prob": {"type": "number"}, "story": {"type": "string"},
            "formation": FORM}, "required": ["name", "prob", "story", "formation"]}},
        "chosen": {"type": "integer"},
        "reason": {"type": "string"},
        "buy": FORM,
    },
    "required": ["scenarios", "chosen", "reason", "buy"],
}


def load_races(data, since="2025-06-01"):
    races = {}
    for f in sorted(glob.glob(str(data / "races" / "*" / "*.jsonl.gz"))):
        if Path(f).name[:10] < since:
            continue
        for l in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(l)
            races[r["race_id"]] = r
    return races


def start_model(races, until="2026-10-01"):
    """S力：車番・頭数・型ごとの平均と、選手ごとの「実際のS ÷ 見込み」（until より前のレースだけ）"""
    base = collections.defaultdict(lambda: [0, 0])
    rows = []
    for r in races.values():
        if r["date"] >= until or not r.get("result"):
            continue
        sb = {y["car"]: y.get("sb") or "" for y in r["result"]}
        if sum("S" in v for v in sb.values()) != 1:
            continue
        cls = "S" if any(str(e.get("class", "")).startswith("S") for e in r["entries"]) else "A"
        n = len(r["entries"])
        for e in r["entries"]:
            k = (cls, n, e["car"], e.get("style"))
            got = "S" in sb.get(e["car"], "")
            base[k][0] += 1
            base[k][1] += got
            rows.append((e["name"], k, got))
    rate = {k: (v[1] + 0.5) / (v[0] + 1) for k, v in base.items()}
    rd = collections.defaultdict(lambda: [0, 0.0])
    for nm, k, got in rows:
        rd[nm][0] += got
        rd[nm][1] += rate[k]
    ratio = {nm: (o[0] + 1) / (o[1] + 1) for nm, o in rd.items()}
    return rate, ratio


def video_hist(data, races):
    ver = lambda x: int(str(x.get("prompt_version", "karte1")).replace("karte", "") or 1)
    vids = {}
    for f in glob.glob(str(data / "video_karte" / "*.jsonl.gz")) + glob.glob(str(data / "video_karte_compare" / "*.jsonl.gz")):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            x = json.loads(l)
            if x.get("result") and (x.get("check") or {}).get("top3"):
                if x["race_id"] not in vids or ver(x) >= ver(vids[x["race_id"]]):
                    vids[x["race_id"]] = x
    hist = collections.defaultdict(list)
    for rid, x in vids.items():
        r = races.get(rid)
        if not r:
            continue
        ent = {e["car"]: e["name"] for e in r["entries"]}
        rk = {y["car"]: y.get("rank") for y in r.get("result") or []}
        lap = {y["car"]: y.get("last_lap") for y in r.get("result") or [] if isinstance(y.get("last_lap"), (int, float))}
        L = (r.get("line") or {}).get("lines") or []
        sb = {y["car"]: y.get("sb") or "" for y in r.get("result") or []}
        for v in x["result"]["riders"]:
            c = v.get("car")
            if c in ent:
                line = next((l for l in L if c in l), [c])
                hist[ent[c]].append({"date": r["date"], "v": v, "rank": rk.get(c),
                                     "lap_rk": 1 + sum(t < lap[c] for t in lap.values()) if c in lap else None,
                                     "lead": line[0] == c, "mae": any("S" in sb.get(m, "") for m in line), "size": len(line), "groups": len(L)})
    return vids, hist


def rider_block(name, date, hist, fh, ratio):
    h = sorted([t for t in hist.get(name, []) if t["date"] < date], key=lambda t: t["date"], reverse=True)
    runs = []
    for t in h[:6]:
        v = t["v"]
        bits = [t["date"][5:], f"{v.get('role')}", f"{v.get('tactic')}"]
        if v.get("start_where") and v["start_where"] != "仕掛けず":
            bits.append(f"{v['start_where']}から（前から{v.get('start_pos')}番手）")
        for k, lab in (("follow", "追走"), ("block", "ブロック"), ("blocked", "横"), ("nakawari", "中割り"), ("tobi", "飛びつき"),
                       ("nobi", "伸び"), ("reserve", "余力")):
            if v.get(k) and v[k] not in ("されなかった", "しなかった"):
                bits.append(f"{lab}:{v[k]}")
        bits.append(f"{t['rank']}着")
        if t.get("lap_rk"):
            bits.append(f"上り{t['lap_rk']}位")
        runs.append(" ".join(map(str, bits)))
    lead = [t for t in h if t["lead"]]
    mae = [t for t in lead if t["mae"]]
    lead_txt = (f"先頭{len(lead)}走：前受け{len(mae)}回（突っ張り{sum(t['v'].get('tactic') == '先行' for t in mae)}）、"
                f"それ以外 " + "・".join(f"{k}{v}" for k, v in collections.Counter(t["v"].get("tactic") for t in lead if not t["mae"]).most_common())) if lead else ""
    fbefore = [x for x in fh.get(name, []) if x["date"] < date]
    rec = [t["v"] for t in h]
    fm = form(fbefore, rec)
    return {"映像の記録（新しい順）": runs, "先頭のときの戦法": lead_txt,
            "調子": f"{fm['mark']}（{'、'.join(fm['why'])}）" if fm.get("score") is not None else "記録が少ない",
            "S力": round(ratio.get(name, 1.0), 2)}


def build_prompt(r, hist, fh, rate, ratio):
    ent = [{k: e.get(k) for k in ENTRY_KEYS} for e in r["entries"]]
    ln = r.get("line") or {}
    L = ln.get("lines") or [[e["car"]] for e in r["entries"]]
    cls = "S" if any(str(e.get("class", "")).startswith("S") for e in r["entries"]) else "A"
    n = len(r["entries"])
    sp = {e["car"]: rate.get((cls, n, e["car"], e.get("style")), 1 / n) * ratio.get(e["name"], 1.0) for e in r["entries"]}
    S = sum(sp.values()) or 1
    sp = {c: v / S for c, v in sp.items()}
    order = sorted(L, key=lambda l: -sum(sp.get(c, 0) for c in l))
    narabi = " / ".join(f"{'-'.join(map(str, l))}（S見込み{round(sum(sp.get(c, 0) for c in l) * 100)}%）" for l in order)
    kt = {f"{e['car']} {e['name']}": rider_block(e["name"], r["date"], hist, fh, ratio) for e in r["entries"]}
    return f"""あなたは経験豊富な競輪の予想家です。次のレースの展開を読み、買い目（3連単フォーメーション）を組んでください。
場: {r['venue']}　{r.get('grade')}　{r.get('meet_name')}　{r.get('race_type')}　{r['race_no']}R　{n}車
並び（予想のライン）: {json.dumps(L, ensure_ascii=False)}　記者予想の戦法: {json.dumps(ln.get('tactics'), ensure_ascii=False)}
並び予想（スタートを取る力の順。1つ目が前受けしやすい。過去の検証で前受けラインの的中は約6割）: {narabi}
各車のSを取る見込み: {json.dumps({c: round(v * 100) for c, v in sp.items()})}（%）
出走表（score=競走得点、S/B=スタート・バック回数、nige/makuri/sashi/mark_cnt=決まり手の回数、n1〜n3/nout=着順の回数、mark=新聞の予想印、comment=コメント、short_eval=短評）:
{json.dumps(ent, ensure_ascii=False)}
選手カルテ（レース映像の分析。立場 戦法 仕掛け位置 番手の追走・ブロック 横に来られた時 中割り 飛びつき 伸び 余力 着順 上り順位、
先頭のときの戦法、調子、S力＝スタートを取る力が平均の何倍か）:
{json.dumps(kt, ensure_ascii=False)}

考え方：
1. 初手の並び（前受け・中団・後方）を決める。
2. 赤板〜打鐘で誰が押さえに来るか、前受けが突っ張るか引くか、どのラインが主導権を取るかを考える。
3. 残り1周半からの隊列の変化（誰がどこから仕掛け、番手は仕事をするか、捲りは届くか、中割りや飛びつきはあるか）を、
   各選手の残り脚（余力）と伸びを基準に想像し、ゴール前の着順を考える。
4. こうした展開を3〜4通り出す（本線の展開と、崩れる・荒れる展開を含める）。それぞれ起こりやすさ（prob、合計1）、
   展開の説明（story、150字以内、隊列の変化が分かるように）、その展開で狙うフォーメーション（1着・2着・3着の車番の候補）を付ける。
5. 当たりやすさと配当のバランス（人気の選手だけで決まる展開は配当が安い。予想印を人気の目安にしてよい）が一番良い展開を1つ選び（chosen は0始まりの番号）、
   理由を書き、買い目のフォーメーション（buy）を決める。buy は12点以内（1着×2着×3着の組み合わせで、同じ車番の重なりを除いた点数）。"""


def n_points(f):
    return sum(1 for a in f["first"] for b in f["second"] for c in f["third"] if len({a, b, c}) == 3)


def combos(f):
    return {f"{a}-{b}-{c}" for a in f["first"] for b in f["second"] for c in f["third"] if len({a, b, c}) == 3}


def run(a):
    from collector.video import Gemini
    races = load_races(a.data)
    rate, ratio = start_model(races)
    vids, hist = video_hist(a.data, races)
    names = {e["name"] for r in races.values() if r["date"] >= "2026-06-01" for e in r["entries"]}
    fh = form_history(a.data, names)
    out_dir = a.data / "tenkai"
    out_dir.mkdir(parents=True, exist_ok=True)
    done = set()
    for f in out_dir.glob("*.jsonl.gz"):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            x = json.loads(l)
            if x.get("result") and x.get("prompt_version") == PROMPT_VERSION:
                done.add(x["race_id"])
    todo = []
    for rid in vids:
        r = races.get(rid)
        if not r or not (a.since <= r["date"] <= a.until) or rid in done or int(rid) % a.shards != a.shard:
            continue
        if not any(str(e.get("class", "")).startswith("S") for e in r["entries"]) or not r.get("result"):
            continue
        known = sum(any(t["date"] < r["date"] for t in hist.get(e["name"], [])) for e in r["entries"])
        if known >= 5:
            todo.append(r)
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
        try:
            prompt = build_prompt(r, hist, fh, rate, ratio)
        except Exception as e:
            print("  ! 準備に失敗", r["race_id"], e, flush=True)
            return
        res, usage, err = gem.ask(None, prompt, SCHEMA)
        ok = bool(res and res.get("buy") and res.get("scenarios"))
        rec = {"race_id": r["race_id"], "date": r["date"], "at": datetime.now(JST).isoformat(timespec="seconds"), "model": a.model,
               "prompt_version": PROMPT_VERSION, "result": res if ok else None, "usage": usage, "error": None if ok else (err or "形式が合わない")}
        with lock:
            with gzip.open(out_dir / f"{r['date'][:7]}-s{a.shard}.jsonl.gz", "at", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            stat["ok" if ok else "ng"] += 1
            stat["tok"] += usage.get("totalTokenCount", 0)
            k = stat["ok"] + stat["ng"]
            if k % 20 == 0:
                print(f"  {k}件 成功{stat['ok']} 失敗{stat['ng']} 平均{stat['tok'] // max(k, 1)}トークン {int(time.time() - t0)}秒", flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, todo))
    print("完了", dict(stat), flush=True)


def evaluate(a):
    recs = {}
    for f in glob.glob(str(a.data / "tenkai" / "*.jsonl.gz")):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            x = json.loads(l)
            if x.get("result"):
                recs[x["race_id"]] = x
    races = load_races(a.data, "2026-10-01")
    tot = collections.defaultdict(lambda: [0, 0, 0, 0.0])   # [レース, 点数, 的中, 払戻(倍×100円)]
    pts = []
    for rid, x in recs.items():
        r = races.get(rid)
        t = (r or {}).get("odds", {}).get("3連単")
        if not r or not t or not r.get("result"):
            continue
        n = t["n"]
        perms = ["-".join(map(str, p)) for p in itertools.permutations(range(1, n + 1), 3)]
        odds = dict(zip(perms, t["v"]))
        rk = {y["car"]: str(y["rank"]) for y in r["result"]}
        win = "-".join(str(next((c for c, v in rk.items() if v == s), 0)) for s in "123")
        if win not in odds:
            continue
        res = x["result"]
        buy = combos(res["buy"])
        # 12点を超えた分は、AIの選んだ展開の説明に関係なく、そのまま数える（制限を守ったかも見る）
        allsc = set().union(*[combos(s["formation"]) for s in res["scenarios"]])
        fav = sorted([p for p in perms if odds[p]], key=lambda p: odds[p])
        for name, sel in (("AIの買い目（選んだ展開）", buy), ("AIの全展開を合わせた買い目", allsc),
                          ("同じ点数を人気順に", set(fav[: max(len(buy), 1)])), ("人気上位12点", set(fav[:12]))):
            o = tot[name]
            o[0] += 1
            o[1] += len(sel)
            if win in sel:
                o[2] += 1
                o[3] += odds[win] * 100
        pts.append(len(buy))
        # 選んだ展開の起こりやすさ別
        ch = res["scenarios"][res["chosen"]] if 0 <= res.get("chosen", -1) < len(res["scenarios"]) else None
        if ch:
            k = "選んだ展開の起こりやすさ " + ("40%以上" if ch["prob"] >= 0.4 else "20〜40%" if ch["prob"] >= 0.2 else "20%未満")
            o = tot[k]
            o[0] += 1
            o[1] += len(buy)
            if win in buy:
                o[2] += 1
                o[3] += odds[win] * 100
    print(f"比べたレース {len(pts)}　AIの買い目の平均点数 {sum(pts) / max(len(pts), 1):.1f}点（12点超え {sum(p > 12 for p in pts)}レース）")
    for k, (nr, np_, h, pay) in tot.items():
        print(f"  {k:<24} {nr:4d}レース {np_:6d}点 的中{h:4d}（{h / nr * 100:4.1f}%） 回収率 {pay / (np_ * 100) * 100:5.1f}%")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("run")
    q.add_argument("--data", type=Path, required=True)
    q.add_argument("--since", default="2026-10-15")
    q.add_argument("--until", default="2026-12-05")
    q.add_argument("--limit", type=int, default=400)
    q.add_argument("--workers", type=int, default=6)
    q.add_argument("--shards", type=int, default=1)
    q.add_argument("--shard", type=int, default=0)
    q.add_argument("--minutes", type=float, default=280)
    q.add_argument("--interval", type=float, default=0.5)
    q.add_argument("--model", default=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"))
    e = sub.add_parser("eval")
    e.add_argument("--data", type=Path, required=True)
    a = ap.parse_args(argv)
    run(a) if a.cmd == "run" else evaluate(a)


if __name__ == "__main__":
    main()
