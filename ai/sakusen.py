"""線ごとの作戦（目的 → 先頭の作戦 → 番手の立場 → その線が逃げたときの目）と、その目の記録（記録だけ。推奨ではない。Shotaさんの案、2027-01-01）

ねらい
  「各ラインの選手が、勝つためにどういう作戦に出るか」から予想する。何着までに入れば次へ進めるか（目的）で、先頭と番手の動き方が変わる。
  画面は予想アシストの「線ごとの作戦」（docs/assist.html の sakuHtml）。この説明の「表」を data ブランチの models/sakusen.json から読み、
  目の選び方は画面とこのファイルで同じ計算をする（変えるときは両方直す）。数字の根拠は docs/tenkai_method.md の最後の節。

言葉
  目的 … 勝ち上がり条件の文（出走表の advance_rule）から「必ず上がれる着」を読む。
         0＝懸かっていない・読めない、1＝1着だけ、2＝2着まで、3＝3着以上、4＝S級の決勝、5＝A級の決勝
  逃げた線 … 残り1周（最終バック）を先頭で通った線（公式記録の B）
  逃げる見込み … ai/lead.py の lp。単騎は 0.02、lp が無い日は Bの割合。全部の線で足して1にする（画面の「どの線が逃げるか」と同じ）
  形 … 1・2・3着の人の立場の組。立場＝「先頭・番手・3番手以降・単騎」×「逃げる線・ほかで一番売れている線・それ以外の線」

目の選び方（表は固定。途中で変えない。変えるときは別の名前で新しく始める）
  逃げる見込みが15%以上の線を、高い順に3つまで。線ごとに「この線が逃げたとき」の点数＝形の値×目的の値 が高い3点（オッズ10〜300倍の目だけ）。
  形の値・目的の値は、2024-01〜2026-12-30 の「実際にその線が逃げたレース」だけで作った回収の割合（確定オッズ。少ないものは平均へ寄せる）。

使い方
  python -m ai.sakusen table --data data [--out FILE]   # 表を作る（1回だけ。約40秒。期間が決まっているので作り直しても同じ）
  毎朝の記録は ai/stack.py の中で作る（python -m ai.stack --data data）

保存先（data ブランチ）
  models/sakusen.json   中身が変わったら記録を止める（TABLE_SHA で照合）
     {"from", "to", "races", "b"（記録の無い形の値）, "e": {形の番号: 値}, "g": [大きな形×6＋目的 の値],
      "line": [目的][逃げる見込み 25%未満/45%未満/以上][番手が前より得点1.5以上 上か] = [線の数, [連れて, 先頭だけ, 番手1着 の順に [市場の見込みの何倍か, 2024-25年と2026年で同じ向きに5%以上ずれていたら1]]],
      "out": [見込み 30%未満/45%未満/60%未満/以上] = {"n", "led"（実際に逃げた割合%）, "a"（逃げたときの回収%）, "z"（逃げなかったとき）, "all"}}
      out は「前の年までの表で次の年を試した」2025・2026年の成績（均等払戻、確定オッズ）
  paper_stack/YYYY-MM-DD.jsonl   "kind": "saku" の行
     {"race_id", "date", "venue", "race_no", "cls", "goal", "min"（締切何分前のオッズか）, "s"（オッズの逆数の合計）, "led"（逃げた先頭の車番）,
      "x": [{"c"（先頭の車番）, "p"（逃げる見込み）, "t": [[目, オッズ], ...]}], "ctl"（比べる相手：10倍以上で売れている順に同じ点数）, "pay": {目: 払戻（倍）}}
  paper_stack/summary.json の "saku"   {"start", "real"（START から）/"past"（それより前。表を作るのに使った日を含む）:
     {"races", "all", "ctl", "S"（S級だけ）, "led"（逃げた線の分だけ）, "non"（逃げなかった線の分）, それぞれ {"races", "pts", "hits", "exp", "even", "lo", "hi", "flat"}, "list"}}
"""
import argparse
import collections
import glob
import gzip
import hashlib
import json
import re
import unicodedata
from itertools import permutations
from multiprocessing import Pool
from pathlib import Path

