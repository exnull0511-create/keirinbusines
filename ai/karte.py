"""
選手カルテの集計。映像分析（collector/video.py --mode karte）の結果を選手ごとにまとめる。
  python -m ai.karte --data DIR
選手ごとに直近3節だけを使う。読むもの: DIR/video_karte/*.jsonl.gz と video_karte_compare/（同じレースは音声つきの新しい記録を優先）（確認問題の上位3着が公式結果と一致したレースだけ使う）、DIR/races/
保存先: DIR/karte/riders.json
  {"updated_at", "races", "riders": {選手名: {
      "class", "pref", "n"（分析レース数）, "meets"（節の数）,
      "tactic": {戦法: 回数}, "where": {仕掛けた場所: 回数}, "start_pos_avg"（仕掛けた時の前からの位置の平均）,
      "role": {立場: 回数},
      "bante": {"n", "follow": {...}, "block_try", "block_ok", "makuri"},   番手のときだけ
      "blocked": {"n"（受けた回数）, "held"（耐えた）, "down"（位置を下げた）, "off"（飛ばされた）},
      "nakawari": {"try", "ok"}, "tobi": {"try", "ok"}（飛びつき）, "tobi_def": {"n", "kept"}（番手で飛びつかれた時に守ったか）, "lap_rk_avg"（上りタイムがレース内で何番目に速かったかの平均）, "start"（スタートを取る力：車番と型で見込みを出して実際のS回数と比べる。start_stats() を参照）, "lead"（先頭のときの戦法：前受けから突っ張ったか・それ以外の戦法、条件別。lead_stats() を参照）, "cond": {"mark": ↑↑/↑/→/↓/↓↓/—, "score", "parts", "why", "runs"}（調子の目安。form() を参照）, "lap_top3"/"lap_n"（上り3位以内の回数/記録数）,
      "recent": [{"date", "venue", "race_no", "role", "tactic", "where", "pos", "rank", "lap"（上りタイム）, "lap_rk"（レース内で何番目に速いか）, "line"（[車番, 名字, 府県] を前から順に）, "car", "note", "video"}]  新しい順
  }}}
ダッシュボード docs/karte.html が読む。
"""
import argparse
import collections
import glob
import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))


SEN_TYPE = {"先行", "押え先", "カマシ"}          # 記者予想の戦法で「先行型」
JIRIKI = SEN_TYPE | {"自在", "まくり", "追上", "イン待"}


