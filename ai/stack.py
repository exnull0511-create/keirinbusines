"""重ねた条件のペーパートレード（記録だけ。推奨ではない。買い方H/Iとは別）

ねらい
  これまでの検証で見つかった「小さな偏り」を重ねると、控除率（約25%）を超えるかを、締切前のオッズで確かめる。
  - 土台（A）：市場が見ている展開の1位が「先頭が押し切り・番手が2着」（同じラインの先頭→番手）で、その見込みが35%以上。
              過去の確定オッズでは、この展開は見込みの1.11〜1.16倍決まっている（2024〜2026、前後半で安定）。
  - 重ねる条件
      B 333バンク（前橋・松戸・伊東・奈良・小田原・防府・富山）。先頭の1着が見込みより多く、番手の1着が少ない場。
      C 映像：そのラインの先頭が、前回までの映像（直近8走、3走以上）で「先行・カマシ」を20%以上している（S級だけ。無ければ判定なし）。
      D 締切前の動き：締切10分前ごろ→3分前ごろで、この展開の見込みが下がっていない（お金が抜けていない）。
  - 買い目（どちらも1点100円として記録）
      全目：1着＝その先頭、2着＝その番手、3着＝残り全員
      穴目：そのうち締切3分前ごろのオッズが30〜300倍の目
      均等払戻：全目を、どれが当たっても払戻がほぼ同じになるように配分（安い目に多く）。1レース100円あたりの払戻で記録
  - 別の記録（2026-12-22 から）：単騎×勝ち切り力の上位2割（ai/power.py の点数 0.71 以上。前日までの記録で計算）。
      その選手を1着にした目を、全目・穴目（30〜300倍）・均等払戻で記録。過去（確定オッズ）は半年ごとに回収82〜111%、
      1着は見込みの1.07〜1.15倍。ただし多くの切り方から選んだ結果なので、良く出すぎている可能性がある。
  - 別の記録（2026-12-27 から）：叩く線の折り返し（kind "tataki"）。「市場の想定が崩れる条件から穴を探す」形。
      3車・2車・2車のレースで、1番人気の1-2着の組が3車ラインの先頭と番手、そのラインが前受しそう（ライン合計のSが最多）、
      その先頭の「前受の突っ張り率」（ai/power.py の mae_rate。前日までの記録、前受5回以上）が55%未満、
      残り2つのうち先頭のBが多い方（5回以上）＝叩きに来る線、もう一方の線の折り返しの方が売れている、のすべてを満たすとき、
      叩く線の「先頭→番手→全」の5点を記録。55%以上のレースも比較用に記録する（"mp" で分ける）。
      過去（2024-01〜2026-12・確定オッズ・870レース）は的中20（見込み14.2）、均等払戻138%（偶然の幅70〜226%）。ただし300倍以下の目だけ
      だと78%（同37〜128%）で、良さは300倍超の目から来ていた。いくつも試した中で一番良い形なので、良く出すぎている。
  - 別の記録（2026-12-28 から）：崩れたときの穴の形（kind "ori"）。7車で、1番人気の1-2着の組が同じラインの先頭と番手（想定の線）、
      2車以上の別線が1〜2本のとき、主導権の見込み（ai/lead.py。朝に assist/日付.json へ付けた "lp"）が一番高い別線の
      「先頭⇔番手の折り返し → 3着に想定の先頭」の2点を記録（10〜300倍の目だけ）。折り返しの3着全部は "ana" に入れる。
      45%以上を本番、45%未満は比較用。過去（2025-01〜2026-12・確定オッズ・45%以上）の均等払戻は S級105%（偶然の幅82〜125%）、
      A級103%（同86〜120%）、チャレンジ66%（同43〜88%）。多くの形から一番良いものを選んだので、良く出すぎている。
  - 別の記録（2027-01-01 から）：急落 × 来やすい展開 × 人気の2人以外（kind "kyu"）。条件・形式・保存先は ai/kyu.py の説明を参照。
      買う時点が締切1分前ごろと3分前ごろの2通りで、集計は summary.json の "kyu"（ほかの記録と回収の数え方が違うので "rules" には入れない）。
  - 別の記録（2027-01-02 から）：線ごとの作戦の目（kind "saku"）。条件・形式・保存先は ai/sakusen.py の説明を参照。集計は summary.json の "saku"。
  - 別の記録（2027-01-03 から）：展開を比べて1つ選び、傷の数で掛け金を3段階にする買い方（kind "tkb"）。条件・形式・保存先は ai/tenkai_buy.py の説明を参照。集計は summary.json の "tkb"。
  オッズは監視が記録した締切2〜5分前の最後の時点（実際に買えるオッズ）。払戻は確定の結果。
  この条件は過去の確定オッズで一番良いものを選んだので、良く出すぎている可能性がある。だから今後の記録で確かめる。

使い方
  python -m ai.stack --data data          # 締切前オッズのある全日付を作り直す（毎朝の collect-daily のあと）

保存先（data ブランチ）
  paper_stack/YYYY-MM-DD.jsonl   1行1レース（土台Aを満たしたレースだけ）
     {"race_id", "date", "venue", "cls"（S/A/C）, "line"（[先頭, 番手]）, "share"（この展開の見込み）, "share0"（10分前ごろ）,
      "fav"（1番人気の目の倍率）, "B", "C"（True/False/None）, "D", "at"（使ったオッズの時刻）, "min"（締切何分前）,
      "all": {"pts", "ret"}, "ana": {"pts", "ret"}（点数と払戻（円）。100円×点数が投資）, "dutch"（均等払戻で100円買ったときの払戻（円））, "win"（結果の1-2-3着）, "hit"（この展開で決まったか）}
     崩れの穴の記録は "kind": "ori" で、"line"（別線の [先頭, 番手]）, "fav_line"（想定の線）, "lp"・"lpx"（別線・想定の線の主導権の見込み）,
     "led"（その別線が主導権を取ったか）, "all"＝折り返し→想定の先頭の2点, "ana"＝折り返しの3着全部, "dutch"・"dutch_fold"（それぞれの均等払戻）
     叩く線の記録は "kind": "tataki" で、"line"（叩く線の [先頭, 番手]）, "fav_line"（想定の線）, "mp"（想定の線の先頭の突っ張り率）,
       "share"（この折り返しの見込み）, "nob"（想定の線の先頭が主導権を取れなかったか）ほかは同じ形
     単騎の記録は "kind": "solo" で、"car", "kc"（勝ち切り力）, "p1"（締切前オッズでの1着の見込み）, "share"（＝p1）, "hit"（1着になったか）ほかは同じ形
  paper_stack/summary.json
     {"updated_at", "from", "to", "kyu"（ai/kyu.py の説明を参照）, "saku"（ai/sakusen.py の説明を参照）, "tkb"（ai/tenkai_buy.py の説明を参照）, "rules": {組み合わせ名: {"races", "hit", "exp"（見込みの合計）, "ratio"（実際÷見込み）,
        "all": {"pts", "ret", "roi", "hits"}, "ana": {...}, "dutch": {"roi"}, "months": {YYYY-MM: {"races", "all_roi", "ana_roi"}}}}}
"""
import argparse
import collections
import gzip
import itertools
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ai import kyu, sakusen, tenkai_all, tenkai_buy

