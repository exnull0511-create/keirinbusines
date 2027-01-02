"""今ある情報を全部つないだ展開予想で、50〜200倍の目を選ぶ（締切3〜4分前に予想アシストへ出す。Shotaさんの依頼、2027-01-02 から）

ねらい
  展開はライン同士の力比べ（Shotaさんの整理）。「どの線が逃げるか」と「その線が逃げたら誰が残り、差し、捲るか」を、
  戦ったことのない相手とも比べられる力（相手の強さ込み）で見積もり、市場が安く見ている展開の50〜200倍の目を買う。
  過去（7車・2024〜2026・確定オッズ・学んでいない年で採点）の回収は約107%（偶然の幅99〜115%。200倍以上を外す線を同じ期間で決めたので良く出やすい。外す前は101%）。
  実際に買える締切3分前のオッズ41日では、画面と同じ条件で90%（54〜126%、当たり31本。200倍以上を外す前は84%）。
  **まだ勝てるとは確かめられていない**。根拠と数字は docs/tenkai_method.md の「今ある情報を全部つないだ予想」。

計算
  土台 … ai/tenkai_buy.py の「逃げる見込み」と「その線が逃げたときの目の出やすさ」（表は models/tenkai_buy.json）
  足す情報（どれも前日までの結果だけ）
    力比べ … 選手ごとに、逃げて粘る力・追って抜く力・番手から差す力・番手に差されない力・番手で別の線に負けない力・全体の力。
              勝った相手が強いほど大きく上がるので、直接戦っていない選手どうしも比べられる（RATE）
    取り合い … 先頭どうしで、どちらが逃げる線になったかの力（逃げる見込みに足す）
    上がりタイムの速さ、勝率、今節の前日までの走り、記者の評価と印、バンク（333・500）
選び方（ai/tenkai_buy.py の choose と同じ）
  うちの逃げる見込みが市場の1.2倍以上の展開のうち、50〜300倍で見込み×オッズ1.05以上の目（5点まで）の平均が1.1以上のものを1つだけ。無ければ出さない。
  金額の目安は「傷」の数で 0個＝300円、1個＝200円、2個以上＝買わない（0円。画面に出さない）
  200倍以上の目は買わない（0円。2027-01-02 に Shotaさんと決めた。3年とも見込みほど当たらず回収72%）。選び方は変えず、選んだあとで外す。
  外した目も "t" に残すので、外さなかった場合と比べられる。

使い方
  python -m ai.tenkai_all train --data data     # 重みを作る（約5分）。学んでいない年での成績も出す
  python -m ai.tenkai_all day --data data --date YYYY-MM-DD   # その日の記録済みオッズ（odds_ts）で判定を試す（保存しない）
  当日の判定は collector/watch.py の notify_zen が呼ぶ

保存先（data ブランチ）
  models/tenkai_all.json            {"until", "races", "w"（目の出やすさの重み 3着分×材料）, "run"（逃げる見込みの重み）, "state"（until までの選手の力と記録）}
  paper_stack/yosou/YYYY-MM-DD.jsonl   監視が締切前に判定した分（1行1レース。締切前に書く。見送りは "t" が空か、全部0円）
     {"race_id", "label", "date", "venue", "race_no", "cls", "at"（判定した時刻）, "min"（締切何分前）, "s"（オッズの逆数の合計）, "line"（逃げると見た線）, "p"（うちの逃げる見込み）, "m"（市場の逃げる見込み）,
      "ev", "top": [[その線が逃げたときに1着になりやすい車番, 見込み], ...3人], "t": [[目, オッズ, うちの見込み, [傷の番号], 金額の目安], ...]}
  paper_stack/summary.json の "zen"   出した目の成績 {"start", "days", "seen"（判定したレース数）, "b3"（形は ai/tenkai_buy.py と同じ）, "firm"（「逃げが固い」の分だけ）, "list"（新しい当たり10本）}。集計は ai/stack.py から毎朝
"""
import argparse
import collections
import gzip
import json
import math
from datetime import date, timedelta
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from ai import tenkai_buy as tb