def lead_stats(vids, races):
    """先頭選手の戦法（映像を分析したレースだけ、直近3節に限らず全部）。
    前受け = ラインの誰かが S（スタート）を取った（公式の記録）。そこから突っ張ったか・引いたかは映像の戦法で判定する。
    条件ごと（ラインの車数・何分戦・自分以外の先行型の人数・何日目）に数える。
    戻り値: 選手名 -> {"n", "mae": {"n", "tsuppari", "hiku", "nashi"}, "other": {戦法: 回数}, "by": {条件: {値: {...}}}, "runs": [...]}"""
    out = {}
    for rid, x in vids.items():
        r = races.get(rid)
        if not r:
            continue
        L = (r.get("line") or {}).get("lines") or []
        tac = {int(k): t for k, t in ((r.get("line") or {}).get("tactics") or {}).items()}
        sb = {y["car"]: y.get("sb") or "" for y in r["result"]}
        ent = {e["car"]: e["name"] for e in r["entries"]}
        vv = {v.get("car"): v for v in x["result"].get("riders", [])}
        sen = [l[0] for l in L if tac.get(l[0]) in SEN_TYPE]
        n_day = int(rid[10:12])
        for l in L:
            c = l[0]
            v = vv.get(c)
            if not v or not ent.get(c) or (len(l) == 1 and tac.get(c) not in JIRIKI):
                continue
            mae = any("S" in sb.get(m, "") for m in l)
            t = v.get("tactic")
            act = ("突っ張り" if t == "先行" else "仕掛けず" if t in ("仕掛けず", "追込", "マーク") else "引いて仕掛け") if mae else t
            conds = {"ラインの車数": "単騎" if len(l) == 1 else "2車" if len(l) == 2 else "3車以上",
                     "何分戦": "2〜3分戦" if len(L) <= 3 else "4分戦以上",
                     "ほかの先行型": f"{len([c2 for c2 in sen if c2 != c])}人" if len([c2 for c2 in sen if c2 != c]) < 2 else "2人以上",
                     "何日目": "初日" if n_day == 1 else "2日目以降"}
            o = out.setdefault(ent[c], {"n": 0, "mae": {"n": 0, "突っ張り": 0, "引いて仕掛け": 0, "仕掛けず": 0}, "other": collections.Counter(),
                                        "by": {}, "runs": []})
            o["n"] += 1
            if mae:
                o["mae"]["n"] += 1
                o["mae"][act] += 1
            else:
                o["other"][t] += 1
            for ck, cv in conds.items():
                b = o["by"].setdefault(ck, {}).setdefault(cv, {"mae_n": 0, "tsuppari": 0, "n": 0, "sen": 0, "kamashi": 0, "makuri": 0, "nashi": 0})
                if mae:
                    b["mae_n"] += 1
                    b["tsuppari"] += act == "突っ張り"
                else:
                    b["n"] += 1
                    b["sen"] += t == "先行"
                    b["kamashi"] += t == "カマシ"
                    b["makuri"] += t in ("捲り", "巻き返し")
                    b["nashi"] += t in ("仕掛けず", "追込", "マーク", "切り替え")
            o["runs"].append({"date": r["date"], "venue": r["venue"], "race_no": r["race_no"], "mae": mae, "act": act, "where": v.get("start_where"),
                              "size": len(l), "groups": len(L), "rank": next((y["rank"] for y in r["result"] if y["car"] == c), None),
                              "video": x.get("video_url")})
    for o in out.values():
        o["other"] = dict(o["other"].most_common())
        o["runs"] = sorted(o["runs"], key=lambda z: (z["date"], z["race_no"]), reverse=True)[:12]
    return out


def start_stats(data, names, since="2025-06-01", until=None, with_avg=False):
    """スタート（S）の取り方。S は車番で取りやすさが大きく違う（内枠ほど取りやすい）ので、
    「その選手が引いた車番で、同じ型（逃・両・追）・同じ頭数の選手が平均どれだけSを取ったか」を見込みにして、
    実際のS回数と比べる。全レース（映像の有無に関係なく）、since 以降（until があればその日より前だけ）。
    級はS級・A級・ガールズ（L）に分けて数える（ガールズはラインが無く、Sの取られ方が違うため）。
    予想アシスト用データ（ai/assist.py）でも、当日走る全選手（A級・ガールズも）について同じ計算をする。
    戻り値: 選手名 -> {"n", "s", "exp", "ratio"（見込みの何倍。少ない回数は1倍に寄せる）, "by": {車番: [走数, S回数, 平均の率]}}
    with_avg=True なら、級ごとの車番の平均 {"S"/"A"/"L": {車番: 率}} も一緒に返す（その車番での走数が少ない選手に使う）"""
    rows = []
    base = collections.defaultdict(lambda: [0, 0])
    for f in sorted(glob.glob(str(data / "races" / "*" / "*.jsonl.gz"))):
        if Path(f).name[:10] < since or (until and Path(f).name[:10] >= until):
            continue
        for l in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(l)
            if not r.get("result"):
                continue
            n = len(r["entries"])
            cls = "L" if "ガールズ" in (r.get("race_type") or "") else "S" if any(str(e.get("class", "")).startswith("S") for e in r["entries"]) else "A"
            sb = {y["car"]: y.get("sb") or "" for y in r["result"]}
            if not any("S" in v for v in sb.values()):
                continue   # S の記録が無いレース（取り消し・記録漏れ）は数えない
            for e in r["entries"]:
                key = (cls, n, e["car"], e.get("style"))
                got = "S" in sb.get(e["car"], "")
                base[key][0] += 1
                base[key][1] += got
                if e["name"] in names:
                    rows.append((e["name"], key, got))
    out = {}
    for nm, key, got in rows:
        o = out.setdefault(nm, {"n": 0, "s": 0, "exp": 0.0, "by": {}})
        rate = base[key][1] / base[key][0]
        o["n"] += 1
        o["s"] += got
        o["exp"] += rate
        b = o["by"].setdefault(str(key[2]), [0, 0, 0.0])
        b[0] += 1
        b[1] += got
        b[2] += rate
    for o in out.values():
        o["ratio"] = round((o["s"] + 1) / (o["exp"] + 1), 2)
        o["exp"] = round(o["exp"], 1)
        o["by"] = {c: [b[0], b[1], round(b[2] / b[0], 3)] for c, b in sorted(o["by"].items(), key=lambda t: int(t[0]))}
    if not with_avg:
        return out
    tot = collections.defaultdict(lambda: [0, 0])
    for (cls, _, car, _), b in base.items():
        tot[(cls, car)][0] += b[0]
        tot[(cls, car)][1] += b[1]
    avg = {}
    for (cls, car), b in sorted(tot.items()):
        avg.setdefault(cls, {})[str(car)] = round(b[1] / b[0], 3)
    return out, avg