BANK333 = {"前橋", "松戸", "伊東", "奈良", "小田原", "防府", "富山"}
SHARE_MIN = 0.35
LO, HI = 30, 300
KC_TOP2 = 0.71   # 勝ち切り力の上位2割の目安（ai/power.py と同じ）
MAE_MAX = 0.55   # 前受の突っ張り率がこれ未満なら「前受でも主導権を取れないことが多い」とみなす
JST = timezone(timedelta(hours=9))
RULES = {"A 土台": "", "A+B 333バンク": "B", "A+C 映像で自力": "C", "A+D 締切前に抜けていない": "D",
         "A+B+D": "BD", "A+C+D": "CD", "A+B+C": "BC", "A+B+C+D": "BCD"}


def load_races(data, dates):
    """日付ごとの結果つきレース {race_id: レース}"""
    out = {}
    for d in dates:
        f = Path(data) / "races" / d[:4] / f"{d}.jsonl.gz"
        if not f.exists():
            continue
        for line in gzip.open(f, "rt", encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("result"):
                out[r["race_id"]] = r
    return out


def video_history(data):
    """選手名 → [(日付, 映像での作戦)]（日付順）。映像分析の記録から"""
    hist = collections.defaultdict(list)
    names = {}
    vids = []
    for f in sorted((Path(data) / "video_karte").glob("*.jsonl.gz")):
        for line in gzip.open(f, "rt", encoding="utf-8"):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if (d.get("result") or {}).get("riders"):
                vids.append(d)
    need = sorted({d["date"] for d in vids if d.get("date")})
    for rid, r in load_races(data, need).items():
        names[rid] = {e["car"]: e["name"] for e in r.get("entries") or []}
    seen = set()
    for d in vids:
        rid = d.get("race_id")
        if rid in seen or rid not in names:
            continue
        seen.add(rid)
        for x in d["result"]["riders"]:
            nm = names[rid].get(x.get("car"))
            if nm:
                hist[nm].append((d["date"], x.get("tactic")))
    for v in hist.values():
        v.sort()
    return hist


def snapshot(f, nv):
    """締切前オッズの時系列から、10分前ごろの最初と、2〜5分前の最後の時点"""
    pts = []
    for line in gzip.open(f, "rt", encoding="utf-8"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("v") and len(d["v"]) == nv and d.get("min_to_close") is not None:
            pts.append(d)
    early = [p for p in pts if 8 <= p["min_to_close"] <= 13]
    late = [p for p in pts if 2 <= p["min_to_close"] <= 5]
    return (early[0] if early else None), (late[-1] if late else None)


def groups(v, lines, n):
    """3連単の各目を「勝つライン×決まり方」に分け、見込みを足す（予想アシストの marketTenkai と同じ分け方）"""
    lid, pos, sz = {}, {}, {}
    for i, l in enumerate(lines):
        for j, c in enumerate(l):
            lid[c], pos[c], sz[c] = i, j, len(l)
    inv = [1 / o if o and o > 0 else 0 for o in v]
    s = sum(inv)
    if not s:
        return None
    G = collections.defaultdict(float)
    for (a, b, c), x in zip(itertools.permutations(range(1, n + 1), 3), inv):
        if sz[a] == 1:
            k = "TK"
        else:
            t = "T3" if pos[a] >= 2 else ("LB" if lid[a] == lid[b] and pos[b] == 1 else "LX") if pos[a] == 0 else \
                ("BL" if lid[a] == lid[b] and pos[b] == 0 else "BX")
            k = f"{lid[a]}{t}"
        G[k] += x / s
    return G


def race_row(r, f, hist):
    n = len(r.get("entries") or [])
    lines = [l for l in ((r.get("line") or {}).get("lines") or []) if l]
    if n < 5 or sorted(c for l in lines for c in l) != list(range(1, n + 1)):
        return None
    perms = list(itertools.permutations(range(1, n + 1), 3))
    e, t = snapshot(f, len(perms))
    if not t:
        return None
    G = groups(t["v"], lines, n)
    if not G:
        return None
    top = max(G, key=G.get)
    if not top.endswith("LB") or G[top] < SHARE_MIN:
        return None
    L = lines[int(top[:-2])]
    a, b = L[0], L[1]
    G0 = groups(e["v"], lines, n) if e else None
    name = {x["car"]: x["name"] for x in r["entries"]}
    rt = r.get("race_type") or ""
    cls = "S" if "S級" in rt else "C" if "チャレンジ" in rt else "A"
    # C：映像での自力（S級だけ）。このレースより前の映像だけを使う
    C = None
    if cls == "S":
        h = [tac for d, tac in hist.get(name.get(a), []) if d < r["date"]][-8:]
        if len(h) >= 3:
            C = sum(x in ("先行", "カマシ") for x in h) / len(h) >= 0.2
    res = sorted([y for y in r["result"] if str(y.get("rank", "")).isdigit()], key=lambda y: int(y["rank"]))
    win = "-".join(str(y["car"]) for y in res[:3]) if len(res) >= 3 else None
    pay = 0
    for p in r.get("refund") or []:
        if p.get("bet") == "3連単" and win and str(p.get("combo")).replace("=", "-") == win:
            pay = int(p.get("payout") or 0)
    allc = [(f"{a}-{b}-{c}", o) for (x, y, c), o in zip(perms, t["v"]) if x == a and y == b]
    ana = [(c, o) for c, o in allc if o and LO <= o < HI]
    ret = lambda cs: pay if win and any(c == win for c, _ in cs) else 0
    fav = min(o for o in t["v"] if o and o > 0)
    # 均等払戻：締切前のオッズの逆数に比例して配分。当たった目に置いた割合 × 確定の払戻
    inv = {c: 1 / o for c, o in allc if o and o > 0}
    dutch = round(pay * inv[win] / sum(inv.values()), 1) if win in inv and pay else 0
    return {"race_id": r["race_id"], "date": r["date"], "venue": r.get("venue"), "cls": cls, "line": [a, b],
            "share": round(G[top], 4), "share0": round(G0[top], 4) if G0 and top in G0 else None, "fav": fav,
            "B": r.get("venue") in BANK333, "C": C, "D": (G0 is not None and top in G0 and G[top] >= G0[top]),
            "at": t.get("at"), "min": t.get("min_to_close"),
            "all": {"pts": len(allc), "ret": ret(allc)}, "ana": {"pts": len(ana), "ret": ret(ana)}, "dutch": dutch,
            "win": win, "hit": bool(win and win.split("-")[:2] == [str(a), str(b)])}


def kachi_snapshots(data, days):
    """days の各日について、その日の朝（前日まで）の勝ち切り力と前受の突っ張り率 {日付: ({選手名: 点数}, {選手名: 割合})}"""
    from ai.power import kachi_add, kachi_score, mae_add, mae_rate
    K, LAST, MF, snap = {}, {}, {}, {}
    want = sorted(days)
    files = sorted((Path(data) / "races").glob("*/*.jsonl.gz"))
    fi = 0
    for d in want:
        while fi < len(files) and files[fi].name[:10] < d:
            for line in gzip.open(files[fi], "rt", encoding="utf-8"):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if "ガールズ" not in (r.get("race_type") or "") and r.get("result"):
                    kachi_add(K, LAST, r)
                    mae_add(MF, r)
            fi += 1
        snap[d] = ({nm: kachi_score(k) for nm, k in K.items()}, {nm: mae_rate(a) for nm, a in MF.items()})
    return snap


def solo_rows(r, f, kc):
    """単騎で勝ち切り力が上位2割の選手を1着にした目"""
    n = len(r.get("entries") or [])
    lines = [l for l in ((r.get("line") or {}).get("lines") or []) if l]
    solos = [l[0] for l in lines if len(l) == 1]
    name = {x["car"]: x["name"] for x in r.get("entries") or []}
    cand = [(c, kc.get(name.get(c))) for c in solos]
    cand = [(c, k) for c, k in cand if k is not None and k >= KC_TOP2]
    if n < 5 or not cand:
        return []
    perms = list(itertools.permutations(range(1, n + 1), 3))
    _, t = snapshot(f, len(perms))
    if not t:
        return []
    inv = [1 / o if o and o > 0 else 0 for o in t["v"]]
    s = sum(inv) or 1
    res = sorted([y for y in r["result"] if str(y.get("rank", "")).isdigit()], key=lambda y: int(y["rank"]))
    win = "-".join(str(y["car"]) for y in res[:3]) if len(res) >= 3 else None
    pay = 0
    for p in r.get("refund") or []:
        if p.get("bet") == "3連単" and win and str(p.get("combo")).replace("=", "-") == win:
            pay = int(p.get("payout") or 0)
    rt = r.get("race_type") or ""
    out = []
    for c, k in cand:
        allc = [(f"{x}-{y}-{z}", o) for (x, y, z), o in zip(perms, t["v"]) if x == c and o and o > 0]
        ana = [(cc, o) for cc, o in allc if LO <= o < HI]
        ret = lambda cs: pay if win and any(cc == win for cc, _ in cs) else 0
        iv = {cc: 1 / o for cc, o in allc}
        p1 = sum(x for (a, _, _), x in zip(perms, inv) if a == c) / s
        out.append({"kind": "solo", "race_id": r["race_id"], "date": r["date"], "venue": r.get("venue"),
                    "cls": "S" if "S級" in rt else "C" if "チャレンジ" in rt else "A", "car": c, "kc": round(k, 2),
                    "p1": round(p1, 4), "share": round(p1, 4), "at": t.get("at"), "min": t.get("min_to_close"),
                    "all": {"pts": len(allc), "ret": ret(allc)}, "ana": {"pts": len(ana), "ret": ret(ana)},
                    "dutch": round(pay * iv[win] / sum(iv.values()), 1) if win in iv and pay else 0,
                    "win": win, "hit": bool(win and win.split("-")[0] == str(c))})
    return out


def tataki_row(r, f, mae):
    """叩く線の折り返し（先頭の説明を参照）。条件に合わなければ None"""
    ent = {x["car"]: x for x in r.get("entries") or []}
    n = len(ent)
    lines = [l for l in ((r.get("line") or {}).get("lines") or []) if l]
    if n != 7 or sorted(map(len, lines)) != [2, 2, 3] or sorted(c for l in lines for c in l) != list(range(1, 8)):
        return None
    perms = list(itertools.permutations(range(1, n + 1), 3))
    _, t = snapshot(f, len(perms))
    if not t:
        return None
    inv = [1 / o if o and o > 0 else 0 for o in t["v"]]
    s = sum(inv)
    if not s:
        return None
    pr = collections.Counter()
    for (a, b, _), x in zip(perms, inv):
        pr[(a, b)] += x / s
    top = pr.most_common(1)[0][0]
    X = next(l for l in lines if len(l) == 3)
    S = lambda l: sum(ent[c].get("S") or 0 for c in l)
    B = lambda l: ent[l[0]].get("B") or 0
    fold = lambda l: pr[(l[0], l[1])] + pr[(l[1], l[0])]
    Y, Z = sorted([l for l in lines if l is not X], key=B)   # Z＝叩きに来る線（先頭のBが多い方）
    mp = mae.get(ent[X[0]]["name"])
    if set(top) != set(X[:2]) or S(X) < max(S(Y), S(Z)) or mp is None or B(Y) == B(Z) or B(Z) < 5 or fold(Y) <= fold(Z):
        return None
    a, b = Z
    res = sorted([y for y in r["result"] if str(y.get("rank", "")).isdigit()], key=lambda y: int(y["rank"]))
    win = "-".join(str(y["car"]) for y in res[:3]) if len(res) >= 3 else None
    pay = 0
    for p in r.get("refund") or []:
        if p.get("bet") == "3連単" and win and str(p.get("combo")).replace("=", "-") == win:
            pay = int(p.get("payout") or 0)
    allc = [(f"{x}-{y}-{z}", o) for (x, y, z), o in zip(perms, t["v"]) if (x, y) == (a, b) and o and o > 0]
    if not allc:
        return None
    ana = [(c, o) for c, o in allc if LO <= o < HI]
    ret = lambda cs: pay if win and any(c == win for c, _ in cs) else 0
    iv = {c: 1 / o for c, o in allc}
    bc = [y.get("car") for y in r["result"] if "B" in (y.get("sb") or "")]
    rt = r.get("race_type") or ""
    return {"kind": "tataki", "race_id": r["race_id"], "date": r["date"], "venue": r.get("venue"),
            "cls": "S" if "S級" in rt else "C" if "チャレンジ" in rt else "A", "line": [a, b], "fav_line": X, "mp": mp,
            "share": round(pr[(a, b)], 4), "nob": (bc[0] != X[0]) if len(bc) == 1 else None, "at": t.get("at"), "min": t.get("min_to_close"),
            "all": {"pts": len(allc), "ret": ret(allc)}, "ana": {"pts": len(ana), "ret": ret(ana)},
            "dutch": round(pay * iv[win] / sum(iv.values()), 1) if win in iv and pay else 0,
            "win": win, "hit": bool(win and win.split("-")[:2] == [str(a), str(b)])}


ORI_MIN = 0.45   # 別線の主導権の見込みがこれ以上なら、画面でも「穴の形」を開いて見せる


def ori_row(r, f, power):
    """崩れたときの穴の形（先頭の説明を参照）。power はその日の朝に作った assist/日付.json の power[race_id]"""
    n = len(r.get("entries") or [])
    lines = [l for l in ((r.get("line") or {}).get("lines") or []) if l]
    if n != 7 or sorted(c for l in lines for c in l) != list(range(1, 8)):
        return None
    lp = lambda l: (power.get(str(l[0])) or {}).get("lp")
    perms = list(itertools.permutations(range(1, 8), 3))
    _, t = snapshot(f, len(perms))
    if not t:
        return None
    inv = [1 / o if o and o > 0 else 0 for o in t["v"]]
    s = sum(inv)
    if not s:
        return None
    pr = collections.Counter()
    for (a, b, _), x in zip(perms, inv):
        pr[(a, b)] += x / s
    top = set(pr.most_common(1)[0][0])
    X = next((l for l in lines if len(l) > 1 and top == set(l[:2])), None)
    riv = [l for l in lines if l is not X and len(l) > 1]
    if not X or not 1 <= len(riv) <= 2 or any(lp(l) is None for l in riv + [X]):
        return None
    Z = max(riv, key=lp)
    a, b, x1 = Z[0], Z[1], X[0]
    res = sorted([y for y in r["result"] if str(y.get("rank", "")).isdigit()], key=lambda y: int(y["rank"]))
    win = "-".join(str(y["car"]) for y in res[:3]) if len(res) >= 3 else None
    pay = 0
    for p in r.get("refund") or []:
        if p.get("bet") == "3連単" and win and str(p.get("combo")).replace("=", "-") == win:
            pay = int(p.get("payout") or 0)
    fold = {f"{x}-{y}-{z}": o for (x, y, z), o in zip(perms, t["v"]) if {x, y} == {a, b} and o and 10 <= o <= 300}
    main = {c: o for c, o in fold.items() if c.endswith(f"-{x1}")}
    if not main:
        return None
    dutch = lambda m: round(pay / m[win] / sum(1 / o for o in m.values()), 1) if win in m and pay else 0
    bc = [y.get("car") for y in r["result"] if "B" in (y.get("sb") or "")]
    rt = r.get("race_type") or ""
    return {"kind": "ori", "race_id": r["race_id"], "date": r["date"], "venue": r.get("venue"),
            "cls": "C" if "チャレンジ" in rt else "A" if "A級" in rt else "S", "line": [a, b], "fav_line": X, "lp": lp(Z), "lpx": lp(X),
            "led": (bc[0] == a) if len(bc) == 1 else None, "share": round(sum(1 / o for o in main.values()) / s, 4),
            "at": t.get("at"), "min": t.get("min_to_close"),
            "all": {"pts": len(main), "ret": pay if win in main else 0}, "ana": {"pts": len(fold), "ret": pay if win in fold else 0},
            "dutch": dutch(main), "dutch_fold": dutch(fold), "win": win, "hit": win in main}


def summarize(rows):
    out = {}
    lb = [x for x in rows if x.get("kind", "LB") == "LB"]
    solo = [x for x in rows if x.get("kind") == "solo"]
    sets = [(nm, [x for x in lb if all(x.get(k) is True for k in need)]) for nm, need in RULES.items()]
    sets += [("単騎×勝ち切り上位2割", solo), ("単騎×勝ち切り上位2割（S級）", [x for x in solo if x["cls"] == "S"]),
             ("単騎×勝ち切り上位2割（A級・チャレンジ）", [x for x in solo if x["cls"] != "S"])]
    ta = [x for x in rows if x.get("kind") == "tataki"]
    sets += [("叩く線の折り返し（突っ張り率55%未満）", [x for x in ta if x["mp"] < MAE_MAX]),
             ("叩く線の折り返し（突っ張り率55%以上・比較用）", [x for x in ta if x["mp"] >= MAE_MAX])]
    ori = [x for x in rows if x.get("kind") == "ori"]
    sets += [("崩れの穴 折り返し→想定の先頭（S・A級、別線の主導権45%以上）", [x for x in ori if x["cls"] != "C" and x["lp"] >= ORI_MIN]),
             ("崩れの穴（チャレンジ、45%以上・比較用）", [x for x in ori if x["cls"] == "C" and x["lp"] >= ORI_MIN]),
             ("崩れの穴（全級、45%未満・比較用）", [x for x in ori if x["lp"] < ORI_MIN])]
    for nm, rs in sets:
        s = {"races": len(rs), "hit": sum(x["hit"] for x in rs), "exp": round(sum(x["share"] for x in rs), 2)}
        s["ratio"] = round(s["hit"] / s["exp"], 3) if s["exp"] else None
        for k in ("all", "ana"):
            pts = sum(x[k]["pts"] for x in rs)
            rt = sum(x[k]["ret"] for x in rs)
            s[k] = {"pts": pts, "ret": rt, "roi": round(100 * rt / (pts * 100), 1) if pts else None,
                    "hits": sum(1 for x in rs if x[k]["ret"])}
        s["dutch"] = {"roi": round(sum(x.get("dutch", 0) for x in rs) / len(rs), 1) if rs else None}
        if rs and rs[0].get("kind") == "ori":   # 別線が実際に主導権を取った割合と、そのときの折り返し全部（3着は残り全員）の均等払戻
            led = [x for x in rs if x["led"] is not None]
            s["led"] = round(sum(x["led"] for x in led) / len(led), 3) if led else None
            s["lp"] = round(sum(x["lp"] for x in rs) / len(rs), 3)
            s["dutch_fold"] = round(sum(x["dutch_fold"] for x in rs) / len(rs), 1)
        mon = collections.defaultdict(list)
        for x in rs:
            mon[x["date"][:7]].append(x)
        s["months"] = {m: {"races": len(v),
                           "all_roi": round(100 * sum(x["all"]["ret"] for x in v) / max(1, 100 * sum(x["all"]["pts"] for x in v)), 1),
                           "ana_roi": round(100 * sum(x["ana"]["ret"] for x in v) / max(1, 100 * sum(x["ana"]["pts"] for x in v)), 1)}
                       for m, v in sorted(mon.items())}
        out[nm] = s
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("data"))
    a = ap.parse_args(argv)
    days = sorted(p.name for p in (a.data / "odds_ts").glob("20*") if p.is_dir())
    races = load_races(a.data, days)
    hist = video_history(a.data)
    kcs = kachi_snapshots(a.data, days)
    outdir = a.data / "paper_stack"
    outdir.mkdir(parents=True, exist_ok=True)
    allrows = []
    types = kyu.load_types(a.data)
    saku = sakusen.load_table(a.data)
    tkb = tenkai_buy.load(a.data)
    done = []   # 結果が出ている日
    for d in days:
        rows = []
        try:   # その日の朝に付けた主導権の見込み（後から付け直さない）
            power = json.loads((a.data / "assist" / f"{d}.json").read_text(encoding="utf-8")).get("power") or {}
        except (OSError, ValueError):
            power = {}
        buy = tkb if d >= tenkai_buy.START else None
        try:
            if buy:
                buy.day(d)   # 選手の癖を前日の結果まで進める
        except Exception as e:
            print(f"! 展開を比べる買い方：選手の癖を進められないので {d} からは記録しない {e}", flush=True)
            tkb = buy = None
        for f in sorted((a.data / "odds_ts" / d).glob("*.jsonl.gz")):
            r = races.get(f.name[:-9])
            if not r:
                continue   # まだ結果が無い（当日など）
            try:
                x = race_row(r, f, hist)
            except Exception as e:   # 1レースの失敗で全体を止めない
                print(f"! 判定に失敗 {f.name} {e}", flush=True)
                continue
            if x:
                rows.append(x)
            try:
                rows += solo_rows(r, f, kcs[d][0])
            except Exception as e:
                print(f"! 単騎の判定に失敗 {f.name} {e}", flush=True)
            try:
                x = tataki_row(r, f, kcs[d][1])
                if x:
                    rows.append(x)
            except Exception as e:
                print(f"! 叩く線の判定に失敗 {f.name} {e}", flush=True)
            try:
                x = ori_row(r, f, power.get(r["race_id"]) or {})
                if x:
                    rows.append(x)
            except Exception as e:
                print(f"! 崩れの穴の判定に失敗 {f.name} {e}", flush=True)
            try:
                x = kyu.row(r, f, types) if types else None
                if x:
                    rows.append(x)
            except Exception as e:
                print(f"! 急落の判定に失敗 {f.name} {e}", flush=True)
            try:
                x = sakusen.row(r, f, saku, power.get(r["race_id"]) or {}) if saku else None
                if x:
                    rows.append(x)
            except Exception as e:
                print(f"! 作戦の目の判定に失敗 {f.name} {e}", flush=True)
            try:
                x = buy.row(r, f) if buy else None
                if x:
                    rows.append(x)
            except Exception as e:
                print(f"! 展開を比べる買い方の判定に失敗 {f.name} {e}", flush=True)
        try:
            rows += tenkai_all.rows(a.data, d, races)   # 締切前に予想アシストへ出した目に、結果を付ける
        except Exception as e:
            print(f"! 全部つないだ展開予想の集計に失敗 {d} {e}", flush=True)
        if any(r["date"] == d for r in races.values()):
            done.append(d)
        if rows:
            (outdir / f"{d}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
        allrows += rows
    summ = {"updated_at": datetime.now(JST).isoformat(timespec="seconds"),
            "from": allrows[0]["date"] if allrows else None, "to": allrows[-1]["date"] if allrows else None,
            "note": "記録だけ（推奨ではない）。締切2〜5分前のオッズで判定、払戻は確定。条件は過去の確定オッズで選んだので良く出すぎている可能性あり",
            "kyu": kyu.summary(allrows, done) if types else None, "saku": sakusen.summary(allrows) if saku else None,
            "tkb": tenkai_buy.summary(allrows, done) if tkb else None, "zen": tenkai_all.summary(allrows, done), "rules": summarize(allrows)}
    (outdir / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    for nm, s in summ["rules"].items():
        print(f"{nm:18} {s['races']:4d}件 的中{s['hit']:3d}（見込み{s['exp']}）"
              f" 全目 回収{s['all']['roi']}%（{s['all']['hits']}回）　均等払戻 回収{s['dutch']['roi']}%　穴目 回収{s['ana']['roi']}%（{s['ana']['hits']}回）", flush=True)
    for nm, t in (("real", "2027-01-01から"), ("past", "それより前")) if types else ():
        for k in ("b1", "b1_ctl", "b3"):
            s = summ["kyu"][nm][k]
            print(f"急落×来やすい展開 {t} {k} {s['races']}レース {s['pts']}点 当たり{s['hits']}（見込み{s['exp']}） 均等払戻 回収{s['even']}%（{s['lo']}〜{s['hi']}）", flush=True)

    z = summ["zen"]["b3"]
    print(f"全部つないだ展開予想 {tenkai_all.START}から {summ['zen']['seen']}レース中{z['races']}レース {z['pts']}点 当たり{z['hits']}（見込み{z['exp']}） {z['spend']}円→{z['back']}円 回収{z['roi']}%", flush=True)
    if tkb:
        k = summ["tkb"]["real"]
        s = k["b3"]
        print(f"展開を比べる買い方 {tenkai_buy.START}から {k['seen']}レース中{s['races']}レース {s['pts']}点 当たり{s['hits']}（見込み{s['exp']}） {s['spend']}円→{s['back']}円 回収{s['roi']}%", flush=True)


if __name__ == "__main__":
    main()