TOP = 200                 # この倍率以上の目は買わない
FIRM = 0.75               # うちの逃げる見込みがこれ以上なら、画面に「逃げが固い」の印を付ける（docs/assist.html の kqFirm と同じ）
UNTIL = "2026-12-31"      # 重みを学んだ期間の終わり
START = "2027-01-03"      # 成績を数え始める日（1/2 は夕方から出し始めたので数えない）
P, N = tb.P, tb.N
MARK = {"◎": 5, "○": 4, "×": 3, "▲": 3, "△": 2, "注": 1}
BANK3 = {"前橋", "松戸", "千葉", "小田原", "伊東", "富山", "奈良", "防府"}
BANK5 = {"宇都宮", "大宮", "高知"}


def yen(marks, v):
    """1点の金額の目安（傷の番号の一覧と、オッズから）"""
    return tb.STAKE.get(len(marks), 0) if v < TOP else 0


# ---- レースから、選手の記録に使う分を取り出す ----
def extra(r):
    """並びやオッズが無くても使う分（上がり・今節の走り・記者の評価など）。対象外は None"""
    ent = r.get("entries") or []
    if not 6 <= len(ent) <= 9 or "ガールズ" in (r.get("race_type") or ""):
        return None
    return {"id": r["race_id"], "d": r["date"], "ve": r.get("venue"),
            "e": [(e["car"], e["name"], e.get("evaluation"), MARK.get(e.get("mark") or "", 0), e.get("win_rate") or 0) for e in ent],
            "res": {y["car"]: (int(y["rank"]) if str(y.get("rank", "")).isdigit() else 9, y.get("last_lap")) for y in r.get("result") or []}}


def _day(f):
    """1日分 → [(軽い形 か None, extra)]（レース番号順）"""
    out = []
    for line in gzip.open(f, "rt", encoding="utf-8"):
        try:
            r = json.loads(line)
            x = extra(r)
            if x:
                out.append((tb.light(r), x))
        except (ValueError, KeyError, TypeError) as e:
            print(f"! 読めないレースを飛ばす {Path(f).name} {e}", flush=True)
    return sorted(out, key=lambda t: t[1]["id"])


# ---- 選手の力と記録（その日より前の結果だけ） ----
def _sg(z):
    return 1 / (1 + math.exp(-max(min(z, 20), -20)))