import numpy as np

START = "2027-01-02"                    # この日から記録の本番
T_FROM, T_TO = "2024-01-01", "2026-12-30"
TABLE_SHA = "505cf101eead6bb0"   # 表の照合用
LO, HI, PMIN, NX, NT = 10, 300, 0.15, 3, 3
P = {n: np.array(list(permutations(range(n), 3))) for n in range(5, 10)}
TAC = ("先行", "押え先", "カマシ", "自在")


def need(rule):
    """勝ち上がり条件の文 → 必ず上がれる着（1〜）。無い・読めないときは None"""
    if not rule:
        return None
    a = unicodedata.normalize("NFKC", rule).split("、")[0].split("は")[0]
    m = re.match(r"1着(?:~|〜|-)(\d)着", a)
    return int(m.group(1)) if m else 1 if re.match(r"1着", a) else None


def goal(rule, race_type, s_class):
    rt = race_type or ""
    if rt.endswith("決勝") and "準" not in rt:
        return 4 if s_class else 5
    k = need(rule)
    return 0 if k is None else min(k, 3)


def is_s(r):
    return "S級" in (r.get("race_type") or "") or str((r.get("entries") or [{}])[0].get("class") or "").startswith("S")


def lines_of(r):
    """並び。男子5〜9車で全員そろい、2車以上の線が2本以上あるレースだけ"""
    x = r.get("line")
    L = [l for l in ((x or {}).get("lines") if x is not None else r.get("lines")) or [] if l]
    n, t = len(r.get("entries") or []), r.get("race_type") or ""
    if "ガールズ" in t or "L級" in t or n not in P or sorted(c for l in L for c in l) != list(range(1, n + 1)):
        return None
    return L if sum(len(l) > 1 for l in L) >= 2 else None


def chance(L, ent, power):
    """線ごとの逃げる見込み（L と同じ順。足して1）。画面の nigeHtml と同じ式"""
    B = lambda l: (ent.get(l[0]) or {}).get("B") or 0
    tb = sum(B(l) + 2 for l in L)
    q = [(power.get(str(l[0])) or {}).get("lp") for l in L]
    q = [x if x is not None else 0.02 if len(l) == 1 else (B(l) + 2) / tb for x, l in zip(q, L)]
    return [x / sum(q) for x in q]


def encode(L, n, v, xi):
    """L[xi] の線が逃げると見たときの、10〜300倍の目 → (目の番号, 形の番号, 大きな形の番号)"""
    p, iv = P[n], np.where(v > 0, 1 / np.where(v > 0, v, 1), 0)
    w = np.bincount(p[:, 0], iv, n)
    s = [w[[c - 1 for c in l]].sum() for l in L]
    by = sorted(range(len(L)), key=lambda i: -s[i])
    rk = {xi: 0, **{i: min(k + 1, 2) for k, i in enumerate(i for i in by if i != xi)}}
    role, lk, lid = (np.zeros(n, int) for _ in range(3))
    for i, l in enumerate(L):
        for j, c in enumerate(l):
            role[c - 1], lk[c - 1], lid[c - 1] = 3 if len(l) == 1 else min(j, 2), rk[i], i
    m = np.nonzero((v >= LO) & (v <= HI))[0]
    a, b, c = p[m].T
    same = (lid[a] == lid[b]).astype(int)
    s2 = np.where(lid[c] == lid[a], 0, np.where(lid[c] == lid[b], 1, 2))
    f = (((role[a] * 3 + lk[a]) * 12 + role[b] * 3 + lk[b]) * 2 + same) * 36 + (role[c] * 3 + lk[c]) * 3 + s2
    co = ((role[a] * 2 + (lk[a] == 0)) * 8 + role[b] * 2 + (lk[b] == 0)) * 2 + same
    return m, f * 3 + min(by.index(xi), 2), co


