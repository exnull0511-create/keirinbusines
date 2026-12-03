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
      "nakawari": {"try", "ok"}, "tobi": {"try", "ok"}（飛びつき）, "tobi_def": {"n", "kept"}（番手で飛びつかれた時に守ったか）, "lap_rk_avg"（上りタイムがレース内で何番目に速かったかの平均）, "cond": {"mark": ↑/→/↓/—, "why": [根拠]}（調子の目安）, "lap_top3"/"lap_n"（上り3位以内の回数/記録数）,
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
                                         "blocked": {"n": 0, "held": 0, "down": 0, "off": 0},
                                         "nakawari": {"try": 0, "ok": 0}, "tobi": {"try": 0, "ok": 0}, "tobi_def": {"n": 0, "kept": 0},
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
                k["blocked"][{"耐えた": "held", "位置を下げた": "down", "飛ばされた": "off"}[bl]] += 1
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
                                    "video": x.get("video_url")})
    out = {}
    for name, k in K.items():
        k["cond"] = condition(k["recent"])
        out[name] = {**{x: k[x] for x in ("class", "pref", "n")}, "meets": len(k["meets"]),
                     "tactic": dict(k["tactic"].most_common()), "where": dict(k["where"]),
                     "start_pos_avg": round(sum(k["pos"]) / len(k["pos"]), 1) if k["pos"] else None,
                     "role": dict(k["role"]),
                     "bante": {**k["bante"], "follow": dict(k["bante"]["follow"])},
                     # 上りタイムはバンク（333m・400m・500m）で大きく違うので、平均はレース内の順位で出す
                     "lap_rk_avg": round(sum(k["laps"]) / len(k["laps"]), 1) if k["laps"] else None,
                     "lap_top3": sum(x <= 3 for x in k["laps"]), "lap_n": len(k["laps"]),
                     "blocked": k["blocked"], "cond": k["cond"], "nakawari": k["nakawari"], "tobi": k["tobi"], "tobi_def": k["tobi_def"], "recent": k["recent"]}
    res = {"updated_at": datetime.now(JST).isoformat(timespec="minutes"), "races": len(races), "riders": out}
    (a.data / "karte").mkdir(parents=True, exist_ok=True)
    (a.data / "karte" / "riders.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("カルテ", len(out), "人", len(races), "レース", flush=True)


if __name__ == "__main__":
    main()