def form_history(data, names, since="2026-06-01"):
    """調子用：全レース（映像の有無に関係なく）から、選手ごとの1走ずつの記録を作る（新しい順）。
    市場の見込み（確定の3連単オッズから出した1着・3着内の確率）と比べて、見込み以上に走れたかを測る。"""
    import itertools
    import statistics
    hist = collections.defaultdict(list)
    laps_all = collections.defaultdict(list)   # (場, 級) -> 全選手の上りタイム（場ごとの平均を出すため）
    for f in sorted(glob.glob(str(data / "races" / "*" / "*.jsonl.gz"))):
        if Path(f).name[:10] < since:
            continue
        for l in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(l)
            if not r.get("result"):
                continue
            cls = "S" if any(str(e.get("class", "")).startswith("S") for e in r["entries"]) else "A"
            for y in r["result"]:
                if isinstance(y.get("last_lap"), (int, float)) and 8 < y["last_lap"] < 16:
                    laps_all[(r["venue"], cls)].append(y["last_lap"])
            ent = {e["car"]: e["name"] for e in r["entries"] if e["name"] in names}
            if not ent:
                continue
            sc = [e.get("score") for e in r["entries"] if isinstance(e.get("score"), (int, float))]
            field = round(sum(sc) / len(sc), 1) if sc else None   # 相手の強さ：出走メンバーの平均得点
            t = (r.get("odds") or {}).get("3連単") or {}
            n, v = t.get("n"), t.get("v")
            p1, p3 = {}, {}
            if n and v:
                ks = list(itertools.permutations(range(1, n + 1), 3))
                if len(ks) == len(v):
                    inv = [1 / o if o and o > 0 else 0 for o in v]
                    S = sum(inv) or 1
                    for k, q in zip(ks, inv):
                        p1[k[0]] = p1.get(k[0], 0) + q / S
                        for c in k:
                            p3[c] = p3.get(c, 0) + q / S
            fav = sorted(p1, key=lambda c: -p1[c])
            rk = {y["car"]: y.get("rank") for y in r["result"]}
            lap = {y["car"]: y.get("last_lap") for y in r["result"] if isinstance(y.get("last_lap"), (int, float))}
            for c, nm in ent.items():
                rank = int(rk[c]) if str(rk.get(c, "")).isdigit() else 9
                hist[nm].append({"date": r["date"], "venue": r["venue"], "race_no": r["race_no"], "race_type": r.get("race_type"),
                                 "pop": fav.index(c) + 1 if c in fav else None, "p1": round(p1.get(c, 0), 3), "p3": round(min(p3.get(c, 0), 1), 3),
                                 "rank": rank, "lap_rk": 1 + sum(x < lap[c] for x in lap.values()) if c in lap else None,
                                 "sb": next((y.get("sb") for y in r["result"] if y["car"] == c), ""),
                                 "lap": lap.get(c), "key": (r["venue"], cls), "field": field})
    # 上りタイムを、同じ場・同じ級の真ん中の値と比べる（＋なら速い。メンバーに関係なく脚の速さを比べられる）
    med = {k: statistics.median(v) for k, v in laps_all.items() if len(v) >= 30}
    for nm in hist:
        for x in hist[nm]:
            k = x.pop("key")
            x["lap_adv"] = round(med[k] - x["lap"], 2) if x.get("lap") and k in med and 8 < x["lap"] < 16 else None
        hist[nm].sort(key=lambda x: (x["date"], x["race_no"]), reverse=True)
    return hist


