"""選手の「今日の戦力」：土台の力（ポテンシャル）× 調子 ＋ 展開の得意・苦手

考え方
  - 全レースの着順を日付順にたどり、選手ごとに2つの強さ（レーティング）を持つ。
      土台（RL）：ゆっくり動く。長い期間の実力。
      今の強さ（RS）：速く動く。直近のレースを重く見る。
      調子 ＝ RS −（土台から見込まれる今の強さ）。強い選手ほど RS が大きく振れるので、その分を差し引く
  - 今日のメンバーの中で、土台・調子・競走得点から1着の見込みを出し、3着内の見込みに直す。
    重みは 2025-01〜2026-03 で学習し、2026-04〜 の 15,648 レースで確かめた
    （土台＋調子＋得点の方が、得点だけ・土台だけより当たる。ただしオッズにはほぼ織り込まれている）。
  - 展開の得意・苦手：役割（先頭・番手・3番手・単騎）ごとに、自分のラインの先頭が主導権（B）を取ったとき／取れなかったときの
    3着内の実際と、オッズの見込みの比（2025年以降）。先頭の選手はこの差が次の期間にも続く（相関0.42）。番手はほぼ続かない（0.06）。

  - 勝ち切り力：2024年以降の全レース（ガールズ以外）で、選手ごとに「1着の回数 − オッズ（確定3連単）から見た1着の見込み」を
    偶然の幅（√(見込み＋2)）で割った点数。各レースより前の記録だけで数えて 2025/1〜 の約34万走で確かめると、
    上位1割は1着が見込みの1.07倍、下位1割は0.87倍（半年ごとの3期間とも同じ向き）。番手で下位2割は0.89倍。
    目安：1.10以上＝上位1割、0.71以上＝上位2割、−0.81以下＝下位2割、−1.20以下＝下位1割（見込みの合計が3回以上の選手だけ）。
  - 節目：前走で落車・失格（次の走の1着は見込みの0.88〜0.90倍）、A級→S級の昇級初戦（0.75〜0.90倍）、30日以上ぶり（0.80〜0.92倍）、
    S級→A級の降級初戦（1.01〜1.06倍）、地元の開催の初日（1.04倍）。確定オッズでの検証で、点数が少ないものもある。

  - 逃げたとき・逃げなかったとき（nige）：2車以上のラインの先頭として走ったレースを、公式記録の B（最終バック先頭）が付いたか
    どうかで分け、3着内の実際と見込みを数える。2025/1〜 の検証（その日より前の記録だけで判定）では、次に逃げたときの1着は
    長い目も直近5回も良い選手で見込みの1.30倍、長い目は良いが直近5回が下位4分の1の選手で1.15倍、両方悪い選手で0.96倍。
    「逃げたとき」の数字なので、逃げるかどうかは別に読む必要がある。
  - 役割ごとの調子の印（2026-12-26〜。それまでの「調子」の矢印は、3着内も1着もほぼ市場の見込みどおりだったので画面から外した）。
    2025/1〜 の検証（その日より前の記録だけ・確定オッズ）での、下位2割／真ん中／上位2割の1着（市場の見込みを1とする）：
      先頭 … 逃げた直近5回の3着内が、見込みよりどれだけ多いか（nige の "rm"）      1.00 ／ 1.04 ／ 1.11
      番手 … 番手で走った直近5回の上りが、そのレースの平均より何秒速いか（"agari"） 0.88 ／ 0.95 ／ 1.01
      3番手 … 3番手で走った直近5回の上り（同じ計算）                               0.69 ／ 0.80 ／ 1.03
    単騎は S級で差が無かったので印を付けない。上りの印は「普段より速いか」ではなく「いつも速いか」（地力に近い）。

  - 前受の突っ張り率（mae）：2車以上のラインの先頭として、自分のラインが前受（公式記録のSが付いた）したレースのうち、
    そのまま主導権（公式記録のB＝最終バック先頭）を取った割合。2024/1〜2026/12 の検証（その日より前の記録だけ・前受5回以上）で、
    次に前受したときに主導権を取れなかった割合は、35%以下の選手で63%、35〜45%で50%、55〜65%で30%、75%超で15%（前半・後半とも同じ）。
    主導権を取れなかったときは、市場の想定（番手→先頭など）が崩れて別ラインの目が増える。ただし、この割合だけで別ラインを
    広く買っても回収は85〜90%前後（オッズにかなり織り込まれている）。引いてから巻き返して主導権を取った場合も「取った」に数える。

  - 得点の中身（toku）：競走得点は「レースの格と着順」だけの点で、逃げて2着も付いて行っただけの2着も同じ（docs/tenkai_method.md）。
    そこで直近20走の3着内のうち、流れ込み（最終バック先頭でなく、マークの2着か3着）の割合で印を付ける。基準は2025年の上位・下位4分の1で決め、
    2026年（約8.5万走）で確かめた。同じ得点・同じ位置の選手の見込みを1とした3着内：
      先頭 … 自分で取った S 1.12・A 1.10 ／ 流れ込み S 0.90・A 0.91
      番手 … 自分で取った S 1.14・A 1.10 ／ 流れ込み S 0.94・A 0.93（ラインが主導権を取れないと3着内 S 29%・A 27%、1着 3〜4%）
      単騎 … 自分で取った S 1.32・A 1.28 ／ 流れ込み S 0.96・A 0.82
    3着内のオッズにはほぼ織り込み済み。1着は、番手の流れ込みが市場の見込みの0.90〜0.92倍（2年とも）。買い目を絞る材料で、これだけで買う根拠ではない。

  - 当地成績（tochi）：表示だけで印は付けない。当地でオッズの見込みより来ている上位2割の選手は、次も3着内が見込みの1.02倍
    （2025年・2026年とも。docs/tenkai_method.md）と差が小さいため。

使い方
  python -m ai.power --data <dataブランチ> --date 2026-12-15     # assist/日付.json に power と tenkai を書き足す
  （普段は ai.assist の build_pairs から呼ばれる）

出力（assist/日付.json に追加）
  "power": {race_id: {車番: {"p1", "p3"（今日のメンバーでの1着・3着内の見込み）, "rl"（土台、1500が平均）,
                           "cond"（調子。±45で↑↓、±80で↑↑↓↓）, "mark"（↑↑↑→↓↓↓）, "rl_rk"（レース内の土台の順位）,
                           "kc"（勝ち切り力の点数。記録が少ないと null）, "kw", "ke"（これまでの1着の回数と見込み）,
                           "ev"（節目の印のリスト。例 ["落車明け", "昇級初戦", "45日ぶり", "降級初戦", "地元初日"]）,
                           "nige"（2車以上のラインの先頭だけ。"b"＝逃げたとき・"b5"＝そのうち直近5回・"o"＝逃げなかったとき の
                           [回数, 3着内, 見込み]、"bm"＝長い目の逃げ、"om"＝逃げなかったとき（1 強い / 0 ふつう / -1 弱い）、
                           "rm"＝直近5回の逃げ（1 良い / 0 ふつう / -1 弱い）。記録が少ないと印は null）,
                           "mae"（2車以上のラインの先頭だけ。前受したときの "n"＝回数, "b"＝主導権を取った回数, "r"＝直近5回の [回数, 取った回数],
                           "p"＝回数が少ない人を平均に寄せた割合。5回に満たないと p は null）,
                           "lp"（2車以上のラインの先頭だけ。主導権を取る見込み。計算は ai/lead.py。モデルが無い日は付かない）,
                           "agari"（番手・3番手だけ。"v"＝同じ位置で走った直近5回の上りがレースの平均より何秒速いか、
                           "m"＝1 速い / 0 ふつう / -1 遅い。記録が5回に満たないと無し）,
                           "toku"（得点の中身。先頭・番手・単騎だけ。直近20走の "t"＝3着内, "f"＝そのうち流れ込み, "n"＝走った数,
                           "m"＝1 自分で取った / 0 どちらでもない / -1 流れ込み, "up"＝12走前からの得点の変化。3着内5回未満は無し）,
                           "ks"（2車以上のラインの先頭だけ。その線が同じ売れ方をした過去のレースを、逃げたか・来なかった原因で分けた記録。中身は ai/kuzure.py）,
                           "tochi"（当地＝今日と同じ場の過去2年の成績。ガールズも。今の開催の分は除く。"n"＝走った数, "c"＝[1着, 2着, 3着],
                           "x"＝落車・失格など, "r"＝普段（全部の場）の3着内率, "l"＝当地で最後に走った日））}}}
  "tenkai": {選手名: {役割: {"T": [実際3着内, 見込み, 回数], "F": [...]}}}   T＝ラインの先頭が主導権を取った、F＝取れなかった
"""
import argparse
import collections
import gzip
import itertools
import json
from datetime import date as Date
from pathlib import Path

