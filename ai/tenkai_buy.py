"""展開を比べて1つ選び、足りなければ見送る買い方の記録（記録だけ。推奨ではない。Shotaさんの案、2027-01-03 から）

ねらい
  「どの線が逃げるか」で展開を分け、うちの見込みが市場の見込みより高い展開を1つだけ選んで、50〜300倍の目を買う。
  掛け金は「傷」（過去に見込みより当たらなかった目の特徴）の数で3段階にする。
  過去（7車・2024〜2026・確定オッズ・学んでいない年で採点）の回収は108%（偶然の幅95〜121%）。ただし傷は同じ3年を見て絞ったので良く出やすい。
  本当に勝てるかを、条件を固定して、これからのレースの締切前のオッズで確かめる。根拠と数字は docs/tenkai_method.md の最後の2つの節。

条件（2027-01-02 に固定。途中で変えない。変えるときは別の名前で新しく始める）
  レース … 男子7車、2つ以上の線
  展開   … 2車以上の線ごとに「この線が逃げる（残り1周＝最終バックを先頭で通る）」を1つの展開とする（見込みの高い順に4つまで）
  見込み … ①逃げる見込み＝選手の記録・作戦・売れ方・逃げの癖から ②その線が逃げたときの目の出やすさ＝市場の確率を、線の中の役割の形で直したもの
           どちらも 2024-01〜2026-12 のレースで学んだ表（data の models/tenkai_buy.json）に固定。選手の癖だけは、前日までの結果を毎朝足していく
  割安度 … うちの逃げる見込み ÷ 市場の逃げる見込み（目の売れ方から逆算）が1.2以上
  目     … 50〜300倍で、見込み×オッズが1.05以上の目を、高い順に5点まで。その平均が1.1以上の展開のうち、平均が一番高い1つだけを買う。無ければ見送る
  傷     … 1＝逃げた線の先頭が3着に残る目　2＝200倍以上の目　3＝逃げる線の先頭の得点が、番手より0〜3点だけ上
  掛け金 … 傷0個＝300円、1個＝200円、2個以上＝見送り（0円。比べるために目は残す）
  買う時点 … b3＝締切3分前ごろ（3〜5.5分前の最後の記録。本番）、b1＝締切1分前ごろ（0.3〜2分前の最後の記録。参考）。払戻は確定の結果

使い方
  python -m ai.tenkai_buy train --data data   # 表を作る（1回だけ。期間が決まっているので、作り直しても同じになる。約2分）
  毎朝の記録は ai/stack.py の中で作る（python -m ai.stack --data data）

保存先（data ブランチ）
  models/tenkai_buy.json         固定した表。{"until", "lead"（逃げる見込みの土台の重み）, "run"（逃げる見込みの重み）, "th"（目の出やすさの表）,
                                  "state"（until までの選手の癖 {選手名: [日付の通し番号, 14個の数]}）}。中身が変わったら記録を止める（MODEL_SHA で照合）
  paper_stack/YYYY-MM-DD.jsonl   "kind": "tkb" の行。見送ったレースも残す
     {"race_id", "date", "venue", "race_no", "cls", "led"（実際に逃げた車番）, "pay": {目: 払戻（倍）},
      "b3" / "b1": {"min"（締切何分前）, "s"（オッズの逆数の合計。1÷オッズ÷s が市場の見込み）, "line"（選んだ展開で逃げる線）, "p"（うちの逃げる見込み）,
                    "m"（市場の逃げる見込み）, "ev"（見込み×オッズの平均）, "t": [[目, 買う時点のオッズ, うちの見込み, [傷の番号], 掛け金], ...]}}（見送りは "t" が空）
  paper_stack/summary.json の "tkb"   {"start", "real": {"days", "seen"（判定したレース）, "b3", "b1":
     {"races"（買ったレース）, "pts", "hits", "exp"（市場の見込みの合計）, "spend", "back"（円）, "roi", "lo", "hi"（偶然の幅）, "flat"（同じ目を同額で買ったとき）,
      "dd"（一番深いへこみ。円）, "led"（選んだ展開が当たった割合）, "p", "m"（うち・市場の見込みの平均）, "marks": {"0", "1", "2"（傷の数。2は2個以上）: {"pts", "hits", "exp", "roi"（同額）}}}, "list": [新しい当たり10本]}}
"""
import argparse
import collections
import glob
import gzip
import hashlib
import json
from datetime import date, timedelta
from itertools import permutations
from multiprocessing import Pool
from pathlib import Path

