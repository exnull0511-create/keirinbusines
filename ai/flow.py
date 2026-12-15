"""
レースの流れ：映像分析（video_karte/）の選手ごとの動きと、公式記録（S・B・着順・決まり手・短評）をつないで、
1レースの流れを文章にする。予想アシスト（docs/assist.html）の「今節のレース」と「直近のレース」で、タップすると読める。
映像分析の結果を並べ直すだけなので、Gemini への追加の費用はかからない。

  python -m ai.flow --data DIR [--since 2026-10-01]

  ワークフロー video-slow が、その日の映像分析と選手カルテの集計のあとに作り直す（全日付。中身が同じファイルは変わらない）。

保存先: DIR/flow/YYYY-MM-DD.json（1日1ファイル。その日に映像分析したレースだけ）
  {"date", "races": {race_id: {
      "venue", "race_no", "race_type",
      "v"（映像分析の版。karte6 から隊列の記録あり）,
      "items": [{"k": 見出し（並び・周回・赤板〜打鐘前・打鐘・…・結果・内容）, "t": 文章, "src": "映像"/"公式"/"映像・公式"}],
      "tai": [{"k": 時点, "t": 隊列の文章}]（karte6 以降。映っていない時点は無い）,
      "warn": [映像の読み取りと公式記録が食い違う所],
      "review": 公式の短評（レースの部分だけ。選手のコメントは除く）,
      "memo": [{"car", "name", "rank", "t"}]（選手ごとの映像のメモ。着順）}}}
映像の記録は選手ごとの「いつ・どこから・何をしたか」なので、全体の並びは karte6 より前のレースでは推測になる（隊列は空）。
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
from pathlib import Path

PHASES = ["打鐘前", "打鐘", "最終ホーム", "最終1〜2角", "最終バック", "最終3〜4角", "直線"]
PH_LABEL = {"打鐘前": "赤板〜打鐘前"}
FORMATION = [("shuukai", "周回中"), ("akaban", "赤板"), ("dasho", "打鐘"), ("home", "最終ホーム"), ("back", "最終バック")]
ATTACK = ["先行", "カマシ", "巻き返し", "捲り", "番手捲り"]
VERB = {"先行": "前に出て先行", "カマシ": "一気にカマシ", "捲り": "捲り発進", "巻き返し": "巻き返し", "番手捲り": "番手捲り"}
KIM = {"逃": "逃げ", "捲": "捲り", "差": "差し", "マ": "マーク"}
BAD_RANK = {"落": "落車", "失": "失格", "棄": "途中棄権", "欠": "欠場"}


def ver(x: dict) -> int:
    try:
        return int(str(x.get("prompt_version", "karte1")).replace("karte", "") or 1)
    except ValueError:
        return 1


def load_videos(data: Path, since: str) -> dict:
    """race_id -> 映像の記録。同じレースに複数あれば新しい版（比べ直し用の video_karte_compare も含む）"""
    vids = {}
    for folder in ("video_karte", "video_karte_compare"):
        for f in sorted((data / folder).glob("*.jsonl.gz")):
            if f.name[:10] < since:
                continue
            for line in gzip.open(f, "rt", encoding="utf-8"):
                try:
                    x = json.loads(line)
                except ValueError:
                    continue
                if not x.get("result") or not (x["result"].get("riders")):
                    continue
                o = vids.get(x["race_id"])
                if o is None or ver(x) >= ver(o):
                    vids[x["race_id"]] = x
    return vids


def review_text(rv: dict | None) -> str:
    """短評のうちレースの部分（選手のコメント「…」が始まる前まで）"""
    s = ((rv or {}).get("summary") or "").strip()
    if not s:
        return ""
    out = []
    for sent in re.split(r"(?<=。)\s*", s):
        if "「" in sent:
            break
        if sent:
            out.append(sent)
    return "".join(out) or s[:300]


class Names:
    def __init__(self, entries):
        sur = {}
        for e in entries:
            sur.setdefault(e["name"].split(" ")[0], []).append(e["car"])
        self.n = {}
        for e in entries:
            s = e["name"].split(" ")[0]
            self.n[e["car"]] = s if len(sur[s]) == 1 else e["name"].replace(" ", "")

    def __call__(self, c) -> str:
        return f"{self.n.get(c, '?')}({c})"

    def bare(self, c) -> str:
        return f"{c}{self.n.get(c, '?')}"


def rows_text(rows, line_of, nm: Names) -> str:
    """隊列 [[9],[4],[3,5],...] を「9脇本-4三谷、(3嘉永・5山崎)、…」に。同じラインで続く車は - でつなぐ"""
    parts = []
    prev = None
    for g in rows or []:
        g = [c for c in g if isinstance(c, int)]
        if not g:
            continue
        if len(g) == 1:
            c = g[0]
            s = nm.bare(c)
            if prev is not None and parts and line_of.get(c) is not None and line_of.get(c) == line_of.get(prev):
                parts[-1] += "-" + s
            else:
                parts.append(s)
            prev = c
        else:
            parts.append("（" + "・".join(nm.bare(c) for c in g) + " 併走）")
            prev = None
    return "、".join(parts)


def join_clauses(parts) -> str:
    """[(文, +/-)] を「一気に加速して先頭に立つが、3〜4角までに失速」の形につなぐ"""
    out = ""
    prev = None
    for t, tone in parts:
        if not out:
            out = t
        elif tone == prev:
            out += "、" + t
        else:
            out += "が、" + t
        prev = tone
    return out


def attack_sentence(x: dict, nm: Names, mae: set, blocker: dict) -> str:
    c, t = x["car"], x.get("tactic")
    pos = x.get("start_pos")
    if t == "先行":
        head = (f"{nm(c)}が前受けから突っ張って先行" if c in mae and pos == 1 else
                f"{nm(c)}が先頭で先行" if pos == 1 else f"{nm(c)}が{f'{pos}番手から' if pos else ''}前に出て先行")
    else:
        head = f"{nm(c)}が{f'{pos}番手から' if pos else ''}{VERB.get(t, t)}"
    parts = []
    if x.get("kasoku") == "一気に加速した" and t != "先行":
        parts.append(("一気に加速", "+"))
    td = x.get("todoki")
    if td == "先頭まで届いた" and t != "先行":
        parts.append(("抜け出す" if t == "番手捲り" else "先頭に立つ", "+"))
    elif td == "届きかけた":
        parts.append(("並びかける", "+"))
        if x.get("blocked") not in ("飛ばされた", "位置を下げた"):   # 飛ばされた時はそちらで書く
            parts.append(("前に出切れず", "-"))
    elif td == "届かなかった" and t != "先行":
        parts.append(("前に届かず", "-"))
    bl = x.get("blocked")
    by = f"{nm(blocker[c])}の" if c in blocker else ""
    if bl == "飛ばされた":
        parts.append((f"{by}ブロックを受けて外へ飛ばされる", "-"))
    elif bl == "位置を下げた":
        parts.append((f"{by}牽制を受けて位置を下げる", "-"))
    elif bl == "乗り越えた":
        parts.append((f"{by}ブロックを乗り越える", "+"))
    su = x.get("sue")
    if su == "早めに失速した":
        parts.append(("3〜4角までに失速", "-"))
    elif su == "ゴール前でタレた":
        parts.append(("ゴール前でタレる", "-"))
    elif su == "最後まで踏み切った":
        parts.append(("最後まで踏み切る", "+"))
    # 「一気に加速、先頭に立つ」→「一気に加速して先頭に立つ」
    txt = join_clauses(parts).replace("一気に加速、", "一気に加速して")
    return head + ("。" + txt if txt else "")


def build_race(r: dict, v: dict) -> dict:
    res = v["result"]
    riders = {x["car"]: x for x in res.get("riders", []) if isinstance(x.get("car"), int)}
    ent = {e["car"]: e for e in r.get("entries", [])}
    nm = Names(r.get("entries", []))
    lines = (r.get("line") or {}).get("lines") or []
    line_of = {c: i for i, l in enumerate(lines) for c in l}
    result = r.get("result") or []
    sb = {y["car"]: (y.get("sb") or "") for y in result}
    S = next((c for c, s in sb.items() if "S" in s), None)
    B = next((c for c, s in sb.items() if "B" in s), None)
    mae = set(next((l for l in lines if S in l), [])) if S else set()
    items = []

    def add(k, t, src):
        if t:
            items.append({"k": k, "t": t, "src": src})

    # 並び（予想）と周回（公式のS）
    add("並び", "、".join("-".join(nm.bare(c) for c in l) + ("（単騎）" if len(l) == 1 else "") for l in lines), "公式")
    if S:
        add("周回", f"Sは{nm(S)}。" + (f"{'-'.join(str(c) for c in next(l for l in lines if S in l))}が前受け" if len(mae) > 1 else "単騎で前受け"), "公式")

    # 各時点の隊列（karte6 以降）
    tai = []
    tr = res.get("tairetsu") or {}
    for k, lab in FORMATION:
        t = rows_text(tr.get(k), line_of, nm)
        if t:
            tai.append({"k": lab, "t": "前から " + t})

    # 番手のブロック：止めた相手（飛ばされた・下げた）／止められなかった相手（乗り越えた・耐えた）を探して、その選手の文に入れる
    attackers = [x for x in riders.values() if x.get("tactic") in ATTACK]
    blocker, side = {}, []
    for x in riders.values():
        bk = x.get("block")
        if bk not in ("した・止めた", "した・止められず"):
            continue
        want = ("飛ばされた", "位置を下げた") if bk == "した・止めた" else ("乗り越えた", "耐えた")
        tg = [a for a in attackers if a.get("blocked") in want and a["car"] != x["car"]
              and line_of.get(a["car"]) != line_of.get(x["car"]) and a["car"] not in blocker]
        if len(tg) == 1:
            blocker[tg[0]["car"]] = x["car"]
        else:
            side.append(f"番手の{nm(x['car'])}が後ろからの仕掛けを" + ("ブロックで止める" if bk == "した・止めた" else "ブロックするが止められず"))
    # 仕掛け・飛びつき・切り替え・直線を、仕掛けた場所の順に
    by_ph = {p: [] for p in PHASES}
    used = set()
    for t in ATTACK:
        for x in sorted(riders.values(), key=lambda x: -(x.get("start_pos") or 0)):
            if x.get("tactic") == t and x.get("start_where") in by_ph:
                by_ph[x["start_where"]].append(attack_sentence(x, nm, mae, blocker))
                used.add(x["car"])
    for x in riders.values():
        ph = x.get("start_where") if x.get("start_where") in by_ph else None
        tb = x.get("tobi")
        if tb and tb != "しなかった":
            by_ph[ph or "打鐘"].append(f"{nm(x['car'])}が他のラインの番手に飛びつき、" + ("番手を奪う" if "奪った" in tb else "奪えず"))
        if x.get("tactic") == "切り替え" and ph:
            by_ph[ph].append(f"{nm(x['car'])}が{x.get('start_pos') or ''}{'番手から' if x.get('start_pos') else ''}"
                             + ("進路を切り替え" if x.get("role") == "単騎" else "ラインを離れて切り替え"))
    for x in riders.values():
        if x["car"] in used:
            continue
        nk = x.get("nakawari")
        if nk == "割って伸びた":
            by_ph["直線"].append(f"{nm(x['car'])}が中を割って伸びる")
        elif nk == "割ろうとして詰まった":
            by_ph["直線"].append(f"{nm(x['car'])}が中を割ろうとして詰まる")
    fin = {}
    for y in result:
        try:
            fin[y["car"]] = int(y["rank"])
        except (TypeError, ValueError):
            pass
    for x in sorted(riders.values(), key=lambda x: fin.get(x["car"], 99)):
        c = x["car"]
        if c in used or x.get("nakawari") == "割って伸びた":
            continue
        if x.get("nobi") == "鋭く伸びた" or (fin.get(c, 99) <= 3 and x.get("tactic") in ("追込", "マーク")):
            how = "鋭く伸びる" if x.get("nobi") == "鋭く伸びた" else "伸びる" if x.get("nobi") == "伸びた" else "粘る"
            where = {"番手": "番手から", "3番手以降": "後ろから", "単騎": "単騎で"}.get(x.get("role"), "")
            by_ph["直線"].append(f"{nm(c)}が{where}直線で{how}")
    if side:
        by_ph["最終3〜4角"].extend(side)
    for p in PHASES:
        t = "。".join(by_ph[p]) + "。" if by_ph[p] else ""
        if p == "最終バック" and B:   # 最終バックの先頭は公式記録（B）で書く
            add(p, f"先頭は{nm(B)}（主導権・公式）。" + t, "映像・公式" if t else "公式")
        elif t:
            add(PH_LABEL.get(p, p), t, "映像")

    # 結果（公式）
    top = []
    for y in sorted([y for y in result if y["car"] in fin], key=lambda y: fin[y["car"]])[:3]:
        k = KIM.get(y.get("kimarite") or "", "")
        extra = "・".join(z for z in [k, y.get("margin") or ""] if z)
        top.append(f"{fin[y['car']]}着 {nm(y['car'])}" + (f"（{extra}）" if extra else ""))
    bad = [f"{BAD_RANK.get(str(y.get('rank')), str(y.get('rank')))} {nm(y['car'])}" for y in result
           if str(y.get("rank")) in BAD_RANK]
    add("結果", "、".join(top) + ("。" + "、".join(bad) if bad else ""), "公式")

    # 内容（映像の評価）
    up = [nm(c) + (f"{fin[c]}着" if c in fin else "") for c, x in riders.items() if x.get("naiyou") == "着順以上の内容"]
    dn = [nm(c) + (f"{fin[c]}着" if c in fin else "") for c, x in riders.items() if x.get("naiyou") == "着順ほどの内容ではない"]
    unl = [nm(c) for c, x in riders.items() if x.get("luck") == "不利だった" and x.get("naiyou") != "着順以上の内容"]
    t = []
    if up:
        t.append("着順以上の内容：" + "、".join(up))
    if dn:
        t.append("着順ほどではない：" + "、".join(dn))
    if unl:
        t.append("展開が不利：" + "、".join(unl))
    add("内容", "。".join(t), "映像")

    # 食い違い（映像の読み取り vs 公式）
    warn = []
    order = [c for c, _ in sorted(fin.items(), key=lambda z: z[1])]
    if res.get("top3") and order and list(res["top3"])[:3] != order[:3]:
        warn.append(f"映像の上位3着（{'-'.join(map(str, res['top3'][:3]))}）が公式（{'-'.join(map(str, order[:3]))}）と違う")
    vb = res.get("B") or res.get("last_back_leader")
    if B and vb and vb != B:
        warn.append(f"映像では最終バック先頭が{nm(vb)}、公式は{nm(B)}")
    bk = (tr.get("back") or [[None]])
    if B and bk and bk[0] and bk[0][0] and B not in bk[0]:
        warn.append(f"映像の最終バックの隊列の先頭が{nm(bk[0][0])}（公式は{nm(B)}）")

    memo = []
    for c in sorted(riders, key=lambda c: fin.get(c, 99)):
        ev = (riders[c].get("evidence") or "").strip()
        if ev:
            rk = next((str(y.get("rank")) for y in result if y["car"] == c), "")
            memo.append({"car": c, "name": (ent.get(c) or {}).get("name", ""), "rank": rk, "t": ev})
    return {"venue": r.get("venue"), "race_no": r.get("race_no"), "race_type": r.get("race_type", ""),
            "v": v.get("prompt_version"), "items": items, "tai": tai, "warn": warn,
            "review": review_text(r.get("review")), "memo": memo}


def build(data: Path, since: str = "2026-10-01") -> int:
    data = Path(data)
    vids = load_videos(data, since)
    by_date = {}
    for v in vids.values():
        by_date.setdefault(v["date"], set()).add(v["race_id"])
    out_dir = data / "flow"
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for d in sorted(by_date):
        f = data / "races" / d[:4] / f"{d}.jsonl.gz"
        if not f.exists():
            continue
        races = {}
        for line in gzip.open(f, "rt", encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r["race_id"] in by_date[d] and r.get("result"):
                try:
                    races[r["race_id"]] = build_race(r, vids[r["race_id"]])
                except Exception as e:  # noqa: BLE001  1レースの失敗で全体を止めない
                    print(f"! レースの流れの作成に失敗 {r['race_id']} {e!r}", flush=True)
        if races:
            txt = json.dumps({"date": d, "races": dict(sorted(races.items()))}, ensure_ascii=False, separators=(",", ":"))
            p = out_dir / f"{d}.json"
            if not p.exists() or p.read_text(encoding="utf-8") != txt:
                p.write_text(txt, encoding="utf-8")
            n += len(races)
    print(f"レースの流れ {n}レース（{len(by_date)}日分）→ {out_dir}", flush=True)
    return n


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--since", default="2026-10-01")
    a = ap.parse_args(argv)
    build(a.data, a.since)


if __name__ == "__main__":
    main()