from . import kuzure, lead

KL, KS = 6.0, 32.0                      # 土台と今の強さの動く速さ
W_RL, W_COND, W_SC = 1.651, 0.792, 10.615   # 1着の見込みの重み（100点あたり。得点は100点あたり）
KC_TOP1, KC_TOP2, KC_LOW2, KC_LOW1 = 1.10, 0.71, -0.81, -1.20   # 勝ち切り力の上位1割・上位2割・下位2割・下位1割の目安
PREF = {'函館': '北海道', '青森': '青森', 'いわき平': '福島', '弥彦': '新潟', '前橋': '群馬', '取手': '茨城', '宇都宮': '栃木', '大宮': '埼玉',
        '西武園': '埼玉', '京王閣': '東京', '立川': '東京', '松戸': '千葉', '千葉': '千葉', '川崎': '神奈川', '平塚': '神奈川', '小田原': '神奈川',
        '伊東': '静岡', '静岡': '静岡', '名古屋': '愛知', '豊橋': '愛知', '岐阜': '岐阜', '大垣': '岐阜', '富山': '富山', '松阪': '三重',
        '四日市': '三重', '福井': '福井', '奈良': '奈良', '向日町': '京都', '和歌山': '和歌山', '岸和田': '大阪', '玉野': '岡山', '広島': '広島',
        '防府': '山口', '高松': '香川', '小松島': '徳島', '高知': '高知', '松山': '愛媛', '小倉': '福岡', '久留米': '福岡', '武雄': '佐賀',
        '佐世保': '長崎', '別府': '大分', '熊本': '熊本'}