def form(fh, recent):
    """調子（綿密版）。fh = 全レースの記録（新しい順）、recent = 映像の記録（新しい順）。
    3つの物差しを、新しい走ほど重く（0.8倍ずつ軽く）見て足す：
      ① 結果：3着内に入ったか − 市場の見込み（3着内の確率）。見込み以上に走れていれば＋
      ② 上り：上りタイムを同じ場・同じ級の真ん中の値と比べた速さ（秒）を、その選手の直近10走の平均と比べる（メンバーの強さに左右されない）
      ③ 映像：伸び・余力・千切れ・横の耐久（映像を分析したレースだけ）
    戻り値 {"mark": ↑↑/↑/→/↓/↓↓/—, "score", "parts": {...}, "speed"（普段の上りの速さ：場の平均より何秒速いか）, "why": [...],
           "runs": [直近5走。field＝出走メンバーの平均得点（相手の強さ）]}"""
    runs = fh[:5]
    if len(runs) < 3:
        return {"mark": "—", "score": None, "parts": {}, "why": ["直近の記録が少ない"], "runs": runs}
    w = [0.8 ** i for i in range(len(runs))]
    W = sum(w)
    res = sum(wi * ((x["rank"] <= 3) - x["p3"]) for wi, x in zip(w, runs)) / W
    # 上り：同じ場・同じ級の真ん中の値より何秒速いか（lap_adv）。直近3走（新しいほど重く）を、その選手の直近10走の平均と比べる
    adv10 = [x["lap_adv"] for x in fh[:10] if x.get("lap_adv") is not None]
    lr = [(wi, x["lap_adv"]) for wi, x in zip(w, runs[:3]) if x.get("lap_adv") is not None]
    now_adv = sum(wi * v for wi, v in lr) / sum(wi for wi, _ in lr) if lr else None
    base_adv = sum(adv10) / len(adv10) if adv10 else None
    lap = (now_adv - base_adv) if lr and len(adv10) >= 5 else 0.0
    vpt = []
    for x in recent[:3]:
        p = 0
        p += {"鋭く伸びた": 1, "伸びた": 0.5, "失速した": -1}.get(x.get("nobi"), 0)
        p += {"余裕あり": 0.5, "一杯": -0.5}.get(x.get("reserve"), 0)
        # Shotaさんが映像で見ている所：先行の末脚・仕掛けの加速・届き方・ブロックを乗り越えたか・着順と比べた内容
        p += {"最後まで踏み切った": 0.5, "ゴール前でタレた": -0.25, "早めに失速した": -0.75}.get(x.get("sue"), 0)
        p += {"一気に加速した": 0.5, "加速しなかった": -0.5}.get(x.get("kasoku"), 0)
        p += {"先頭まで届いた": 0.25, "届かなかった": -0.25}.get(x.get("todoki"), 0)
        p += 0.5 if x.get("blocked") == "乗り越えた" else 0
        p += {"着順以上の内容": 0.75, "着順ほどの内容ではない": -0.75}.get(x.get("naiyou"), 0)
        p -= 1 if x.get("follow") == "千切れた" else 0
        p -= 0.5 if x.get("blocked") in ("位置を下げた", "飛ばされた") else 0
        vpt.append(p)
    vid = sum(vpt) / len(vpt) if vpt else 0.0
    lap = max(-0.5, min(0.5, lap))
    score = 2.5 * res + 1.2 * lap + 0.5 * vid   # 結果を一番重く。上りは±0.5秒で打ち切り（1走の大きな上振れに引っ張られないように）
    mark = "↑↑" if score >= 0.8 else "↑" if score >= 0.3 else "↓↓" if score <= -0.8 else "↓" if score <= -0.3 else "→"
    why = []
    top3 = sum(x["rank"] <= 3 for x in runs)
    exp3 = sum(x["p3"] for x in runs)
    why.append(f"直近{len(runs)}走で3着内{top3}回（市場の見込み{exp3:.1f}回）")
    if lr and len(adv10) >= 5:
        why.append(f"上り 直近は場の平均より{now_adv:+.2f}秒（普段{base_adv:+.2f}秒）")
    nb = [x.get("nobi") for x in recent[:3] if x.get("nobi")]
    if nb:
        why.append("映像：" + "・".join(nb))
    ny = [x.get("naiyou") for x in recent[:3] if x.get("naiyou") and x["naiyou"] != "着順どおり"]
    if ny:
        why.append("内容：" + "・".join(n.replace("の内容", "").replace("ほどの内容ではない", "ほどではない") for n in ny))
    if any(x.get("follow") == "千切れた" for x in recent[:3]):
        why.append("番手で千切れた")
    return {"mark": mark, "score": round(score, 2), "parts": {"結果": round(res, 2), "上り": round(lap, 2), "映像": round(vid, 2)},
            "speed": round(base_adv, 2) if base_adv is not None else None,
            "why": why, "runs": [{k: x.get(k) for k in ("date", "venue", "race_no", "pop", "rank", "lap_rk", "p3", "lap", "lap_adv", "field")} for x in runs]}