import numpy as np

START = "2027-01-03"          # この日から条件を固定して記録
UNTIL = "2026-12-31"          # 表を学んだ期間の終わり
MODEL_SHA = "1a01e086d4e2d177"   # 表の照合用
LO, HI, EV1, EV_MEAN, CHEAP, MAX_PTS = 50, 300, 1.05, 1.1, 1.2, 5
STAKE = {0: 300, 1: 200}      # 傷の数 → 1点の掛け金（2個以上は買わない）
HALF = 300.0                  # 選手の癖は300日で半分に薄める
N, M = 7, 5                   # 車の数、線の数の上限
PERMS = {n: np.array(list(permutations(range(n), 3))) for n in range(6, 10)}
P = PERMS[N]
NAME = ["-".join(str(c + 1) for c in p) for p in P]


# ---- レースを軽い形にする ----
def light(r, v=None, past=True):
    """1レース → 計算に使う形。v は3連単オッズ（省くと確定オッズ）。past=True は結果が必要（選手の癖を足す・表を学ぶとき）。使えなければ None"""
    ent, rt = r.get("entries") or [], r.get("race_type") or ""
    n = len(ent)
    if v is None:
        o = (r.get("odds") or {}).get("3連単") or {}
        v = o.get("v") if o.get("n") == n else None
    L = [x for x in (r.get("line") or {}).get("lines") or [] if x]
    if not 6 <= n <= 9 or "ガールズ" in rt or not v or len(v) != len(PERMS[n]) or len(L) < 2 or sorted(c for x in L for c in x) != list(range(1, n + 1)):
        return None
    res = r.get("result") or []
    rk = {y["car"]: int(y["rank"]) for y in res if str(y.get("rank", "")).isdigit()}
    if past and sorted(rk.values())[:3] != [1, 2, 3]:
        return None
    v = np.array([x or 0 for x in v], float)
    q = np.where(v > 0, 1 / np.where(v > 0, v, 1), 0)
    if q.sum() <= 0:
        return None
    q /= q.sum()
    B = [y["car"] for y in res if "B" in (y.get("sb") or "")]
    E = {e["car"]: {k: e.get(k) for k in ("name", "score", "S", "B", "nige", "makuri", "age")} for e in ent}
    sc = [e["score"] for e in E.values() if e["score"]]
    for e in E.values():   # 得点の記録が無い選手は、そのレースの平均で埋める（0点のままだと見込みがおかしくなる）
        e["score"] = e["score"] or (float(np.mean(sc)) if sc else 0)
    return {"id": r["race_id"], "d": r["date"], "n": n, "L": L, "tac": {int(a): b for a, b in ((r["line"].get("tactics") or {}).items())},
            "B": B[0] if len(B) == 1 else None, "rk": rk, "w": [np.bincount(PERMS[n][:, k], q, n) for k in range(3)], "v": v.astype("f4"), "e": E}


# ---- ①逃げる見込みの土台（選手の記録だけ） ----
def lead_feat(o):
    z = lambda x: x or 0
    H, e = [l for l in o["L"] if len(l) > 1], o["e"]
    Ss, mean = sum(z(x["S"]) for x in e.values()) + 1, np.mean([z(e[l[0]]["score"]) for l in H]) if H else 0
    X = []
    for l in H:
        a, t = e[l[0]], o["tac"].get(l[0])
        X.append([np.log(z(a["B"]) + .5), np.log(z(a["nige"]) + .5), np.log(z(a["makuri"]) + .5), (sum(z(e[c]["S"]) for c in l) + .3) / Ss, len(l) == 2, len(l) >= 4,
                  (z(a["score"]) - mean) / 5, (z(a["age"]) - 30) / 10, t == "先行", t == "押え先", t == "カマシ", t == "自在", (z(e[l[1]]["score"]) - z(a["score"])) / 5])
    return [l[0] for l in H], np.array(X, float)


def soft(X, ok, w):
    u = np.where(ok, X @ w, -1e9)
    p = np.exp(u - u.max(1, keepdims=True))
    return p / np.maximum(p.sum(1, keepdims=True), 1e-9)