class Riders:
    """r＝力6つ：0 逃げて粘る 1 追って抜く 2 番手から差す 3 逃げて番手に差されない 4 番手で別の線に負けない 5 全体。c＝その経験数
    t＝取り合いの力と経験数、a＝上がりの速さの積み重ね、m＝今節の前日までの走り [(開催, 着, 上がり), ...]"""

    def __init__(self, s=None):
        s = s or {}
        self.r = collections.defaultdict(lambda: [0.0] * 6, s.get("r", {}))
        self.c = collections.defaultdict(lambda: [0] * 6, s.get("c", {}))
        self.t = collections.defaultdict(lambda: [0.0, 0], s.get("t", {}))
        self.a = collections.defaultdict(lambda: [0.0, 0.0], s.get("a", {}))
        self.m = {k: [tuple(z) for z in v] for k, v in s.get("m", {}).items()}
        self.duel, self.grab, self.runs = [], [], []

    def dump(self):
        f = lambda x: [round(v, 4) for v in x]
        return {"r": {k: f(v) for k, v in sorted(self.r.items())}, "c": {k: v for k, v in sorted(self.c.items())}, "t": {k: f(v) for k, v in sorted(self.t.items())},
                "a": {k: f(v) for k, v in sorted(self.a.items())}, "m": {k: v for k, v in sorted(self.m.items())}}

    def day(self):
        """次の日の朝にする（それまでに add した結果を足す）"""
        R, C = self.r, self.c
        for a, i, b, j, w, c0 in self.duel:   # a が i の力、b が j の力で当たり、a が先着したら w=1
            e = w - _sg(c0 + R[a][i] - R[b][j])
            R[a][i] += (.35 / (1 + C[a][i] / 12) + .05) * e
            R[b][j] -= (.35 / (1 + C[b][j] / 12) + .05) * e
            C[a][i] += 1
            C[b][j] += 1
        for k, e in self.grab:
            self.t[k][0] += (.5 / (1 + self.t[k][1] / 10) + .06) * e
            self.t[k][1] += 1
        for k, mt, rank, g in self.runs:
            if g is not None:
                self.a[k] = [self.a[k][0] * .93 + g, self.a[k][1] * .93 + 1]
            self.m[k] = [z for z in self.m.get(k, []) if z[0] == mt][-3:] + [(mt, rank, g)]
        self.duel, self.grab, self.runs = [], [], []

    def feat(self, o, x):
        """今日のレース → 車番順の材料 (7, 16)：力6つ、経験数、取り合い、今節の走り4つ、上がり、（評価・印・勝率は今日の出走表）"""
        f, mt = np.zeros((o["n"], 16), np.float32), x["id"][:10]
        ev = [z[2] for z in x["e"] if isinstance(z[2], (int, float))]
        em = float(np.mean(ev)) if ev else 0.0
        for c, k, e, mk, wr in x["e"]:
            q, a = [z for z in self.m.get(k, []) if z[0] == mt], self.a.get(k, (0, 0))
            last = q[-1][2] if q and q[-1][2] is not None else None
            f[c - 1] = [*self.r.get(k, [0] * 6), sum(self.c.get(k, [0])[:3]), self.t.get(k, (0, 0))[0],
                        sum(z[1] <= 3 for z in q) - .43 * len(q), sum(z[1] == 1 for z in q) - .14 * len(q), last is not None, last or 0,
                        np.clip(a[0] / (a[1] + 3), -1, 1) * 3, ((e if isinstance(e, (int, float)) else em) - em) / 3, mk / 5, wr / 20]
        return f

    def add(self, o, x):
        """結果の出たレースを、次の日の分として積む"""
        laps = [z[1] for z in x["res"].values() if z[1]]
        mean = float(np.mean(laps)) if len(laps) >= 5 else None
        for c, k, *_ in x["e"]:
            z = x["res"].get(c)
            if z:
                self.runs.append((k, x["id"][:10], z[0], float(np.clip(mean - z[1], -1, 1)) if mean and z[1] else None))
        if not o:
            return
        nm, rk = {c: e["name"] for c, e in o["e"].items()}, o["rk"]
        g = lambda c: rk.get(c, 99)
        bl = next((l for l in o["L"] if o["B"] in l), None) if o["B"] else None
        if bl:
            x0 = bl[0]
            for l in o["L"]:
                if l is bl:
                    continue
                y = l[0]
                if y in rk or x0 in rk:
                    self.duel.append((nm[y], 1, nm[x0], 0, float(g(y) < g(x0)), -.9))
                if len(bl) > 1 and (y in rk or bl[1] in rk):
                    self.duel.append((nm[bl[1]], 4, nm[y], 1, float(g(bl[1]) < g(y)), .9))
            if len(bl) > 1 and (bl[1] in rk or x0 in rk):
                self.duel.append((nm[bl[1]], 2, nm[x0], 3, float(g(bl[1]) < g(x0)), -.1))
            H = [l for l in o["L"] if len(l) > 1]
            if len(H) > 1 and bl in H:
                v = np.array([self.t.get(nm[l[0]], (0, 0))[0] for l in H])
                p = np.exp(v - v.max())
                p /= p.sum()
                self.grab += [(nm[l[0]], float((l is bl) - q)) for l, q in zip(H, p)]
        w = [c for c in nm if c in rk]
        for i, a in enumerate(w):
            for b in w[i + 1:]:
                self.duel.append((nm[a], 5, nm[b], 5, float(g(a) < g(b)), 0.0))