SLOPE = 2.43   # 今の強さは土台より振れ幅が大きい（全選手で RS−1500 ≒ 2.43×(RL−1500)）。その分を差し引いて調子にする


def _marks(c):
    return "↑↑" if c >= 80 else "↑" if c >= 45 else "↓↓" if c <= -80 else "↓" if c <= -45 else "→"   # 上下それぞれ約1割・約2割5分


def kachi_add(K, LAST, r):
    """1レース分を勝ち切り力（K: 選手名→[1着の回数, 見込み]）と最後の走（LAST: 選手名→(日付, 着, 級)）に足す"""
    es = r.get("entries") or []
    rank = {y.get("car"): str(y.get("rank") or "") for y in r.get("result") or []}
    for e in es:
        LAST[e["name"]] = (r["date"], rank.get(e["car"], ""), e.get("class") or "")
    n = len(es)
    v = ((r.get("odds") or {}).get("3連単") or {}).get("v") or []
    if n < 5 or len(v) != n * (n - 1) * (n - 2):
        return
    p1 = collections.Counter()
    s = 0.0
    for (a, _, _), o in zip(itertools.permutations(range(1, n + 1), 3), v):
        if o and o > 0:
            p1[a] += 1 / o
            s += 1 / o
    if not s:
        return
    for e in es:
        k = K.setdefault(e["name"], [0, 0.0])
        k[0] += rank.get(e["car"]) == "1"
        k[1] += p1[e["car"]] / s