def lead(o, w):
    """線の先頭の車番 → 逃げる見込み（土台）"""
    H, X = lead_feat(o)
    return dict(zip(H, soft(X[None], np.ones((1, len(H)), bool), w)[0])) if H else {}


def clogit(X, ok, y, rounds):
    """「並んだ線のうちどれが逃げたか」を当てる重みを学ぶ"""
    w, a = np.zeros(X.shape[-1]), np.arange(len(y))
    for _ in range(rounds):
        p = soft(X, ok, w)
        mu = (p[..., None] * X).sum(1)
        w += np.linalg.solve(np.einsum("im,imj,imk->jk", p, X, X) - mu.T @ mu + np.eye(len(w)), (X[a, y] - mu).sum(0) - w)
    return w


def fit_lead(O):
    G = [(f[1], f[0].index(o["B"])) for o in O if o["B"] for f in [lead_feat(o)] if len(f[0]) > 1 and o["B"] in f[0]]
    X = np.zeros((len(G), max(len(x) for x, _ in G), G[0][0].shape[1]))
    ok = np.zeros(X.shape[:2], bool)
    for i, (x, _) in enumerate(G):
        X[i, :len(x)], ok[i, :len(x)] = x, True
    return clogit(X, ok, np.array([y for _, y in G]), 12)


# ---- 選手の癖（その日より前のレースだけ） ----
class Habits:
    """選手ごとの「実際 − 見込み」の積み重ね：1着・3着内・逃げ・先行の線がいるときの逃げ・逃げたとき／逃げないときの1着"""

    def __init__(self, state=None):
        self.H = {k: [v[0], np.array(v[1], float)] for k, v in (state or {}).items()}
        self.buf = []

    def _at(self, k, t):
        x = self.H.setdefault(k, [t, np.zeros(14)])
        if t > x[0]:
            x[1] *= .5 ** ((t - x[0]) / HALF)
            x[0] = t
        return x[1]

    def day(self, d):
        """d の朝にする（それまでに add した分を足す）"""
        self.t = date.fromisoformat(d).toordinal()
        for k, ix, x in self.buf:
            self._at(k, self.t)[ix] += x
        self.buf = []

    def feat(self, o):
        """→ 車番順 [勝ち切り, 3着内, 逃げの癖, 先行の線がいるときの癖, 逃げたときの1着, 逃げないときの1着]"""
        f = np.zeros((o["n"], 6), np.float32)
        for c in range(1, o["n"] + 1):
            v = self._at(o["e"][c]["name"], self.t)
            f[c - 1] = [np.log((v[0] + 2) / (v[1] + 2)), np.log((v[2] + 5) / (v[3] + 5)), v[4] / (v[5] + 8), v[6] / (v[7] + 8),
                        np.log((v[8] + 1.5) / (v[9] + 1.5)), np.log((v[10] + 1.5) / (v[11] + 1.5))]
        return f

    def add(self, o, lp):
        """結果の出たレースを、次の日の分として積む"""
        hd = {l[0]: l for l in o["L"] if len(l) > 1}
        for c in range(1, o["n"] + 1):
            k, r = o["e"][c]["name"], o["rk"].get(c, 9)
            w1, w2, w3 = (float(w[c - 1]) for w in o["w"])
            self.buf.append((k, [0, 1, 2, 3], np.array([r == 1, w1, r <= 3, min(w1 + w2 + w3, 1)], float)))
            if c in hd and o["B"] and lp.get(c) is not None:
                led = o["B"] in hd[c]
                e = np.array([led - float(lp[c]), 1.])
                self.buf.append((k, [4, 5], e))
                if any(q != c and o["tac"].get(q) == "先行" for q in hd):
                    self.buf.append((k, [6, 7], e))
                self.buf.append((k, [8, 9] if led else [10, 11], np.array([r == 1, w1], float)))


