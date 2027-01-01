"""
過去の日を予想アシストで見られるようにする。その日の出走表（live/日付.json.gz）・結果（live/日付-results.json）・
予想アシスト用データ（assist/日付.json）を、その日より前のデータだけで作る（先の結果が混ざらないように）。

使い方: python -m ai.past --data data --since 2026-09-01 --until 2026-12-23 [--shard 0 --shards 4] [--redo]
  済んだ日（3つとも有る日）は飛ばす。--redo なら作り直す。
  監視が作った出走表（朝のオッズ）が既にある日は、締切前のオッズの記録に差し替える（odds_src が無いレースだけ）。
オッズ: その日の締切前オッズの記録（odds_ts/）があれば、各レースの締切2〜5分前の最後の時点を使い、odds_src に「締切◯分前」と書く。
        記録が無ければ確定オッズを使い、odds_src に「確定オッズ」と書く（払戻を決めるオッズで、実際に買えた値とは違う）。
保存先と形式は、毎日の監視（collector/watch.py）が作るものと同じ。
"""
import argparse
import gzip
import json
from datetime import date, timedelta
from pathlib import Path


def load_day(data: Path, d: date) -> list[dict]:
    f = data / "races" / str(d.year) / f"{d.isoformat()}.jsonl.gz"
    return [json.loads(l) for l in gzip.open(f, "rt", encoding="utf-8")] if f.exists() else []


def preclose(data: Path, d: date, rid: str, n: int):
    """締切2〜5分前の最後のオッズ（無ければ None）"""
    f = data / "odds_ts" / d.isoformat() / f"{rid}.jsonl.gz"
    if not f.exists():
        return None
    best = None
    for l in gzip.open(f, "rt", encoding="utf-8"):
        try:
            x = json.loads(l)
        except ValueError:
            continue
        m = x.get("min_to_close")
        if x.get("v") and len(x["v"]) == n * (n - 1) * (n - 2) and m is not None and 2 <= m <= 5:
            if best is None or m < best["min_to_close"]:
                best = x
    return best


def patch_odds(data: Path, d: date, lv: Path) -> str:
    """監視が作った出走表（朝のオッズ）を、締切2〜5分前のオッズの記録に差し替える（odds_src が無いレースだけ）"""
    T = json.loads(gzip.open(lv, "rt", encoding="utf-8").read())
    k = rk = 0
    if any("advance_rule" not in r for r in T.get("races", [])):   # 2027-01-01 より前に作った出走表には勝ち上がり条件が無いので足す
        rule = {r["race_id"]: r.get("advance_rule") or "" for r in load_day(data, d)}
        for r in T["races"]:
            if "advance_rule" not in r and r["race_id"] in rule:
                r["advance_rule"] = rule[r["race_id"]]
                rk += 1
    for r in T.get("races", []):
        if r.get("odds_src"):
            continue
        n = r.get("n") or len(r.get("entries") or [])
        p = preclose(data, d, r["race_id"], n)
        if p:
            r["odds"], r["odds_src"] = p["v"], f"締切{p['min_to_close']:.0f}分前（{str(p.get('at', ''))[11:16]}）"
        else:
            r["odds_src"] = "朝のオッズ"
        k += 1
    if not k and not rk:
        return "済"
    with gzip.open(lv, "wt", encoding="utf-8") as f:
        json.dump(T, f, ensure_ascii=False)
    return f"済（オッズを差し替え {k}レース、勝ち上がり条件を追加 {rk}レース）"


def one(data: Path, d: date, redo: bool):
    from ai.assist import build_pairs
    from ai.live import write_live
    lv, rs, asf = data / "live" / f"{d}.json.gz", data / "live" / f"{d}-results.json", data / "assist" / f"{d}.json"
    if not redo and lv.exists() and rs.exists() and asf.exists():
        return patch_odds(data, d, lv)
    races = [r for r in load_day(data, d) if r.get("entries")]
    if not races:
        return "レースなし"
    npre = 0
    for r in races:
        o = (r.get("odds") or {}).get("3連単") or {}
        n = o.get("n") or len(r["entries"])
        p = preclose(data, d, r["race_id"], n)
        if p:
            r.setdefault("odds", {})["3連単"] = {"n": n, "v": p["v"]}
            r["odds_src"] = f"締切{p['min_to_close']:.0f}分前（{str(p.get('at', ''))[11:16]}）"
            npre += 1
        elif o.get("v"):
            r["odds_src"] = "確定オッズ"
    if redo or not lv.exists():
        write_live(data, d, None, races, score=False)
    if redo or not rs.exists():
        res = {r["race_id"]: {"order": [{k: x.get(k) for k in ("car", "rank", "kimarite", "sb")} | {"lap": x.get("last_lap")}
                                        for x in sorted([y for y in r["result"] if str(y.get("rank", "")).isdigit()], key=lambda y: int(y["rank"]))],
                              "refund": [{k: p.get(k) for k in ("bet", "combo", "payout", "pop")} for p in r.get("refund") or []]}
               for r in races if r.get("result")}
        rs.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    if redo or not asf.exists():
        build_pairs(data, d, races)
    return f"{len(races)}レース（締切前オッズ {npre}）"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--redo", action="store_true")
    a = ap.parse_args(argv)
    data = Path(a.data)
    d, end, days = date.fromisoformat(a.since), date.fromisoformat(a.until), []
    while d <= end:
        days.append(d)
        d += timedelta(days=1)
    for i, d in enumerate(days):
        if i % a.shards != a.shard:
            continue
        try:
            print(d, one(data, d, a.redo), flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"! 失敗 {d} {e!r}", flush=True)


if __name__ == "__main__":
    main()