def top(E, G, L, n, v, xi, g, k=NT):
    """この線が逃げたときの目（点数の高い順。同点はオッズの低い順）→ 目の番号"""
    m, f, co = encode(L, n, v, xi)
    return m[np.lexsort((v[m], -(E[f] * G[co * 6 + g])))[:k]]


def tables(T):
    E = np.full(24 * 12 * 36 * 3 * 3, T["b"])
    for k, x in T["e"].items():
        E[int(k)] = x
    return E, np.array(T["g"])


def chosen(pr, L):
    """見る線（2車以上で見込み15%以上、高い順に3つまで）→ L の番号"""
    return sorted((i for i, l in enumerate(L) if len(l) > 1 and pr[i] >= PMIN), key=lambda i: -pr[i])[:NX]


name = lambda n, j: "-".join(str(c + 1) for c in P[n][j])


# ---------- 表を作る ----------
def _load(f):
    out = []
    for line in gzip.open(f, "rt", encoding="utf-8"):
        r = json.loads(line)
        L, n, t = lines_of(r), len(r.get("entries") or []), (r.get("odds") or {}).get("3連単") or {}
        if not L or n < 6 or t.get("n") != n or len(t.get("v") or []) != len(P[n]):
            continue
        res = r.get("result") or []
        rk = {y["car"]: int(y["rank"]) for y in res if str(y.get("rank", "")).isdigit()}
        B = [y["car"] for y in res if "B" in (y.get("sb") or "")]
        if sorted(rk.values())[:3] != [1, 2, 3]:
            continue
        w = sorted(rk, key=rk.get)[:3]
        v = np.array([x or 0 for x in t["v"]], float)
        iv = np.where(v > 0, 1 / np.where(v > 0, v, 1), 0)
        iv /= iv.sum()
        w1 = np.bincount(P[n][:, 0], iv, n)
        e = {x["car"]: x for x in r["entries"]}
        z = lambda c, k: e[c].get(k) or 0
        H = [l for l in L if len(l) > 1]
        tac = {int(a): b for a, b in ((r["line"].get("tactics") or {}).items())}
        Ss, ms = sum(z(c, "S") for c in e) + 1, np.mean([z(l[0], "score") for l in H])
        X = [[np.log(z(l[0], "B") + .5), np.log(z(l[0], "nige") + .5), np.log(z(l[0], "makuri") + .5), (sum(z(c, "S") for c in l) + .3) / Ss,
              len(l) == 2, len(l) >= 4, (z(l[0], "score") - ms) / 5, (z(l[0], "age") - 30) / 10, *(tac.get(l[0]) == q for q in TAC),
              (z(l[1], "score") - z(l[0], "score")) / 5] for l in H]
        hi = [[w1[l[0] - 1], iv[(P[n][:, 0] == l[0] - 1) & (P[n][:, 1] == l[1] - 1)].sum(), w1[l[1] - 1], z(l[1], "score") - z(l[0], "score") >= 1.5,
               w[0] == l[0], w[:2] == l[:2], w[0] == l[1]] for l in H]
        out.append({"y": int(r["date"][:4]), "L": L, "n": n, "v": v, "g": goal(r.get("advance_rule"), r.get("race_type"), is_s(r)),
                    "B": B[0] if len(B) == 1 else None, "w": [c - 1 for c in w], "h": [l[0] for l in H], "X": np.array(X, float), "hi": hi})
    return out