# ---- 7車のレースを数の表に ----
def table(O, LP, F):
    """レースの一覧 → 数の表。役割は線ごとに 先頭0・番手1・3番手以降2・単騎3。線は逃げる見込みの高い順"""
    k = len(O)
    D = {"V": np.zeros((k, len(P)), np.float32), "ln": np.full((k, N), -1, np.int8), "ro": np.zeros((k, N), np.int8), "lp": np.zeros((k, M)),
         "sz": np.zeros((k, M), np.int8), "run": np.full(k, -1, np.int8), "X": np.zeros((k, M, 9)), "H": np.stack(F) if k else np.zeros((0, N, 6), np.float32), "lines": []}
    for a, (o, lp) in enumerate(zip(O, LP)):
        D["V"][a] = o["v"]
        L = sorted([l for l in o["L"] if len(l) > 1], key=lambda l: -float(lp.get(l[0], 0)))[:M]
        D["lines"].append(L)
        for j, l in enumerate(L):
            D["sz"][a, j], D["lp"][a, j] = len(l), lp.get(l[0], 0)
            for i, c in enumerate(l):
                D["ln"][a, c - 1], D["ro"][a, c - 1] = j, min(i, 2)
            e, t = o["e"][l[0]], o["tac"].get(l[0])
            D["X"][a, j] = [t == "先行", t in ("押え先", "カマシ"), t == "自在", e["B"] or 0, e["S"] or 0, len(l), e["score"] - o["e"][l[1]]["score"],
                            sum(1 for q in L if q is not l and o["tac"].get(q[0]) == "先行"), o["w"][0][[c - 1 for c in l]].sum()]
            if o["B"] in l:
                D["run"][a] = j
        for l in o["L"]:
            if len(l) == 1:
                D["ro"][a, l[0] - 1] = 3
    return D


def market(D):
    V = D["V"]
    q = np.where(V > 0, 1 / np.maximum(V, 1e-9), 0)
    return q / q.sum(1, keepdims=True)


# ---- ①逃げる見込み ②その線が逃げたときの目の出やすさ ----
def run_feat(D):
    X, ok, a = D["X"], D["sz"] > 0, np.arange(len(D["V"]))[:, None]
    sen = X[..., 7] > 0
    h = D["H"][a, np.stack([((D["ln"] == j) & (D["ro"] == 0)).argmax(1) for j in range(M)], 1)]
    return np.stack([np.log(np.clip(D["lp"], 1e-3, 1)), np.log(np.clip(X[..., 8], 1e-3, 1)), X[..., 0], X[..., 1], X[..., 2], X[..., 0] * sen, sen * (1 - X[..., 0]),
                     np.log1p(X[..., 3]), X[..., 6] / 5, (D["sz"] == 2) * 1., (D["sz"] >= 4) * 1., np.where(ok, h[..., 2], 0) * 5, np.where(ok & sen, h[..., 3], 0) * 5], -1), ok


OB = np.array([5, 8, 12, 18, 27, 40, 60, 90, 140, 220, 350, 600, 1200])
WB = [-.35, -.2, -.1, 0, .08, .16, .26]


def shapes(D, j, pr):
    """線 j が逃げるとしたときの、目ごとの「形」の番号。→ ([(番号の表, 種類の数, 薄め方), ...], 選手ごとの役割0〜9)
    役割：逃げる線の先頭0・番手1・3番手2／ほかで一番売れている線3・4・5／それ以外の線6・7・8／単騎9"""
    ln, ro, a = D["ln"], D["ro"].astype(np.int32), np.arange(len(D["V"]))
    sh = D["X"][..., 8].copy()
    sh[a, np.maximum(j, 0)] = -1
    c = np.where(ln == j[:, None], ro, np.where(ln == sh.argmax(1)[:, None], 3 + ro, 6 + ro))
    c = np.where(ro == 3, 9, c).astype(np.int32)
    b = np.digitize(pr[a, j], [.2, .35, .5, .7])[:, None].astype(np.int32)
    x1, x2, x3 = (c[:, P[:, k]] for k in range(3))
    H, oth = D["H"], (c == 3) | (c == 6)
    k1 = ro * 8 + np.digitize(H[..., 0], WB)
    k2 = np.where(c == 0, 0, np.where(oth, 1, 2)) * 8 + np.digitize(np.where(c == 0, H[..., 4], np.where(oth, H[..., 5], 0)), WB)
    nl = (np.clip((D["sz"] > 0).sum(1), 2, 4) - 2)[:, None].astype(np.int32)
    return [(np.digitize(D["V"], OB), 14, 30), (b * 10 + x1, 50, 20), (b * 100 + x1 * 10 + x2, 500, 30), (x1 * 100 + x2 * 10 + x3, 1000, 40), (b * 100 + x1 * 10 + x3, 500, 40),
            (k1[:, P[:, 0]], 32, 60), (k2[:, P[:, 0]], 24, 60), (nl * 100 + x1 * 10 + x2, 300, 40)], c