# ---- 材料 → 「この線が逃げたら」の目の出やすさへの足し引き ----
def block(D, S, sc, bank, j):
    """線 j が逃げるとしたときの選手ごとの材料 (レース, 7, 材料の数)。S＝Riders.feat、sc＝得点、bank＝(333か, 500か)"""
    n, a = len(j), np.arange(len(j))
    ln, ro, X = D["ln"].astype(int), D["ro"].astype(int), D["X"]
    has, sen = D["sz"] > 0, X[..., 0]
    hd = np.stack([((ln == k) & (ro == 0)).argmax(1) for k in range(tb.M)], 1)
    b = np.stack([((ln == k) & (ro == 1)).argmax(1) for k in range(tb.M)], 1)[a, j]
    x = hd[a, j]
    sc = ((sc - sc.mean(1, keepdims=True)) / 5).clip(-3, 3)
    G = (S[..., 5] - S[..., 5].mean(1, keepdims=True)).clip(-4, 4)
    M, run = S[..., 1], ln == j[:, None]
    oth = ((ro == 0) | (ro == 3)) & ~run
    gap = M - S[a, x, 0][:, None]                       # 追う側の抜く力 − 逃げる先頭の粘る力
    mg = np.where(oth, gap, -9).max(1)
    mg = np.where(mg < -8, 0, mg)[:, None]
    se = np.where(oth, 1 / (1 + np.exp(-np.clip(gap * 1.5 - 1, -9, 9))), 0).sum(1)[:, None]
    ds, dsc = (S[a, b, 2] - S[a, x, 3])[:, None], (sc[a, b] - sc[a, x])[:, None]
    db = (S[a, b, 4] - np.where(oth, M, -9).max(1).clip(-5, 5))[:, None]
    riv = ((sen * has).sum(1) - sen[a, j])[:, None] / 2
    L = np.clip(ln, 0, 4)
    own = hd[a[:, None], L]                             # その選手の線の先頭
    gl = np.where(ln >= 0, gap[a[:, None], own], 0)
    m0, m1, m2, m3, m4, m5, m6 = run & (ro == 0), run & (ro == 1), run & (ro == 2), oth & (ro == 0), ~run & (ro == 1), ~run & (ro == 2), ro == 3
    F = [m0 * -mg, m0 * -se, m0 * -ds, m0 * -dsc, m0 * G, m0 * riv, m0 * sc,
         m1 * ds, m1 * -mg, m1 * db, m1 * dsc, m1 * G, m1 * riv, m1 * sc, m2 * G, m2 * -mg,
         m3 * gap, m3 * (gap - mg), m3 * G, m3 * sc,
         m4 * gl, m4 * (S[..., 2] - S[a[:, None], own, 3]), m4 * G, m4 * (sc - sc[a[:, None], own]), m5 * (G + gl) / 2, m6 * gap, m6 * G]
    grp = (m0, m1, m3, m2 | m4 | m5, m6)
    for k in range(8, 16):                              # 今節の走り4つ、上がり、評価、印、勝率
        v = S[..., k] if k < 12 else S[..., k] - S[..., k].mean(1, keepdims=True)
        F += [q * v for q in grp]
    for k in (0, 1):                                    # バンク
        F += [q * bank[:, k][:, None] for q in (m0, m1, m3, m4 | m5, m6)]
    return np.stack(F, -1).astype(np.float32)


def apply(Q, F, w):
    """市場と役割から出した目の確率 Q に、選手の材料 F を重み w で足し引き"""
    u = np.log(np.maximum(Q, 1e-9))
    for k in range(3):
        u = u + (F @ w[k])[:, P[:, k]]
    return tb.norm(u)


I1 = np.eye(N, dtype=np.float32)[P]