def condition(recent):
    """調子の印。直近3走（recent は新しい順）を、それより前と比べる。
    ↑/→/↓ と根拠。直近が2走未満なら印なし（"—"）。偶然の幅が大きいので目安。"""
    now, before = recent[:3], recent[3:]
    if len(now) < 2:
        return {"mark": "—", "why": ["記録が少ない"]}
    s, why = 0, []
    a = [x["lap_rk"] for x in now if x.get("lap_rk")]
    b = [x["lap_rk"] for x in before if x.get("lap_rk")]
    if len(a) >= 2 and len(b) >= 2:
        ma, mb = sum(a) / len(a), sum(b) / len(b)
        if mb - ma >= 1.0:
            s += 1; why.append(f"上り順位 {mb:.1f}位→{ma:.1f}位")
        elif ma - mb >= 1.0:
            s -= 1; why.append(f"上り順位 {mb:.1f}位→{ma:.1f}位")
    nb = [x.get("nobi") for x in now if x.get("nobi")]
    if sum(v in ("鋭く伸びた", "伸びた") for v in nb) >= 2:
        s += 1; why.append(f"直線で伸びた {sum(v in ('鋭く伸びた', '伸びた') for v in nb)}/{len(nb)}走")
    elif sum(v == "失速した" for v in nb) >= 2:
        s -= 1; why.append(f"直線で失速 {sum(v == '失速した' for v in nb)}/{len(nb)}走")
    rs = [x.get("reserve") for x in now if x.get("reserve")]
    if sum(v == "余裕あり" for v in rs) >= 2:
        s += 1; why.append(f"ゴールで余力あり {sum(v == '余裕あり' for v in rs)}/{len(rs)}走")
    elif sum(v == "一杯" for v in rs) >= 2:
        s -= 1; why.append(f"ゴールで一杯 {sum(v == '一杯' for v in rs)}/{len(rs)}走")
    if any(x.get("follow") == "千切れた" for x in now):
        s -= 1; why.append("番手で千切れた")
    if sum(x.get("blocked") in ("位置を下げた", "飛ばされた") for x in now) >= 2:
        s -= 1; why.append("横に来られて下げた・飛ばされた")
    tops = sum(str(x.get("rank")) in ("1", "2", "3") for x in now)
    if tops == len(now) and len(now) >= 3:
        s += 1; why.append(f"直近{len(now)}走すべて3着内")
    mark = "↑" if s >= 1 else "↓" if s <= -1 else "→"
    return {"mark": mark, "why": why or ["大きな変化なし"]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    a = ap.parse_args(argv)
    vids = {}
    # 同じレースに複数の記録があれば、新しいやり方（karte2 = 実況の音声つき）を優先する。
    # video_karte_compare/ は音声つきで分析し直した分（比較用に作ったもの）
    ver = lambda x: int(str(x.get("prompt_version", "karte1")).replace("karte", "") or 1)
    for f in glob.glob(str(a.data / "video_karte" / "*.jsonl.gz")) + glob.glob(str(a.data / "video_karte_compare" / "*.jsonl.gz")):
        for l in gzip.open(f, "rt", encoding="utf-8"):
            try:
                x = json.loads(l)
            except Exception:
                continue
            if x.get("result") and (x.get("check") or {}).get("top3"):
                if x["race_id"] not in vids or ver(x) >= ver(vids[x["race_id"]]):
                    vids[x["race_id"]] = x
    races = {}
    for d in sorted({x["date"] for x in vids.values()}):
        p = a.data / "races" / d[:4] / f"{d}.jsonl.gz"
        if p.exists():
            for l in gzip.open(p, "rt", encoding="utf-8"):
                r = json.loads(l)
                if r["race_id"] in vids:
                    races[r["race_id"]] = r
    # 選手ごとに直近3節だけを使う（節 = race_id の先頭10桁。新しい節が入ったら古い節は外れる）
    last = {}
    for rid, r in races.items():
        for e in r["entries"]:
            last.setdefault(e["name"], {})
            m = last[e["name"]]
            m[rid[:10]] = max(m.get(rid[:10], ""), r["date"])
    keep = {n: set(sorted(m, key=m.get)[-3:]) for n, m in last.items()}
    K = {}
    for rid, x in sorted(vids.items(), key=lambda t: t[1]["date"], reverse=True):
        r = races.get(rid)
        if not r:
            continue
        ent = {e["car"]: e for e in r["entries"]}
        rank = {y["car"]: y["rank"] for y in r["result"]}
        # 上りタイム（最後の半周）と、そのレースで何番目に速かったか
        lap = {y["car"]: y.get("last_lap") for y in r["result"] if isinstance(y.get("last_lap"), (int, float))}
        lap_rk = {c: 1 + sum(t < lap[c] for t in lap.values()) for c in lap}
        for v in x["result"].get("riders", []):
            e = ent.get(v.get("car"))
            if not e or rid[:10] not in keep.get(e["name"], ()):
                continue
            k = K.setdefault(e["name"], {"class": e.get("class"), "pref": e.get("pref"), "n": 0, "meets": set(),
                                         "tactic": collections.Counter(), "where": collections.Counter(), "pos": [],
                                         "role": collections.Counter(),
                                         "bante": {"n": 0, "follow": collections.Counter(), "block_try": 0, "block_ok": 0, "makuri": 0},
                                         "blocked": {"n": 0, "over": 0, "held": 0, "down": 0, "off": 0},
                                         "nakawari": {"try": 0, "ok": 0}, "tobi": {"try": 0, "ok": 0}, "tobi_def": {"n": 0, "kept": 0},
                                         "naiyou": collections.Counter(), "sue": collections.Counter(), "kasoku": collections.Counter(), "todoki": collections.Counter(),
                                         "recent": [], "laps": []})
            k["n"] += 1
            if v["car"] in lap_rk:
                k["laps"].append(lap_rk[v["car"]])
            k["meets"].add(rid[:10])
            k["tactic"][v.get("tactic")] += 1
            k["role"][v.get("role")] += 1
            if v.get("start_where") and v["start_where"] != "仕掛けず":
                k["where"][v["start_where"]] += 1
                if isinstance(v.get("start_pos"), int):
                    k["pos"].append(v["start_pos"])
            if v.get("role") == "番手":
                b = k["bante"]
                b["n"] += 1
                if v.get("follow"):
                    b["follow"][v["follow"]] += 1
                if v.get("block") in ("した・止めた", "した・止められず"):
                    b["block_try"] += 1
                    b["block_ok"] += v["block"] == "した・止めた"
                b["makuri"] += v.get("bante_makuri") == "した"
            bl = v.get("blocked")
            if bl and bl != "されなかった":
                k["blocked"]["n"] += 1
                k["blocked"][{"乗り越えた": "over", "耐えた": "held", "位置を下げた": "down", "飛ばされた": "off"}[bl]] += 1
            for kk in ("naiyou", "sue", "kasoku", "todoki"):
                if v.get(kk) and v[kk] != "該当なし":
                    k[kk][v[kk]] += 1
            if v.get("tobi") in ("飛びついて番手を奪った", "飛びついたが奪えず"):
                k["tobi"]["try"] += 1
                k["tobi"]["ok"] += v["tobi"] == "飛びついて番手を奪った"
            if v.get("tobi_def") in ("飛びつかれたが守った", "飛びつかれて奪われた"):
                k["tobi_def"]["n"] += 1
                k["tobi_def"]["kept"] += v["tobi_def"] == "飛びつかれたが守った"
            if v.get("nakawari") in ("割って伸びた", "割ろうとして詰まった"):
                k["nakawari"]["try"] += 1
                k["nakawari"]["ok"] += v["nakawari"] == "割って伸びた"
            if len(k["recent"]) < 15:
                k["recent"].append({"date": r["date"], "venue": r["venue"], "race_no": r["race_no"], "race_type": r.get("race_type"),
                                    "role": v.get("role"), "tactic": v.get("tactic"), "where": v.get("start_where"),
                                    "pos": v.get("start_pos"), "rank": rank.get(v["car"]),
                                    "lap": lap.get(v["car"]), "lap_rk": lap_rk.get(v["car"]),
                                    # 予想の並びでこの選手がいたライン（前から順に 車番・名字・府県）。地域ライン・即席などの見出しはページで付ける
                                    "line": [[c, (ent.get(c, {}).get("name") or "").split(" ")[0], ent.get(c, {}).get("pref")]
                                             for c in next((l for l in (r.get("line") or {}).get("lines") or [] if v["car"] in l), [v["car"]])],
                                    "car": v["car"], "note": (v.get("evidence") or "")[:120],
                                    "follow": v.get("follow"), "blocked": v.get("blocked"),
                                    "nobi": v.get("nobi"), "reserve": v.get("reserve"), "tobi": v.get("tobi"), "tobi_def": v.get("tobi_def"),
                                    "sue": v.get("sue"), "kasoku": v.get("kasoku"), "todoki": v.get("todoki"), "luck": v.get("luck"), "naiyou": v.get("naiyou"),
                                    "video": x.get("video_url")})
    FH = form_history(a.data, set(K))
    LEAD = lead_stats(vids, races)
    START = start_stats(a.data, set(K))
    out = {}
    for name, k in K.items():
        k["cond"] = form(FH.get(name, []), k["recent"])
        out[name] = {**{x: k[x] for x in ("class", "pref", "n")}, "meets": len(k["meets"]),
                     "tactic": dict(k["tactic"].most_common()), "where": dict(k["where"]),
                     "start_pos_avg": round(sum(k["pos"]) / len(k["pos"]), 1) if k["pos"] else None,
                     "role": dict(k["role"]),
                     "bante": {**k["bante"], "follow": dict(k["bante"]["follow"])},
                     # 上りタイムはバンク（333m・400m・500m）で大きく違うので、平均はレース内の順位で出す
                     "lap_rk_avg": round(sum(k["laps"]) / len(k["laps"]), 1) if k["laps"] else None,
                     "lap_top3": sum(x <= 3 for x in k["laps"]), "lap_n": len(k["laps"]),
                     "blocked": k["blocked"], "cond": k["cond"], "nakawari": k["nakawari"], "tobi": k["tobi"], "tobi_def": k["tobi_def"], "recent": k["recent"],
                     **{kk: dict(k[kk]) for kk in ("naiyou", "sue", "kasoku", "todoki")},
                     "lead": LEAD.get(name), "start": START.get(name)}
    res = {"updated_at": datetime.now(JST).isoformat(timespec="minutes"), "races": len(races), "riders": out}
    (a.data / "karte").mkdir(parents=True, exist_ok=True)
    (a.data / "karte" / "riders.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("カルテ", len(out), "人", len(races), "レース", flush=True)


if __name__ == "__main__":
    main()