def norm(lg):
    p = np.exp(lg - lg.max(1, keepdims=True))
    return p / p.sum(1, keepdims=True)


def learn(D, win):
    """→ (逃げる見込みの重み, 目の出やすさの表)"""
    X, ok = run_feat(D)
    g = D["run"] >= 0
    w = clogit(X[g], ok[g], D["run"][g], 10)
    R = {k: (v[g] if k != "lines" else None) for k, v in D.items()}
    lg = np.log(np.maximum(market(R), 1e-7)).astype(np.float32)
    G, _ = shapes(R, R["run"].astype(int), soft(X[g], ok[g], w))
    a, y = np.arange(len(lg)), win[g]
    th = [np.zeros(s, np.float32) for _, s, _ in G]
    for _ in range(3):
        for k, (q, s, l) in enumerate(G):   # 実際に来た数と見込みの数が合うように、形ごとに直す（数が少ない形は l で薄める）
            d = np.log((np.bincount(q[a, y], minlength=s) + l) / (np.bincount(q.ravel(), weights=norm(lg).ravel(), minlength=s) + l)).astype(np.float32)
            th[k] += d
            lg += d[q]
    return w, th


def judge(D, w, th):
    """→ (逃げる見込み レース×4, 展開ごとの目の確率 レース×4×目, 目の確率, 市場の逃げる見込み, 展開ごとの役割)"""
    X, ok = run_feat(D)
    pe, mk = soft(X, ok, w), market(D)
    lm, Q, C = np.log(np.maximum(mk, 1e-7)).astype(np.float32), [], []
    for j in range(4):
        G, c = shapes(D, np.full(len(pe), j), pe)
        lg = lm.copy()
        for (q, _, _), t in zip(G, th):
            lg += t[q]
        Q.append(norm(lg))
        C.append(c)
    Q, has = np.stack(Q, 1), D["sz"][:, :4] > 0
    pj = pe[:, :4] * has
    pj /= np.maximum(pj.sum(1, keepdims=True), 1e-9)
    pm = (pj[..., None] * Q).sum(1)
    none = pj.sum(1) < .5
    pm[none] = mk[none]
    x = has / np.maximum(has.sum(1, keepdims=True), 1)   # 市場の逃げる見込み：目の売れ方に合うまで、展開の混ぜ方を直していく
    for _ in range(40):
        x = x * np.einsum("ijk,ik->ij", Q, mk / np.maximum(np.einsum("ij,ijk->ik", x, Q), 1e-12))
        x /= np.maximum(x.sum(1, keepdims=True), 1e-9)
    return pj, Q, pm, x, np.stack(C, 1)


def choose(D, J, i):
    """i 番目のレースで買う展開と目。→ None（見送り）か {"j", "p", "m", "ev", "t": [(目の番号, うちの見込み, 傷の番号の一覧), ...]}"""
    pj, Q, pm, mj, C = (x[i] for x in J)
    V = D["V"][i]
    lab, ev, best = (pj[:, None] * Q).argmax(0), pm * V, None
    for j in range(4):
        t = np.nonzero((lab == j) & (V >= LO) & (V <= HI) & (ev >= EV1))[0]
        t = t[np.argsort(-ev[t], kind="stable")][:MAX_PTS]
        if len(t) and ev[t].mean() >= EV_MEAN and pj[j] / max(mj[j], .02) >= CHEAP and (best is None or ev[t].mean() > best["ev"]):
            near = 0 <= D["X"][i, j, 6] < 3
            best = {"j": j, "p": float(pj[j]), "m": float(mj[j]), "ev": float(ev[t].mean()),
                    "t": [(int(k), float(pm[k]), [1] * bool(C[j, P[k, 2]] == 0) + [2] * bool(V[k] >= 200) + [3] * bool(near)) for k in t]}
    return best


# ---- 表を作る ----
def _day(f, past=True):
    O = []
    for line in gzip.open(f, "rt", encoding="utf-8"):
        try:
            o = light(json.loads(line), past=past)
        except (ValueError, KeyError, TypeError) as e:
            print(f"! 読めないレースを飛ばす {Path(f).name} {e}", flush=True)
            continue
        if o:
            O.append(o)
    return sorted(O, key=lambda o: o["id"])