def _logit(R):
    """逃げる見込みの簡単な式（線の先頭どうしの比べ合い）。過去の日には lp が無いので、表を試すときだけ使う"""
    G = [(r["X"], r["h"].index(r["B"])) for r in R if r["B"] in r["h"]]
    m, k = max(len(x) for x, _ in G), G[0][0].shape[1]
    X, M, Y, w = np.zeros((len(G), m, k)), np.zeros((len(G), m), bool), np.array([y for _, y in G]), np.zeros(k)
    for i, (x, _) in enumerate(G):
        X[i, :len(x)], M[i, :len(x)] = x, 1
    for _ in range(12):
        u = np.where(M, X @ w, -1e9)
        p = np.exp(u - u.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        mu = (p[..., None] * X).sum(1)
        w = w + np.linalg.solve(np.einsum("im,imj,imk->jk", p, X, X) - mu.T @ mu + np.eye(k), (X[np.arange(len(G)), Y] - mu).sum(0) - w)
    return w


def _lp(w, r):
    u = r["X"] @ w
    p = np.exp(u - u.max())
    return p / p.sum()


def _forms(R):
    o = []
    for r in R:
        if r["B"] in r["h"]:
            m, f, co = encode(r["L"], r["n"], r["v"], [l[0] for l in r["L"]].index(r["B"]))
            o.append((f, co * 6 + r["g"], 1 / r["v"][m], (P[r["n"]][m] == r["w"]).all(1)))
    return [np.concatenate([x[j] for x in o]) for j in range(4)]


def _fit(D):
    """形の値と目的の値（回収の割合。少ないものは平均へ寄せる）"""
    f, g, c, h = D
    b = h.sum() / c.sum()
    sh = lambda k, size, cost, q: (np.bincount(k, h, size) + q) / (np.bincount(k, cost, size) + q)
    e = sh(f, 24 * 12 * 36 * 9, c * b, 25)
    G = sh(g, 128 * 6, c * b * e[f], 50)
    return b, np.round(b * e, 4), np.round(G, 4), np.unique(f)


def _try(a):
    """表を別の年で試す：逃げる見込みの帯ごとに、逃げた・逃げなかったときの均等払戻の回収"""
    R, E, G = a
    o = np.zeros((4, 2, 3))   # [帯][逃げたか] = 線の数, かけた額, 当たり
    for r in R:
        if r["B"] is None:
            continue
        hd = [l[0] for l in r["L"]]
        for i in sorted(range(len(r["h"])), key=lambda i: -r["p"][i])[:NX]:
            if r["p"][i] < PMIN:
                continue
            j = top(E, G, r["L"], r["n"], r["v"], hd.index(r["h"][i]), r["g"])
            if len(j):
                o[np.searchsorted((.3, .45, .6), r["p"][i], "right"), int(r["h"][i] == r["B"])] += 1, (1 / r["v"][j]).sum(), (P[r["n"]][j] == r["w"]).all(1).any()
    return o


def _line_table(R):
    """[目的][逃げる見込み][番手が格上か] ごとに、3つの決まり方が市場の見込みの何倍か（売れ方の偏りを直してから）"""
    Z = np.array([(r["y"], r["g"], np.searchsorted((.25, .45), p, "right"), h[3], h[1], h[0] - h[1], h[2], h[5], h[4] and not h[5], h[6])
                  for r in R for p, h in zip(r["p"], r["hi"])], float)
    X = []
    for j in range(3):
        p, h = Z[:, 4 + j], Z[:, 7 + j]
        b = np.digitize(p, np.quantile(p, np.linspace(0, 1, 21)[1:-1]))
        X.append(p * (np.bincount(b, h) / np.bincount(b, p))[b])
    out = []
    for g in range(6):
        out.append([])
        for b in range(3):
            out[-1].append([])
            for u in range(2):
                m, c = (Z[:, 1] == g) & (Z[:, 2] == b) & (Z[:, 3] == u), []
                for j in range(3):
                    t = [(Z[k, 7 + j].sum() + 30) / (X[j][k].sum() + 30) for k in (m, m & (Z[:, 0] < 2026), m & (Z[:, 0] == 2026))]
                    c.append([round(t[0], 2), int(min(t[1:]) >= 1.05 or max(t[1:]) <= .95)])
                out[-1][-1].append([int(m.sum()), c])
    return out


def sha(T):
    return hashlib.sha256(json.dumps([T[k] for k in ("b", "e", "g", "line", "out")], sort_keys=True).encode()).hexdigest()[:16]


def make_table(data, out):
    fs = [f for f in sorted(glob.glob(str(Path(data) / "races" / "*" / "*.jsonl.gz"))) if T_FROM <= Path(f).name[:10] <= T_TO]
    with Pool(4) as q:
        R = [r for x in q.imap(_load, fs, chunksize=8) for r in x]
        print(f"{len(R)}レースを読んだ", flush=True)
        fit = lambda S: _fit([np.concatenate([d[j] for d in q.map(_forms, [S[i::4] for i in range(4)])]) for j in range(4)])
        for y, src in ((2024, (2025,)), (2025, (2024,)), (2026, (2024, 2025))):   # 見込みは、その年を使わずに学んだ式で付ける
            w = _logit([r for r in R if r["y"] in src])
            for r in R:
                if r["y"] == y:
                    r["p"] = _lp(w, r)
        o = np.zeros((4, 2, 3))
        for y in (2025, 2026):
            _, E, G, _ = fit([r for r in R if r["y"] < y])
            te = [r for r in R if r["y"] == y]
            o += sum(q.map(_try, [(te[i::4], E, G) for i in range(4)]))
        b, E, G, seen = fit(R)
    roi = lambda x: round(100 * float(x[2] / x[1]))
    T = {"from": T_FROM, "to": T_TO, "races": len(R), "b": round(float(b), 4), "e": {str(k): float(E[k]) for k in seen}, "g": [float(x) for x in G],
         "line": _line_table(R),
         "out": [{"n": int(x[:, 0].sum()), "led": round(100 * x[1, 0] / x[:, 0].sum()), "a": roi(x[1]), "z": roi(x[0]), "all": roi(x.sum(0))} for x in o]}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(T, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"作戦の表 {len(seen)}通りの形 照合用 {sha(T)} → {out}", flush=True)
    for x in T["out"]:
        print(" ", x, flush=True)


# ---------- 毎朝の記録 ----------
def load_table(data):
    """表。無い・中身が変わっているときは None（条件が変わったまま記録しないため）"""
    try:
        T = json.loads((Path(data) / "models" / "sakusen.json").read_text(encoding="utf-8"))
        h = sha(T)
    except (OSError, ValueError, KeyError) as e:
        print(f"! 作戦の目の記録：表 models/sakusen.json を読めないので記録しない（{e}）", flush=True)
        return None
    if h != TABLE_SHA:
        print(f"! 作戦の目の記録：表の中身が固定したものと違うので記録しない（{h}）", flush=True)
        return None
    return tables(T)


def picks(r, L, v, power, EG):
    """→ [(先頭の車番, 逃げる見込み, 目の番号の配列), ...]"""
    n, v = len(r["entries"]), np.array([x or 0 for x in v], float)
    pr = chance(L, {e["car"]: e for e in r["entries"]}, power)
    g = goal(r.get("advance_rule"), r.get("race_type"), is_s(r))
    return [(L[i][0], pr[i], top(*EG, L, n, v, i, g)) for i in chosen(pr, L)]


def row(r, f, EG, power):
    """1レース分の記録（締切3分前ごろ＝3〜5.5分前の最後のオッズ）。対象外・逃げる見込み（lp）が無い日は None"""
    from ai.kyu import WIN, snapshots
    L = lines_of(r)
    if not L or not any("lp" in (x or {}) for x in power.values()):
        return None
    n = len(r["entries"])
    pay = {str(p.get("combo")).replace("=", "-"): p["payout"] / 100 for p in r.get("refund") or [] if p.get("bet") == "3連単" and p.get("payout")}
    buy = min((p for p in snapshots(f, n) if WIN["b3"][0] <= p[0] <= WIN["b3"][1]), key=lambda p: p[0], default=None)
    if not pay or not buy:
        return None
    v = buy[1]
    X = [{"c": c, "p": round(p, 3), "t": [[name(n, j), v[j]] for j in t]} for c, p, t in picks(r, L, v, power, EG)]
    k = len({q[0] for x in X for q in x["t"]})
    if not k:
        return None
    B = [y["car"] for y in r["result"] if "B" in (y.get("sb") or "")]
    ctl = sorted((j for j in range(len(v)) if v[j] and LO <= v[j] <= HI), key=lambda j: v[j])[:k]
    return {"kind": "saku", "race_id": r["race_id"], "date": r["date"], "venue": r.get("venue"), "race_no": r.get("race_no"), "cls": "S" if is_s(r) else "A",
            "goal": goal(r.get("advance_rule"), r.get("race_type"), is_s(r)), "min": buy[0], "s": round(sum(1 / x for x in v if x and x > 0), 5),
            "led": B[0] if len(B) == 1 else None, "x": X, "ctl": [[name(n, j), v[j]] for j in ctl], "pay": pay}


def _stat(M):
    """M: [(目の一覧, pay, s), ...] → 均等払戻（どの目が当たっても払戻が同じになるように買う）と同額の回収"""
    M = [(t, pay, s) for t, pay, s in M if t]
    o = {"races": len(M), "pts": sum(len(t) for t, _, _ in M), "hits": 0, "exp": 0, "even": None, "lo": None, "hi": None, "flat": None}
    if M:
        z = np.array([(sum(1 / x for _, x in t), sum(pay.get(k, 0) / x for k, x in t), sum(pay.get(k, 0) for k, _ in t), any(k in pay for k, _ in t),
                       sum(1 / x for _, x in t) / s) for t, pay, s in M], float)
        o.update(hits=int(z[:, 3].sum()), exp=round(float(z[:, 4].sum()), 1), even=round(100 * z[:, 1].sum() / z[:, 0].sum()), flat=round(100 * z[:, 2].sum() / o["pts"]))
        if o["hits"] >= 5:   # 当たりが少ないうちは幅も当てにならないので出さない
            i = np.random.default_rng(0).integers(0, len(z), (1000, len(z)))
            o["lo"], o["hi"] = (int(round(100 * q)) for q in np.quantile(z[i, 1].sum(1) / z[i, 0].sum(1), [.025, .975]))
    return o


def summary(rows):
    out = {"start": START}
    for nm, ok in (("real", lambda d: d >= START), ("past", lambda d: d < START)):
        R = [x for x in rows if x.get("kind") == "saku" and ok(x["date"])]
        uni = lambda x: list({q[0]: q for y in x["x"] for q in y["t"]}.values())   # 2つの線で同じ目が出たら1点と数える
        part = lambda w: [(y["t"], x["pay"], x["s"]) for x in R if x["led"] for y in x["x"] if (y["c"] == x["led"]) == w]
        H = [{"date": x["date"], "venue": x["venue"], "race_no": x["race_no"], "k": q[0], "pay": x["pay"][q[0]]} for x in R for q in uni(x) if q[0] in x["pay"]]
        out[nm] = {"races": len(R), "all": _stat([(uni(x), x["pay"], x["s"]) for x in R]), "ctl": _stat([(x["ctl"], x["pay"], x["s"]) for x in R]),
                   "S": _stat([(uni(x), x["pay"], x["s"]) for x in R if x["cls"] == "S"]), "led": _stat(part(True)), "non": _stat(part(False)),
                   "list": sorted(H, key=lambda h: h["date"], reverse=True)[:10]}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["table"])
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    make_table(a.data, a.out or a.data / "models" / "sakusen.json")