def nige_add(N, r):
    """1レース分を、ラインの先頭（2車以上）の「逃げたとき／逃げなかったとき」の記録に足す。
    N: 選手名 → {"b": [(3着内, 見込み), ...], "o": [...]}（古い順）"""
    es = r.get("entries") or []
    n = len(es)
    v = ((r.get("odds") or {}).get("3連単") or {}).get("v") or []
    res = {y.get("car"): y for y in r.get("result") or []}
    bcar = next((c for c, y in res.items() if "B" in (y.get("sb") or "")), None)
    name = {e["car"]: e["name"] for e in es}
    heads = [L[0] for L in (r.get("line") or {}).get("lines") or [] if len(L) > 1 and L[0] in name]
    if bcar is None or not heads or n < 5 or max(name) > n or len(v) != n * (n - 1) * (n - 2):
        return   # 最終バック先頭の記録が無い、欠車で車番が飛ぶ、オッズが無いレースは数えない
    p3 = collections.Counter()
    s = 0.0
    for k, o in zip(itertools.permutations(range(1, n + 1), 3), v):
        if o and o > 0:
            s += 1 / o
            for c in k:
                p3[c] += 1 / o
    if not s:
        return
    for c in heads:
        hit = int(str((res.get(c) or {}).get("rank")) in ("1", "2", "3"))
        N.setdefault(name[c], {"b": [], "o": []})["b" if c == bcar else "o"].append((hit, p3[c] / s))


def nige_view(x):
    """記録 → 画面用。長い目の印は直近5回を除いた分で付ける（検証と同じ）。基準はどれも上位・下位2割"""
    if not x:
        return None
    tot = lambda a: [len(a), sum(h for h, _ in a), round(sum(p for _, p in a), 1)]
    avg = lambda a: sum(h - p for h, p in a) / len(a)
    mark = lambda z, hi, lo: 1 if z >= hi else -1 if z <= lo else 0
    b, o = x["b"], x["o"]
    ok = len(b) >= 15
    return {"b": tot(b), "b5": tot(b[-5:]), "o": tot(o),
            "bm": mark(avg(b[:-5]), 0.16, 0.03) if ok else None,
            "rm": mark(avg(b[-5:]), 0.26, -0.07) if len(b) >= 5 else None,
            "om": mark(avg(o), 0.0, -0.12) if len(o) >= 15 else None}


def mae_add(F, r):
    """1レース分を、前受したラインの先頭（2車以上）が主導権を取ったかの記録に足す。F: 選手名 → [1か0, ...]（古い順）"""
    s = [y.get("car") for y in r.get("result") or [] if "S" in (y.get("sb") or "")]
    b = [y.get("car") for y in r.get("result") or [] if "B" in (y.get("sb") or "")]
    if len(s) != 1 or len(b) != 1:
        return
    L = next((l for l in (r.get("line") or {}).get("lines") or [] if s[0] in l), None)
    e = next((e for e in r.get("entries") or [] if L and e["car"] == L[0]), None) if L and len(L) > 1 else None
    if e:
        F.setdefault(e["name"], []).append(int(b[0] == L[0]))


def mae_rate(a):
    """前受の突っ張り率。回数が少ない人は全体の平均（55%）に寄せる。5回未満は None"""
    return round((sum(a) + 5.5) / (len(a) + 10), 3) if a and len(a) >= 5 else None


AGARI = {"番手": (0.18, -0.01), "3番手": (0.19, -0.03)}   # 上りの印の基準（速い, 遅い）。それぞれの位置の上位・下位2割


def agari_add(G, r):
    """1レース分の上り（最後の半周）を、選手名 → [(位置, レースの平均より何秒速いか), ...]（古い順）に足す"""
    lap = {y.get("car"): y["last_lap"] for y in r.get("result") or [] if isinstance(y.get("last_lap"), (int, float)) and 8 < y["last_lap"] < 16}
    if len(lap) < 5:
        return
    mean = sum(lap.values()) / len(lap)
    role = {c: "単騎" if len(L) == 1 else ("先頭", "番手", "3番手")[min(j, 2)]
            for L in (r.get("line") or {}).get("lines") or [] for j, c in enumerate(L)}
    for e in r.get("entries") or []:
        if e["car"] in lap:   # 1走だけの大きなずれ（落車のあおりなど）に引っ張られないよう ±1.5秒で打ち切る
            G.setdefault(e["name"], []).append((role.get(e["car"], "単騎"), max(-1.5, min(1.5, mean - lap[e["car"]]))))


def agari_view(x, role):
    """今日の位置（番手・3番手）と同じ位置で走った、直近の上り5回の平均と印。記録が少なければ None"""
    if not x or role not in AGARI or len(x) < 8:
        return None
    a = [v for ro, v in x[-18:] if ro == role][-5:]
    if len(a) < 5:
        return None
    v = sum(a) / 5
    hi, lo = AGARI[role]
    return {"v": round(v, 2), "m": 1 if v >= hi else -1 if v <= lo else 0}