def race_files(data, a="", b="9"):
    """a〜b の日のファイル（日付順）"""
    return [f for f in sorted(glob.glob(str(Path(data) / "races" / "*" / "*.jsonl.gz")), key=lambda f: Path(f).name) if a <= Path(f).name[:10] <= b]


def roll(hab, days, weight):
    """1日ずつ進めながら、各レースの「その日の朝の癖」を取り、結果を積む → [(レース, 土台の見込み, 癖), ...]"""
    out = []
    for O in days:
        if O:
            hab.day(O[0]["d"])
            for o in O:
                lp = lead(o, weight(o["d"]))
                out.append((o, lp, hab.feat(o)))
                hab.add(o, lp)
    return out


def train(data, out):
    with Pool() as p:
        days = p.map(_day, race_files(data, b=UNTIL), chunksize=8)
    O = [o for x in days for o in x]
    yr = lambda f: [o for o in O if f(o["d"][:4])]
    # 過去の土台の見込みは、その年を使わずに学んだ重みで付ける（自分の結果を見た見込みで学ばないため）。本番は全部で学んだ重み
    W = {"2024": fit_lead(yr(lambda y: y > "2024")), "2025": fit_lead(yr(lambda y: y == "2024")), "2026": fit_lead(yr(lambda y: y < "2026"))}
    last, hab = fit_lead(O), Habits()
    R = [x for x in roll(hab, days, lambda d: W[d[:4]]) if x[0]["n"] == N and x[0]["B"]]
    hab.day((date.fromisoformat(UNTIL) + timedelta(1)).isoformat())
    D = table(*zip(*R))
    at = {tuple(p): i for i, p in enumerate(P)}
    win = np.array([at[tuple(next(c for c in sorted(o["rk"]) if o["rk"][c] == k) - 1 for k in (1, 2, 3))] for o, _, _ in R])
    w, th = learn(D, win)
    f = lambda x: [round(float(q), 6) for q in x]
    T = {"until": UNTIL, "races": len(R), "lead": f(last), "run": f(w), "th": [f(t) for t in th], "state": {k: [v[0], f(v[1])] for k, v in sorted(hab.H.items())}}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(T, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"展開を比べる買い方の表 {len(R)}レースから 照合用 {sha(out)} → {out}", flush=True)


def sha(f):
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()[:16]


# ---- 毎朝の記録 ----
class Recorder:
    """固定した表と、選手の癖（until の翌日から、前日までの結果を足していく）"""

    def __init__(self, data, T):
        self.data, self.w, self.run, self.th = data, np.array(T["lead"]), np.array(T["run"]), [np.array(t, np.float32) for t in T["th"]]
        self.hab, self.files = Habits(T["state"]), race_files(data, (date.fromisoformat(T["until"]) + timedelta(1)).isoformat())

    def day(self, d):
        """d の朝にする（d より前の結果だけを足す）"""
        while self.files and Path(self.files[0]).name[:10] < d:
            roll(self.hab, [_day(self.files.pop(0))], lambda _: self.w)
        self.hab.day(d)

    def pick(self, r, v):
        """締切前のオッズ v で判定 → (線の一覧, choose の結果)。対象外のレースは None"""
        o = light(r, v, past=False)
        if not o or o["n"] != N:
            return None
        D = table([o], [lead(o, self.w)], [self.hab.feat(o)])
        return D["lines"][0], choose(D, judge(D, self.run, self.th), 0)

    def row(self, r, f):
        """1レース分の記録。対象外・オッズの記録が無いレースは None"""
        from ai.kyu import WIN, cls_of, snapshots
        pay = {str(p.get("combo")).replace("=", "-"): p["payout"] / 100 for p in r.get("refund") or [] if p.get("bet") == "3連単" and p.get("payout")}
        if len(r.get("entries") or []) != N or "ガールズ" in (r.get("race_type") or "") or not pay:
            return None
        B = [y["car"] for y in r.get("result") or [] if "B" in (y.get("sb") or "")]
        out = {"kind": "tkb", "race_id": r["race_id"], "date": r["date"], "venue": r.get("venue"), "race_no": r.get("race_no"), "cls": cls_of(r),
               "led": B[0] if len(B) == 1 else None, "pay": pay}
        pts = snapshots(f, N)
        for key, (a, b) in WIN.items():
            buy = min((p for p in pts if a <= p[0] <= b), key=lambda p: p[0], default=None)
            g = self.pick(r, buy[1]) if buy else None
            if g:
                L, c = g
                out[key] = {"min": buy[0], "s": round(sum(1 / x for x in buy[1] if x and x > 0), 5), "t": []}
                if c:
                    out[key].update(line=L[c["j"]], p=round(c["p"], 3), m=round(c["m"], 3), ev=round(c["ev"], 3), t=[
                        [NAME[k], buy[1][k], round(q, 5), m, STAKE.get(len(m), 0)] for k, q, m in c["t"]])
        return out if "b3" in out or "b1" in out else None