def fit(Q, F, y, l2=30.0, rounds=4, cap=6000):
    """重みを学ぶ（1着・2着・3着の選手ごとに材料の数だけ）"""
    n, K = len(y), F.shape[2]
    w, a = np.zeros((3, K), np.float32), np.arange(n)
    hs = np.sort(np.random.default_rng(0).choice(n, min(cap, n), replace=False))
    for t in range(rounds):
        p = apply(Q, F, w)
        g = np.concatenate([(F[a, P[y, k]] - np.einsum("nc,ncf->nf", p @ I1[:, k], F)).sum(0) for k in range(3)])
        if t < 3:
            H = np.zeros((3 * K, 3 * K))
            for s in np.array_split(hs, max(1, len(hs) // 1000)):
                Z, ps = np.concatenate([F[s][:, P[:, k]] for k in range(3)], 2), p[s].astype(np.float32)
                mu = np.einsum("nc,ncf->nf", ps, Z)
                Z = (Z * np.sqrt(ps)[..., None]).reshape(-1, 3 * K)
                H += Z.T @ Z - mu.T @ mu
            H *= n / len(hs)
        w = w + np.linalg.solve(H + l2 * np.eye(3 * K), g - l2 * w.ravel()).reshape(3, K).astype(np.float32)
    return w


def run_block(D, S, bank, pj):
    """どの線が逃げるかに足す材料 (レース, 4, 12)"""
    a, ok = np.arange(len(pj))[:, None], D["sz"][:, :4] > 0
    ln, ro, sen = D["ln"].astype(int), D["ro"].astype(int), D["X"][:, :4, 0]
    hd = np.stack([((ln == k) & (ro == 0)).argmax(1) for k in range(4)], 1)
    h = S[a, hd]
    el = h[..., 7] - (h[..., 7] * ok).sum(1, keepdims=True) / np.maximum(ok.sum(1, keepdims=True), 1)
    F = np.stack([np.log(np.maximum(pj, 1e-3)), el, h[..., 10], h[..., 11], h[..., 12], h[..., 15], h[..., 8], sen * bank[:, :1], (D["sz"][:, :4] >= 3) * bank[:, :1], h[..., 0], h[..., 1]], -1)
    return np.where(ok[..., None], F, 0), ok


def run_apply(pj, F, ok, w):
    u = np.where(ok, np.log(np.maximum(pj, 1e-3)) + F @ w, -1e9)
    p = np.exp(u - u.max(1, keepdims=True))
    p /= p.sum(1, keepdims=True)
    return np.where(ok.sum(1, keepdims=True) > 1, p, pj)


def run_fit(pj, F, ok, y):
    w, a = np.zeros(F.shape[2]), np.arange(len(y))
    for _ in range(10):
        p = run_apply(pj, F, ok, w)
        mu = (p[..., None] * F).sum(1)
        w += np.linalg.solve(np.einsum("im,imj,imk->jk", p, F, F) - mu.T @ mu + 5 * np.eye(len(w)), (F[a, y] - mu).sum(0) - 5 * w)
    return w


def side(rows):
    """[(軽い形, extra, Riders.feat), ...] → (材料, 得点, バンク)"""
    return (np.stack([s for _, _, s in rows]), np.array([[o["e"][c]["score"] for c in range(1, N + 1)] for o, _, _ in rows], np.float32),
            np.array([[x["ve"] in BANK3, x["ve"] in BANK5] for _, x, _ in rows], np.float32))


def full(D, J, S, sc, bank, w, rw):
    """土台の判定 J（tb.judge）に全部の情報を足す → tb.choose に渡せる形"""
    pj, Q, _, _, C = J
    F, ok = run_block(D, S, bank, pj)
    p2 = run_apply(pj, F, ok, rw)
    Q2 = np.stack([apply(Q[:, j], block(D, S, sc, bank, np.full(len(pj), j)), w) for j in range(4)], 1).astype(np.float32)
    mk, pm = tb.market(D), (p2[..., None] * Q2).sum(1)
    none = pj.sum(1) < .5
    pm[none] = mk[none]
    x = ok / np.maximum(ok.sum(1, keepdims=True), 1)     # 市場の逃げる見込み（売れ方に合うまで展開の混ぜ方を直す）
    for _ in range(40):
        x = x * np.einsum("ijk,ik->ij", Q2, mk / np.maximum(np.einsum("ij,ijk->ik", x, Q2), 1e-12))
        x /= np.maximum(x.sum(1, keepdims=True), 1e-9)
    return p2, Q2, pm, x, C


# ---- 重みを作る ----
def _sub(D, g):
    return {k: ([v[i] for i in np.flatnonzero(g)] if k == "lines" else v[g]) for k, v in D.items()}


def train(data, out):
    with Pool() as p:
        days = p.map(_day, tb.race_files(data, b=UNTIL), chunksize=8)
    O = [o for d in days for o, _ in d if o]
    yr = lambda f: [o for o in O if f(o["d"][:4])]
    W = {"2024": tb.fit_lead(yr(lambda y: y > "2024")), "2025": tb.fit_lead(yr(lambda y: y == "2024")), "2026": tb.fit_lead(yr(lambda y: y < "2026"))}
    hab, rid, R = tb.Habits(), Riders(), []
    for d in days:
        if not d:
            continue
        day = d[0][1]["d"]
        hab.day(day)
        rid.day()
        for o, x in d:
            if o:
                lp, f = tb.lead(o, W[day[:4]]), hab.feat(o)
                if o["n"] == N and o["B"]:
                    R.append((o, lp, f, x, rid.feat(o, x)))
                hab.add(o, lp)
            rid.add(o, x)
    rid.day()
    print(f"材料 {len(R)}レース", flush=True)
    D = tb.table(*zip(*[r[:3] for r in R]))
    S, sc, bank = side([(r[0], r[3], r[4]) for r in R])
    at = {tuple(q): i for i, q in enumerate(P)}
    win = np.array([at[tuple(next(c for c in sorted(o["rk"]) if o["rk"][c] == k) - 1 for k in (1, 2, 3))] for o, *_ in R])
    Y, yy = ("2024", "2025", "2026"), np.array([r[0]["d"][:4] for r in R])
    T = {}
    for y in Y:   # 土台の表も、その年を使わずに学んだもので付ける
        g = yy == y
        tr = yy != y if y != "2025" else yy == "2024"
        rw, th = tb.learn(_sub(D, tr), win[tr])
        E = _sub(D, g)
        T[y] = (E, tb.judge(E, rw, th), S[g], sc[g], bank[g], win[g])
        print("土台", y, flush=True)

    def learn(ys):
        q, f, w1, pj, rf, ok, ry = [], [], [], [], [], [], []
        for y in ys:
            E, J, s, c, b, w = T[y]
            run = E["run"].astype(int)
            g = (run >= 0) & (run < 4)
            E2, j = _sub(E, g), run[g]
            q.append(J[1][g][np.arange(len(j)), j])
            f.append(block(E2, s[g], c[g], b[g], j))
            w1.append(w[g])
            F, o = run_block(E, s, b, J[0])
            k = g & (o.sum(1) > 1)
            pj.append(J[0][k]), rf.append(F[k]), ok.append(o[k]), ry.append(run[k])
        cat = np.concatenate
        return fit(cat(q), cat(f), cat(w1)), run_fit(cat(pj), cat(rf), cat(ok), cat(ry))

    tot, Z = np.zeros(4), []
    for y in Y:   # 学んでいない年での成績
        w, rw = learn([q for q in Y if q != y])
        E, J, s, c, b, h = T[y]
        J2, a = full(E, J, s, c, b, w, rw), np.arange(len(h))
        l = [np.log(np.maximum(q[a, h], 1e-9)) for q in (tb.market(E), J[2], J2[2])]
        r = np.zeros(4)
        for i in range(len(h)):
            g = tb.choose(E, J2, i)
            k = [(t, yen(m, E["V"][i, t])) for t, _, m in g["t"]] if g else []
            if any(v for _, v in k):
                Z.append((sum(v for _, v in k), sum(v * E["V"][i, t] for t, v in k if t == h[i])))
                r += [1, *Z[-1], Z[-1][1] > 0]
        tot += r
        print(f"{y} 当て方（市場との差、千分率） 土台{1000 * (l[1] - l[0]).mean():+.1f} → 全部入り{1000 * (l[2] - l[0]).mean():+.1f}　50〜200倍 {int(r[0])}レース 当たり{int(r[3])} 回収{100 * r[2] / r[1]:.0f}%", flush=True)
    Z = np.array(Z, float)
    b = np.array([Z[g.integers(0, len(Z), len(Z))].sum(0) for g in [np.random.default_rng(0)] for _ in range(1000)])
    lo, hi = np.quantile(100 * b[:, 1] / b[:, 0], [.025, .975])
    print(f"合わせて {int(tot[0])}レース 当たり{int(tot[3])} 回収{100 * tot[2] / tot[1]:.0f}%（偶然の幅 {lo:.0f}〜{hi:.0f}%）", flush=True)
    w, rw = learn(Y)
    f = lambda x: [round(float(v), 6) for v in x]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps({"until": UNTIL, "races": len(R), "w": [f(v) for v in w], "run": f(rw), "state": rid.dump()}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"重み → {out}", flush=True)


# ---- 当日の判定 ----
class Live:
    """d の朝の状態（前日までの結果を足したもの）。judge(レース, 3連単オッズ) → 出す目か None"""

    def __init__(self, data, d):
        T = json.loads((Path(data) / "models" / "tenkai_all.json").read_text(encoding="utf-8"))
        self.base = tb.load(data)
        if self.base is None:
            raise RuntimeError("土台の表 models/tenkai_buy.json が使えない")
        self.w, self.rw, self.rid, self.d = np.array(T["w"], np.float32), np.array(T["run"]), Riders(T["state"]), d
        fs = [f for f in tb.race_files(data, (date.fromisoformat(T["until"]) + timedelta(1)).isoformat()) if Path(f).name[:10] < d]
        self.upto = Path(fs[-1]).name[:10] if fs else T["until"]
        for f in fs:
            self.rid.day()
            for o, x in _day(f):
                self.rid.add(o, x)
        self.rid.day()
        self.base.day(d)

    def judge(self, r, v):
        o, x = tb.light(r, v, past=False), extra(r)
        if not o or not x or o["n"] != N:
            return None
        D = tb.table([o], [tb.lead(o, self.base.w)], [self.base.hab.feat(o)])
        S, sc, bank = side([(o, x, self.rid.feat(o, x))])
        J = full(D, tb.judge(D, self.base.run, self.base.th), S, sc, bank, self.w, self.rw)
        g = tb.choose(D, J, 0)
        if not g:
            return None
        t = [[tb.NAME[k], round(float(D["V"][0, k]), 1), round(q, 5), m, yen(m, D["V"][0, k])] for k, q, m in g["t"]]   # 全部0円なら見送り（記録には残す）
        w1 = np.bincount(P[:, 0], J[1][0, g["j"]], N)
        return {"s": round(float(sum(1 / q for q in v if q and q > 0)), 5), "line": D["lines"][0][g["j"]], "p": round(g["p"], 3), "m": round(g["m"], 3), "ev": round(g["ev"], 3),
                "top": [[int(c) + 1, round(float(w1[c]), 3)] for c in np.argsort(-w1)[:3]], "t": t}


# ---- 出した目の成績（ai/stack.py から毎朝） ----
def rows(data, d, races):
    """d に締切前に判定した分（見送りも）に結果を付ける。races: {race_id: レース}"""
    f, out, seen = Path(data) / "paper_stack" / "yosou" / f"{d}.jsonl", [], set()
    if not f.exists():
        return out
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue
        r = races.get(x["race_id"]) or {}
        pay = {str(p.get("combo")).replace("=", "-"): p["payout"] / 100 for p in r.get("refund") or [] if p.get("bet") == "3連単" and p.get("payout")}
        if not pay or x["race_id"] in seen:
            continue   # 中止など
        seen.add(x["race_id"])
        B = [y["car"] for y in r.get("result") or [] if "B" in (y.get("sb") or "")]
        out.append({"kind": "zen", **{k: x.get(k) for k in ("race_id", "date", "venue", "race_no", "cls")}, "led": B[0] if len(B) == 1 else None, "pay": pay,
                    "b3": {k: x[k] for k in ("min", "s", "line", "p", "m", "ev", "t")} if x.get("t") else {}})
    return out


def summary(allrows, days):
    R = sorted((x for x in allrows if x.get("kind") == "zen" and x["date"] >= START), key=lambda x: (x["date"], x["race_id"]))
    H = [{"date": x["date"], "venue": x["venue"], "race_no": x["race_no"], "k": t[0], "pay": x["pay"][t[0]], "yen": t[4]} for x in R for t in x["b3"].get("t") or [] if t[4] and t[0] in x["pay"]]
    return {"start": START, "days": sum(d >= START for d in days), "seen": len(R), "b3": tb._stat(R, "b3"), "firm": tb._stat([x for x in R if (x["b3"].get("p") or 0) >= FIRM], "b3"), "list": H[::-1][:10]}


def try_day(data, d):
    """記録済みのオッズで、その日の判定を試す（保存しない）"""
    from ai.kyu import snapshots
    L, n, spend, back, hit = Live(data, d), 0, 0, 0.0, 0
    for line in gzip.open(Path(data) / "races" / d[:4] / f"{d}.jsonl.gz", "rt", encoding="utf-8"):
        r = json.loads(line)
        f = Path(data) / "odds_ts" / d / f"{r['race_id']}.jsonl.gz"
        if len(r.get("entries") or []) != N or not f.exists():
            continue
        buy = max((p for p in snapshots(f, N) if 2.5 <= p[0] < 4.1), key=lambda p: p[0], default=None)
        g = L.judge(r, buy[1]) if buy else None
        n += buy is not None
        if g and any(t[4] for t in g["t"]):
            pay = {str(p.get("combo")).replace("=", "-"): p["payout"] / 100 for p in r.get("refund") or [] if p.get("bet") == "3連単" and p.get("payout")}
            c, b = sum(t[4] for t in g["t"]), sum(t[4] * pay.get(t[0], 0) for t in g["t"])
            spend, back, hit = spend + c, back + b, hit + (b > 0)
            print(f"{r['venue']}{r['race_no']}R 逃げ{g['line']} うち{g['p']:.0%}・市場{g['m']:.0%} {[(t[0], t[1], t[4]) for t in g['t'] if t[4]]} 結果{list(pay.items())}{' 当たり' if b else ''}", flush=True)
    print(f"{d} 前日まで＝{L.upto} {n}レースを判定 {spend}円→{back:.0f}円 当たり{hit}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["train", "day"])
    ap.add_argument("--data", default="data")
    ap.add_argument("--date")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "train":
        train(a.data, a.out or str(Path(a.data) / "models" / "tenkai_all.json"))
    else:
        try_day(a.data, a.date)