def kachi_score(k):
    """[1着の回数, 見込み] → 点数（見込みの合計が3回未満は None）"""
    if not k or k[1] < 3:
        return None
    return (k[0] - k[1]) / (k[1] + 2) ** 0.5


def events(e, r, LAST, today):
    """節目の印（前走の落車・失格、昇級・降級の初戦、久しぶり、地元の初日）"""
    out = []
    last = LAST.get(e["name"])
    cls = e.get("class") or ""
    if last:
        d0, rk, c0 = last
        if rk in ("落", "失"):
            out.append("落車明け" if rk == "落" else "失格明け")
        if c0[:1] == "A" and cls[:1] == "S":
            out.append("昇級初戦")
        if c0[:1] == "S" and cls[:1] == "A":
            out.append("降級初戦")
        gap = (Date.fromisoformat(today) - Date.fromisoformat(d0)).days
        if gap >= 30:
            out.append(f"{gap}日ぶり")
    pref = (e.get("pref") or "").replace("県", "").replace("府", "").replace("都", "")
    if pref and PREF.get(r.get("venue")) == pref and str(r.get("race_id", ""))[10:12] == "01":
        out.append("地元初日")
    return out


# 得点の中身の印の基準：3着内のうち流れ込みの割合が（以下なら「自分で取った」, 以上なら「流れ込み」）。2025年の上位・下位4分の1で決めた
TOKU = {"S": {"先頭": (0.08, 0.30), "番手": (0.375, 0.70), "単騎": (0.26, 0.66)},
        "A": {"先頭": (0.07, 0.33), "番手": (0.45, 0.75), "単騎": (0.33, 0.75)}}
TOKU_N, TOKU_MIN = 20, 5    # 直近何走を見るか、印を付けるのに必要な3着内の回数


def toku_add(T, r):
    """1レース分の着の取り方を、選手名 → [(3着内か, 流れ込みか, 競走得点), ...]（古い順）に足す。
    流れ込み＝B（最終バック先頭）が付いていない、決まり手がマーク（ク）の2着と、3着。逃げ・捲り・差しと、主導権を取って残った着は含めない"""
    res = {y.get("car"): y for y in r.get("result") or []}
    for e in r.get("entries") or []:
        y = res.get(e["car"])
        if not y:
            continue
        rk, t3 = str(y.get("rank")), str(y.get("rank")) in ("1", "2", "3")
        flow = t3 and "B" not in (y.get("sb") or "") and (y.get("kimarite") == "ク" or rk == "3")
        T.setdefault(e["name"], []).append((int(t3), int(flow), e.get("score")))


def toku_view(x, role, cls, score=None):
    """直近20走の3着内の取り方 → {"t": 3着内, "f": そのうち流れ込み, "n": 走った数, "m": 1 自分で取った / 0 どちらでもない / -1 流れ込み,
    "up": 12走前からの得点の変化}。3着内が5回に満たない・3番手（ほとんどが流れ込みで差が無い）は None"""
    if not x or role not in TOKU.get(cls, {}):
        return None
    a = x[-TOKU_N:]
    t, f = sum(v[0] for v in a), sum(v[1] for v in a)
    if len(a) < 15 or t < TOKU_MIN:
        return None
    lo, hi = TOKU[cls][role]
    old = x[-12][2] if len(x) >= 12 else None
    up = round(score - old, 1) if score and old else None
    return {"t": t, "f": f, "n": len(a), "m": 1 if f / t <= lo else -1 if f / t >= hi else 0, "up": up}


DOWN = ("落", "失", "故", "棄")   # 落車・失格・故障・棄権（出走表の「着外」にはこれも含まれるので、分けて数える）