def load(data):
    """固定した表。無い・中身が変わっているときは None（条件が変わったまま記録しないため）"""
    f = Path(data) / "models" / "tenkai_buy.json"
    try:
        h, T = sha(f), json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"! 展開を比べる買い方の記録：表 models/tenkai_buy.json を読めないので記録しない（{e}）", flush=True)
        return None
    if h != MODEL_SHA:
        print(f"! 展開を比べる買い方の記録：表の中身が固定したものと違うので記録しない（{h}）", flush=True)
        return None
    return Recorder(data, T)


def _stat(R, key):
    o = {"races": 0, "pts": 0, "hits": 0, "exp": 0, "spend": 0, "back": 0, "roi": None, "lo": None, "hi": None, "flat": None, "dd": 0, "led": None, "p": None, "m": None}
    T = [(x, x[key]) for x in R if (x.get(key) or {}).get("t")]
    o["marks"] = {}
    for k in (0, 1, 2):   # 傷の数ごと（1点を同額で買ったとき。2は2個以上で、実際は見送り）
        q = [(x["pay"].get(t[0], 0), 1 / t[1] / b["s"]) for x, b in T for t in b["t"] if min(len(t[3]), 2) == k]
        o["marks"][str(k)] = {"pts": len(q), "hits": sum(a > 0 for a, _ in q), "exp": round(sum(e for _, e in q), 1), "roi": round(100 * sum(a for a, _ in q) / len(q)) if q else None}
    B = [(x, b, [t for t in b["t"] if t[4]]) for x, b in T]
    B = [z for z in B if z[2]]
    if not B:
        return o
    c = np.array([sum(t[4] for t in ts) for _, _, ts in B], float)
    g = np.array([sum(t[4] * x["pay"].get(t[0], 0) for t in ts) for x, _, ts in B], float)
    tk = [(x["pay"].get(t[0], 0), 1 / t[1] / b["s"]) for x, b, ts in B for t in ts]
    p = np.cumsum(g - c)
    led = [x["led"] in b["line"] for x, b, _ in B if x["led"]]
    o.update(races=len(B), pts=len(tk), hits=sum(a > 0 for a, _ in tk), exp=round(sum(e for _, e in tk), 1), spend=int(c.sum()), back=int(round(g.sum())), roi=round(100 * g.sum() / c.sum()),
             flat=round(100 * sum(a for a, _ in tk) / len(tk)), dd=int((np.maximum.accumulate(np.r_[0, p])[1:] - p).max()), led=round(sum(led) / len(led), 3) if led else None,
             p=round(float(np.mean([b["p"] for _, b, _ in B])), 3), m=round(float(np.mean([b["m"] for _, b, _ in B])), 3))
    if o["hits"] >= 5:   # 当たりが少ないうちは幅も当てにならないので出さない
        i = np.random.default_rng(0).integers(0, len(c), (1000, len(c)))
        o["lo"], o["hi"] = (int(round(100 * q)) for q in np.quantile(g[i].sum(1) / c[i].sum(1), [.025, .975]))
    return o


def summary(rows, days):
    """days: 結果が出た日"""
    R = sorted((x for x in rows if x.get("kind") == "tkb" and x["date"] >= START), key=lambda x: (x["date"], x["race_no"] or 0, x["race_id"]))
    H = [{"date": x["date"], "venue": x["venue"], "race_no": x["race_no"], "k": t[0], "pay": x["pay"][t[0]], "yen": t[4]} for x in R for t in (x.get("b3") or {}).get("t") or [] if t[4] and t[0] in x["pay"]]
    return {"start": START, "real": {"days": sum(d >= START for d in days), "seen": sum("b3" in x for x in R), "b3": _stat(R, "b3"), "b1": _stat(R, "b1"), "list": H[::-1][:10]}}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["train"])
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    train(a.data, a.out or a.data / "models" / "tenkai_buy.json")
