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
      "pairs": [{"a", "b", "n", "onetwo", "both3", "b_ahead", "a_win", "chigire", "hanare", "vid"}],   ライン内で前後に並ぶ2人（a が前）。過去に同じ並びで走った回数と結果
                 chigire/hanare＝映像で後ろの選手が「千切れた」「少し離れた（口が開いた）」回数（vid＝映像のあるレース数）
      "chig": {車番: [{"date", "f"（千切れた／少し離れた）}]}   今日番手を走る選手が、直近7日以内に番手で千切れた・口が開いたレース（映像）
         検証（S級の映像4,913ライン）：直近に千切れ・口が開いた番手は、先頭が後ろから仕掛けたとき次も38%（付いて行けた番手は30%）千切れ・口が開いた。
         同じ先頭との連係で千切れたことがある組み合わせは30%（ほかは23〜25%）。2.5か月分の映像なので目安
      "h2h": {車番: [{"vs", "n", "w", "l"}]}}},                                                  同じレースを走った相手との先着・後着
    "meet": {選手名: [{"date", "day", "race_no", "race_type", "car", "rank", "kim", "sb", "lap", "lap_rk",
                       "role"（先頭/番手/3番手/単騎）, "line"（同じラインの車番、前から）, "tactic", "reason"（短評）, "rid"}]},
    "meet_summary": {race_id: レース全体の短評（最初の600文字）},
    "lead": {選手名: {"mae", "mae_b", "oth", "oth_b", "nige", "maku"}}}
       ラインの先頭（2車以上のライン）を走った時の公式記録（2025年以降）。mae＝自分のラインがSを取った（前受け）回数、
       mae_b＝そのうち自分がB（最終バック先頭＝主導権）を取った回数（＝突っ張った目安）。oth/oth_b＝前受け以外のとき。nige/maku＝1着の決まり手。
       b_n/b_t3＝主導権を取ったレースと、そのうち3着内（先行力）。
       "power", "tenkai"：ai/power.py を参照（今日の戦力と展開別の成績）
       番手を走った時：bn/bt3/bw＝前の選手が主導権を取ったレースと3着内・1着、on/ot3＝取れなかったレースと3着内（番手力）
       今節（同じ開催）の前日までのレース。当日の出走表に出ている選手だけ。
    "prev": {選手名: [meet と同じ形＋"venue"]}   今節のレースがまだ無い選手（初日など）の前節（直近60日で一番新しい開催）のレース
   オッズ監視が朝に出走表を保存したあと作る（背景で動く）。今節の記録（build_meet）も同じファイルに入れる。
   "races_upto"＝作った時に手元にあった過去のレースの最新日。前日分（collect-daily）が後から届いたら、オッズ監視が作り直す。
  手元で試す: python -m ai.assist pairs --data DIR --date 2026-12-03