def tochi_add(C, r):
    """1レース分の着を、選手名 → [(日付, 場コード, 開催（race_id の先頭10桁）, 着 "1"〜"9" か "×"), ...]（古い順）に足す。欠場は数えない"""
    rid = str(r["race_id"])
    rk = {y.get("car"): str(y.get("rank") or "") for y in r.get("result") or []}
    for e in r.get("entries") or []:
        k = rk.get(e["car"], "")
        if k.isdigit() or k[:1] in DOWN:
            C.setdefault(e["name"], []).append((r["date"], rid[:2], rid[:10], k if k.isdigit() else "×"))


def tochi_view(x, rid, d):
    """当地（今日と同じ場）の過去2年の成績。今の開催（今節）の分は画面に別にあるので除く。
    → {"n": 走った数, "c": [1着, 2着, 3着], "x": 落車・失格など, "r": 普段（全部の場）の3着内率, "l": 当地で最後に走った日}"""
    since = f"{int(d[:4]) - 2}{d[4:]}"
    a = [v for v in x or [] if v[0] >= since and v[2] != rid[:10]]
    h = [v for v in a if v[1] == rid[:2]]
    t3 = sum(v[3] in ("1", "2", "3") for v in a)
    return {"n": len(h), "c": [sum(v[3] == q for v in h) for q in ("1", "2", "3")], "x": sum(v[3] == "×" for v in h),
            "r": round(t3 / len(a), 3) if a else None, "l": h[-1][0] if h else None}


