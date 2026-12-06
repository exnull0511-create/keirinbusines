"""
考えられる展開の洗い出し（AIは使わない、ルールで作る）。予想アシストのレース画面「考えられる展開」が読む。
並び（ライン）から、展開を機械的に並べる：
  各ライン（2車以上）… 先頭の押し切り（逃げ・捲り）／番手の差し／3番手の突き抜け（3車以上）
  各単騎 … 単騎の突っ込み
それぞれに買い目（1着・2着・3着の候補）と、材料（カルテの調子・S力・先頭のときの戦法・番手の追走）を付ける。
市場の確率と合成オッズは、ページがその時点のオッズで計算する（朝のオッズ／監視の最新のオッズ）。
  python -m ai.scenarios --data DIR --date 2026-12-06
  毎朝はオッズ監視（collector/watch.py）が出走表を保存したあとに作る（費用なし）。
読むもの: DIR/live/日付.json.gz（出走表）、DIR/karte/riders.json（カルテ）
保存先: DIR/assist/scen-日付.json
  {"date", "races": {race_id: {"front": [[ライン, 前受けの見込み%]], "scen": [{"t"（見出し）, "f": [[1着],[2着],[3着]], "m"（材料の説明）, "s"（材料点）}]}}}
"""
import argparse
import gzip
import json
from pathlib import Path


def _carvg(D):
    acc = {}
    for x in D.values():
        for c, b in ((x.get("start") or {}).get("by") or {}).items():
            a = acc.setdefault(c, [0.0, 0])
            a[0] += b[2] * b[0]
            a[1] += b[0]
    return {c: a[0] / a[1] for c, a in acc.items() if a[1]}


def _cond(x):
    c = (x or {}).get("cond") or {}
    return c.get("score") if c.get("score") is not None else 0.0, c.get("mark") or "—"


def build(r, D, cavg):
    ent = {e["car"]: e for e in r["entries"]}
    cars = sorted(ent)
    L = r.get("lines") or [[c] for c in cars]
    name = lambda c: (ent[c].get("name") or "").split(" ")[0]
    X = {c: D.get(ent[c].get("name")) for c in cars}
    # 前受けの見込み（S力 × 今日の車番での平均）
    sp = {}
    for c in cars:
        st = (X[c] or {}).get("start") or {}
        b = (st.get("by") or {}).get(str(c))
        base = b[2] if b and b[0] >= 3 else cavg.get(str(c), 0.1)
        sp[c] = base * (st.get("ratio") or 1.0)
    S = sum(sp.values()) or 1
    front = sorted([[l, round(sum(sp[c] for c in l) / S * 100)] for l in L], key=lambda t: -t[1])
    fpct = {tuple(l): p for l, p in front}

    def cond_txt(c):
        s, m = _cond(X[c])
        return f"{name(c)} 調子{m}"

    def lead_txt(c):
        ld = (X[c] or {}).get("lead") or {}
        mae = ld.get("mae") or {}
        o = ld.get("other") or {}
        t = []
        if mae.get("n"):
            t.append(f"前受け時 突っ張り{mae.get('突っ張り', 0)}/{mae['n']}")
        top = [f"{k}{v}" for k, v in sorted(o.items(), key=lambda kv: -kv[1])[:2]]
        if top:
            t.append("・".join(top))
        return "、".join(t)

    def bante_txt(c):
        b = (X[c] or {}).get("bante") or {}
        f = b.get("follow") or {}
        if not b.get("n"):
            return ""
        return f"番手{b['n']}回 付いた{f.get('しっかり付いた', 0)}・千切れ{f.get('千切れた', 0)}" + (f" ブロック{b.get('block_ok', 0)}/{b.get('block_try', 0)}" if b.get("block_try") else "")

    others = lambda used: [c for c in cars if c not in used]
    scen = []
    for l in L:
        p = fpct[tuple(l)]
        if len(l) >= 2:
            a, b = l[0], l[1]
            sa, _ = _cond(X[a])
            sb, _ = _cond(X[b])
            scen.append({"t": f"{a}{name(a)}の押し切り（{'-'.join(map(str, l))}ライン）", "f": [[a], l[1:], others([a])],
                         "m": "、".join(x for x in [cond_txt(a), lead_txt(a), f"前受けの見込み{p}%", cond_txt(b)] if x),
                         "s": round(sa + 0.5 * sb, 2)})
            scen.append({"t": f"{b}{name(b)}の番手差し", "f": [[b], [a] + l[2:], others([b])],
                         "m": "、".join(x for x in [cond_txt(b), bante_txt(b), cond_txt(a)] if x), "s": round(sb + 0.5 * sa, 2)})
            if len(l) >= 3:
                c3 = l[2]
                s3, _ = _cond(X[c3])
                scen.append({"t": f"{c3}{name(c3)}の3番手から突き抜け", "f": [[c3], [a, b], others([c3])],
                             "m": "、".join(x for x in [cond_txt(c3), bante_txt(c3)] if x), "s": round(s3 + 0.25 * (sa + sb), 2)})
        else:
            s = l[0]
            ss, _ = _cond(X[s])
            tac = (r.get("tactics") or {}).get(str(s)) or ""
            scen.append({"t": f"{s}{name(s)}（単騎）の突っ込み", "f": [[s], others([s]), others([s])],
                         "m": "、".join(x for x in [cond_txt(s), f"記者予想:{tac}" if tac else "", lead_txt(s), f"前受けの見込み{p}%"] if x),
                         "s": round(ss, 2)})
    return {"front": front, "scen": scen}


def build_file(data, date):
    """オッズ監視が朝に出走表を保存したあと呼ぶ（collector/watch.py）"""
    data = Path(data)
    live = json.loads(gzip.open(data / "live" / f"{date}.json.gz", "rt", encoding="utf-8").read())
    D = json.loads((data / "karte" / "riders.json").read_text(encoding="utf-8"))["riders"]
    cavg = _carvg(D)
    out = {}
    for r in live["races"]:
        if any(str(e.get("class", "")).startswith("S") for e in r["entries"]):
            out[r["race_id"]] = build(r, D, cavg)
    p = data / "assist" / f"scen-{date}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"date": date, "races": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--date", required=True)
    a = ap.parse_args(argv)
    print("考えられる展開", build_file(a.data, a.date), "レース", flush=True)


if __name__ == "__main__":
    main()