"""
import argparse
import collections
import gzip
import itertools
import json
from datetime import date as Date, timedelta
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


def build_meet(data, d, todays):
    """今節（同じ開催の初日〜前日）に各選手が走ったレースの中身。開催は race_id の先頭10桁（場＋初日）で見分ける。
    今節のレースが無い選手には、前節（直近60日で一番新しい別の開催）のレースも返す"""
    data = Path(data)
    meets = {r["race_id"][:10] for r in todays}
    names = {e["name"] for r in todays for e in r.get("entries", [])}
    first = min((Date.fromisoformat(f"{m[2:6]}-{m[6:8]}-{m[8:10]}") for m in meets), default=d)
    out = collections.defaultdict(list)
    prev = {}   # 選手名 → (開催, [レース])。日付順に読むので、最後に残るのが一番新しい前節
    summ = {}
    since = (first - timedelta(days=60)).isoformat()
    for f in sorted((data / "races").glob("*/*.jsonl.gz")):
        if not (since <= f.name[:10] < d.isoformat()):
            continue
        for line in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(line)
            if not r.get("result"):
                continue
            mk = r["race_id"][:10]
            cur = mk in meets
            ent = {e["car"]: e for e in r.get("entries", [])}
            ln = (r.get("line") or {}).get("lines") or []
            tac = (r.get("line") or {}).get("tactics") or {}
            laps = sorted(y["last_lap"] for y in r["result"] if isinstance(y.get("last_lap"), (int, float)))
            sm = ((r.get("review") or {}).get("summary") or "")[:600]
            if sm and cur:
                summ[r["race_id"]] = sm
            for y in r["result"]:
                e = ent.get(y.get("car"))
                if not e or e["name"] not in names:
                    continue
                c = y["car"]
                L = next((l for l in ln if c in l), [c])
                j = L.index(c)
                role = "単騎" if len(L) == 1 else ["先頭", "番手", "3番手"][min(j, 2)]
                lap = y.get("last_lap")
                row = {
                    "date": r["date"], "day": int(r["race_id"][10:12]), "race_no": r.get("race_no"), "race_type": r.get("race_type", ""),
                    "car": c, "rank": y.get("rank"), "kim": y.get("kimarite") or "", "sb": y.get("sb") or "",
                    "lap": lap, "lap_rk": (laps.index(lap) + 1) if isinstance(lap, (int, float)) else None,
                    "role": role, "line": L, "tactic": tac.get(str(c), ""), "reason": y.get("reason") or "", "rid": r["race_id"]}
                if cur:
                    if r["date"] >= first.isoformat():
                        out[e["name"]].append(row)
                    continue
                row["venue"] = r.get("venue", "")
                pm = prev.get(e["name"])
                if not pm or pm[0] != mk:
                    prev[e["name"]] = pm = (mk, [])
                pm[1].append(row)
    for v in out.values():
        v.sort(key=lambda x: x["date"])
    pv = {nm: sorted(rows, key=lambda x: (x["date"], x["race_no"] or 0)) for nm, (_, rows) in prev.items() if nm not in out}
    return dict(out), summ, pv


def build_pairs(data, d, todays):
    """当日の各レースについて、ライン内で前後に並ぶ2人の過去の連係と、同じレースの相手との対戦成績"""
    data = Path(data)
    names = {e["name"] for r in todays for e in r.get("entries", [])}
    # 過去のレースを軽く読む（必要な項目だけ）
    pair = collections.defaultdict(list)    # (前, 後) -> [(前の着, 後の着, race_id, 後の選手の車番)]
    seen = collections.defaultdict(dict)    # 選手 -> {race_id: 着}
    recent = collections.defaultdict(list)  # 番手を走った選手 -> [(race_id, 車番, 日付)]（直近7日）
    since7 = (d - timedelta(days=7)).isoformat()
    lead = collections.defaultdict(lambda: {"mae": 0, "mae_b": 0, "oth": 0, "oth_b": 0, "nige": 0, "maku": 0,
                                            "b_n": 0, "b_t3": 0, "bn": 0, "bt3": 0, "bw": 0, "on": 0, "ot3": 0})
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
            sb = {y["car"]: (y.get("sb") or "") for y in r["result"]}
            km = {y["car"]: (y.get("kimarite") or "") for y in r["result"]}
            for l in (r.get("line") or {}).get("lines") or []:
                if len(l) >= 2 and ent.get(l[0]) in names and r["date"] >= "2025-01-01":
                    L = lead[ent[l[0]]]
                    mae = any("S" in sb.get(c, "") for c in l)
                    got = "B" in sb.get(l[0], "")
                    L["mae" if mae else "oth"] += 1
                    L["mae_b" if mae else "oth_b"] += got
                    if rk.get(l[0]) == 1:
                        L["nige"] += km.get(l[0]) == "逃"
                        L["maku"] += km.get(l[0]) == "捲"
                    if got:   # 主導権を取ったときに残れたか（先行力）
                        L["b_n"] += 1
                        L["b_t3"] += rk.get(l[0], 99) <= 3
                if len(l) >= 2 and ent.get(l[1]) in names and r["date"] >= "2025-01-01":
                    # 番手として：前が主導権を取ったとき／取れなかったとき（後ろから）の成績（番手力）
                    L = lead[ent[l[1]]]
                    if "B" in sb.get(l[0], ""):
                        L["bn"] += 1
                        L["bt3"] += rk.get(l[1], 99) <= 3
                        L["bw"] += rk.get(l[1], 99) == 1
                    else:
                        L["on"] += 1
                        L["ot3"] += rk.get(l[1], 99) <= 3
                if len(l) >= 2 and r["date"] >= since7 and ent.get(l[1]) in names:
                    recent[ent[l[1]]].append((r["race_id"], l[1], r["date"]))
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
                hn = sum(v.get("follow") == "少し離れた" for v in vv)
                pairs.append({"a": a, "b": b, "n": len(h),
                              "onetwo": sum({x[0], x[1]} == {1, 2} for x in h),
                              "both3": sum(x[0] <= 3 and x[1] <= 3 for x in h),
                              "a_win": sum(x[0] == 1 for x in h),
                              "b_ahead": sum(x[1] < x[0] for x in h), "chigire": ch, "hanare": hn, "vid": nv})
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
        chig = {}
        for l in (r.get("line") or {}).get("lines") or []:
            if len(l) >= 2 and ent.get(l[1]):
                hs = [{"date": dt, "f": vid[rid][c]["follow"]} for rid, c, dt in sorted(recent.get(ent[l[1]], []), key=lambda x: x[2])
                      if rid in vid and (vid[rid].get(c) or {}).get("follow") in ("千切れた", "少し離れた")]
                if hs:
                    chig[l[1]] = hs
        out[r["race_id"]] = {"pairs": pairs, "h2h": h2h, "chig": chig}
    p = data / "assist" / f"{d.isoformat()}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        meet, summ, prev = build_meet(data, d, todays)
    except Exception as e:   # 今節の記録が作れなくても連係・対戦は保存する
        print(f"! 今節の記録の作成に失敗 {e}", flush=True)
        meet, summ, prev = {}, {}, {}
    try:   # 今日の戦力（土台×調子）と展開別の成績。時間がかかる（約40秒）
        from ai.power import build as power_build
        power, tenkai = power_build(data, d, todays)
    except Exception as e:
        print(f"! 戦力の作成に失敗 {e}", flush=True)
        power, tenkai = {}, {}
    # 作った時点で手元にあった一番新しい過去のレースの日付（オッズ監視が、前日分の到着後に作り直すかを決めるのに使う）
    upto = max((f.name[:10] for f in (data / "races").glob("*/*.jsonl.gz") if f.name[:10] < d.isoformat()), default="")
    p.write_text(json.dumps({"date": d.isoformat(), "races_upto": upto, "races": out, "meet": meet, "prev": prev, "meet_summary": summ, "lead": lead,
                             "power": power, "tenkai": tenkai}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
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