def ratings(data, until, ix=None):
    """until より前の全レースから、選手ごとの土台・今の強さ・走った数と、展開別の成績を作る。
    ix に辞書を渡すと、選手名 → 走ったレース（古い順）を入れて返す（ai/kuzure.py が使う）"""
    data = Path(data)
    races, allr, TC = [], [], {}
    for f in sorted((data / "races").glob("*/*.jsonl.gz")):
        if f.name[:10] >= until:
            continue
        for line in gzip.open(f, "rt", encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if not r.get("result"):
                continue
            tochi_add(TC, r)   # 当地成績だけはガールズも数える
            if "ガールズ" in r.get("race_type", ""):
                continue
            es = r.get("entries") or []
            allr.append(r)   # 勝ち切り力と最後の走は、落車が多くて強さの計算から外すレースも含めて数える（落車明けを見落とさないため）
            fin = {y.get("car"): int(y["rank"]) for y in r["result"] if str(y.get("rank", "")).isdigit()}
            if len(es) < 5 or len(fin) < len(es) - 1:
                continue
            races.append((r["date"], r["race_id"], [(e["name"], fin.get(e["car"], 9)) for e in es], r))
    races.sort(key=lambda x: (x[0], x[1]))
    RL = collections.defaultdict(lambda: 1500.0)
    RS = collections.defaultdict(lambda: 1500.0)
    NR = collections.Counter()
    ten = collections.defaultdict(lambda: collections.defaultdict(lambda: {"T": [0, 0.0, 0], "F": [0, 0.0, 0]}))
    LH = lead.new_hist()   # 主導権の見込み（ai/lead.py）に使う、先頭で走った回数と主導権を取った回数
    NG, AG, MF, TK = {}, {}, {}, {}   # 逃げたとき・逃げなかったときの記録、上りの記録、前受したときに主導権を取ったかの記録、着の取り方
    KC, LAST = {}, {}   # 勝ち切り力と最後の走（K は下の強さの計算で使う名前なので別名にする）
    for r in sorted(allr, key=lambda x: (x["date"], x["race_id"])):
        kachi_add(KC, LAST, r)
        nige_add(NG, r)
        agari_add(AG, r)
        mae_add(MF, r)
        toku_add(TK, r)
        lead.hist_add(LH, r)
        if ix is not None:
            for e in r.get("entries") or []:
                ix.setdefault(e["name"], []).append(r)
    for dt, rid, es, r in races:
        m = len(es) - 1
        dl, ds = collections.Counter(), collections.Counter()
        for (na, fa), (nb, fb) in itertools.combinations(es, 2):
            if fa == fb:
                continue
            sa = 1.0 if fa < fb else 0.0
            for R, dd, K in ((RL, dl, KL), (RS, ds, KS)):
                ea = 1 / (1 + 10 ** ((R[nb] - R[na]) / 400))
                dd[na] += K * (sa - ea) / m
                dd[nb] -= K * (sa - ea) / m
        for k, v in dl.items():
            RL[k] += v
        for k, v in ds.items():
            RS[k] += v
        for n, _ in es:
            NR[n] += 1
        if dt < "2025-01-01":
            continue
        # 展開別：オッズから3着内の見込みを出し、主導権あり／なしで実際と比べる
        n = len(r["entries"])
        v = ((r.get("odds") or {}).get("3連単") or {}).get("v") or []
        if len(v) != n * (n - 1) * (n - 2):
            continue
        p3 = collections.Counter()
        s = 0.0
        for (a, b, c), o in zip(itertools.permutations(range(1, n + 1), 3), v):
            if o and o > 0:
                q = 1 / o
                s += q
                p3[a] += q
                p3[b] += q
                p3[c] += q
        if not s:
            continue
        sb = {y.get("car"): (y.get("sb") or "") for y in r["result"]}
        rk = {y.get("car"): y.get("rank") for y in r["result"]}
        name = {e["car"]: e["name"] for e in r["entries"]}
        for L in (r.get("line") or {}).get("lines") or []:
            got = "T" if "B" in sb.get(L[0], "") else "F"
            for j, c in enumerate(L):
                if c not in name:
                    continue
                role = "単騎" if len(L) == 1 else ["先頭", "番手", "3番手"][min(j, 2)]
                t = ten[name[c]][role][got]
                t[0] += str(rk.get(c)) in ("1", "2", "3")
                t[1] += p3[c] / s
                t[2] += 1
    return RL, RS, NR, ten, KC, LAST, NG, AG, MF, LH, TK, TC


def race_power(entries, RL, RS, NR, K=None, LAST=None, r=None, today=None):
    """今日のメンバーでの1着・3着内の見込み（3着内は1着の見込みを順に当てはめて計算）"""
    import math
    sc = [e.get("score") or 0 for e in entries]
    msc = sum(sc) / len(sc)
    rl = {e["car"]: RL[e["name"]] if NR[e["name"]] else 1500.0 for e in entries}
    cd = {e["car"]: (RS[e["name"]] - 1500 - SLOPE * (RL[e["name"]] - 1500)) if NR[e["name"]] else 0.0 for e in entries}
    mrl = sum(rl.values()) / len(rl)
    u = {e["car"]: W_RL * (rl[e["car"]] - mrl) / 100 + W_COND * cd[e["car"]] / 100 + W_SC * ((e.get("score") or msc) - msc) / 100
         for e in entries}
    mx = max(u.values())
    w = {c: math.exp(x - mx) for c, x in u.items()}
    tot = sum(w.values())
    p1 = {c: x / tot for c, x in w.items()}
    p3 = collections.Counter()
    cars = list(p1)
    # 2着・3着は差が縮まりやすいので、1着の見込みを0.8乗してから当てはめる（そのままだと強い選手の3着内が出すぎる）
    q8 = {c: p1[c] ** 0.8 for c in cars}
    for a, b, c in itertools.permutations(cars, 3):
        pa = p1[a]
        pb = q8[b] / (sum(q8.values()) - q8[a])
        pc = q8[c] / (sum(q8.values()) - q8[a] - q8[b])
        q = pa * pb * pc
        p3[a] += q
        p3[b] += q
        p3[c] += q
    order = sorted(cars, key=lambda c: -rl[c])
    return {str(c): {"p1": round(p1[c], 4), "p3": round(p3[c], 4), "rl": round(rl[c]), "cond": round(cd[c]),
                     "mark": _marks(cd[c]) if NR[next(e["name"] for e in entries if e["car"] == c)] >= 20 else "—",
                     "rl_rk": order.index(c) + 1, **_kc(next(e for e in entries if e["car"] == c), K, LAST, r, today)} for c in cars}


def _kc(e, K, LAST, r, today):
    if K is None:
        return {}
    k = K.get(e["name"])
    sc = kachi_score(k)
    return {"kc": round(sc, 2) if sc is not None else None, "kw": k[0] if k else 0, "ke": round(k[1], 1) if k else 0,
            "ev": events(e, r or {}, LAST, today) if today else []}


def build(data, d, todays):
    """今日のレースの戦力と、出走選手の展開別成績を返す"""
    ix = {}
    RL, RS, NR, ten, K, LAST, NG, AG, MF, LH, TK, TC = ratings(data, d.isoformat(), ix)
    try:   # 主導権の見込み。モデルが無い・その日より後の結果で学習したモデルしか無いときは付けない
        LM = lead.load(data, d)
    except Exception as e:
        print(f"! 主導権の見込みのモデルを読めない {e}", flush=True)
        LM = None
    names = {e["name"] for r in todays for e in r.get("entries", [])}
    power = {r["race_id"]: race_power(r["entries"], RL, RS, NR, K, LAST, r, d.isoformat()) for r in todays if r.get("entries")}
    for r in todays:
        for e in r.get("entries") or []:   # 当地の過去2年の成績
            if str(e["car"]) in power.get(r["race_id"], {}):
                power[r["race_id"]][str(e["car"])]["tochi"] = tochi_view(TC.get(e["name"]), str(r["race_id"]), d.isoformat())
        for L in r.get("lines") or (r.get("line") or {}).get("lines") or []:
            e = next((e for e in r.get("entries") or [] if e["car"] == L[0]), None) if len(L) > 1 else None
            x = nige_view(NG.get(e["name"])) if e else None
            pw = power.get(r["race_id"], {})
            if x and str(e["car"]) in pw:
                pw[str(e["car"])]["nige"] = x
            m = MF.get(e["name"]) if e else None
            if m and str(e["car"]) in pw:
                pw[str(e["car"])]["mae"] = {"n": len(m), "b": sum(m), "r": [len(m[-5:]), sum(m[-5:])], "p": mae_rate(m)}
            for j, c in enumerate(L[1:]):
                e = next((e for e in r.get("entries") or [] if e["car"] == c), None)
                y = agari_view(AG.get(e["name"]), "番手" if j == 0 else "3番手") if e else None
                if y and str(c) in pw:
                    pw[str(c)]["agari"] = y
            cls = "S" if any(str(e.get("class") or "").startswith("S") for e in r.get("entries") or []) else "A"
            for j, c in enumerate(L):   # 得点の中身（自分で取ったか、流れ込みか）
                e = next((e for e in r.get("entries") or [] if e["car"] == c), None)
                role = "単騎" if len(L) == 1 else ("先頭", "番手", "3番手")[min(j, 2)]
                y = toku_view(TK.get(e["name"]), role, cls, e.get("score")) if e else None
                if y and str(c) in pw:
                    pw[str(c)]["toku"] = y
        if LM is not None and "ガールズ" not in (r.get("race_type") or "") and r.get("entries"):
            try:
                for c, p in lead.predict(LM, r, LH).items():
                    if str(c) in power.get(r["race_id"], {}):
                        power[r["race_id"]][str(c)]["lp"] = p
            except Exception as e:   # 1レースの失敗で全体を止めない
                print(f"! 主導権の見込みに失敗 {r['race_id']} {e}", flush=True)
    try:   # 人気の買い目が来なくなる原因（ai/kuzure.py）。作れなくても、ほかの項目は出す
        for rid, x in kuzure.build(ix, todays).items():
            for c, v in x.items():
                if c in power.get(rid, {}):
                    power[rid][c]["ks"] = v
    except Exception as e:
        print(f"! 来なくなる形の作成に失敗 {type(e).__name__} {e}", flush=True)
    tk = {n: {role: {k: [v[0], round(v[1], 2), v[2]] for k, v in x.items()} for role, x in ten[n].items()} for n in names if n in ten}
    return power, tk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=".")
    ap.add_argument("--date", default=None)
    a = ap.parse_args()
    d = Date.fromisoformat(a.date) if a.date else Date.today()
    live = json.loads(gzip.open(Path(a.data) / "live" / f"{d}.json.gz", "rt", encoding="utf-8").read())
    power, tk = build(a.data, d, live["races"])
    p = Path(a.data) / "assist" / f"{d}.json"
    out = json.loads(p.read_text()) if p.exists() else {"date": d.isoformat()}
    out["power"], out["tenkai"] = power, tk
    p.write_text(json.dumps(out, ensure_ascii=False))
    print("戦力を保存", p, len(power), "レース", flush=True)


if __name__ == "__main__":
    main()
