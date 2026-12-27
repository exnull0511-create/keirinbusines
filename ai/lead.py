"""主導権の見込み（条件込み）：2車以上のラインの先頭それぞれが、最終バックを先頭で通過（公式記録のB）する見込み

考え方
  - 「この選手だけの癖」は次の年に続かなかった（条件ごとの癖の相関はほぼ0）ので、全員に共通の条件と、選手の普段の逃げやすさで見込む。
    材料：前受しそうか（ライン合計のS）、自分と相手のB・逃げ・捲りの回数、得点の差、ラインの長さ、番手の強さと年齢、作戦、
    ラインの数、場の周長、何日目か、予選・決勝、級、それまでの「先頭で走って主導権を取った割合」（前受のとき／それ以外のとき）。
  - 検証（2025-01〜2026-12、半年ごとにそれより前だけで学習）：見込みと実際はほぼ一致。レースで一番高い先頭が主導権を取ったのは
    約64%（S級 約60%）。
  - 単騎が主導権を取ることは見込みに入れていない（7車では全体の約1.5%）。

使い方
  python -m ai.lead train --data data     # 全期間で学習して models/lead.json に保存（毎週月曜の train-ai）
  （当日の見込みは ai.power の build が付ける。assist/日付.json の power[race_id][車番]["lp"]）

保存先（data ブランチ）
  models/lead.json   {"until"（この日より前のレースで学習）, "n"（学習した先頭の数）, "feat"（材料の名前）, "model"（LightGBM の文字列）}
  過去の日の画面（ai/past.py）では、その日より後のレースで学習したモデルは使わない（結果が混ざるため、見込みは付かない）。
"""
import argparse
import collections
import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

BANK3, BANK5 = {"前橋", "松戸", "伊東", "奈良", "小田原", "防府", "富山"}, {"宇都宮", "大宮", "高知", "熊本"}
TAC = {"先行": 0, "押え先": 1, "カマシ": 2, "自在": 3, "捲り": 4, "追込": 5}
CLS = {"チ": 0, "A": 1, "S": 2}
FEAT = ["pf", "Sd", "B", "nige", "mak", "age", "score", "rB", "rBs", "rn", "rsc", "rh", "nr", "ln", "n", "bs", "bage", "t", "rt0",
        "bank", "day", "fin", "yo", "cl", "h", "hn", "f", "k"]
PARAMS = dict(objective="binary", learning_rate=.05, num_leaves=31, min_child_samples=100, feature_fraction=.6,
              bagging_fraction=.8, bagging_freq=1, verbose=-1, seed=1)
ROUNDS = 250


def new_hist():
    """選手名 → [先頭で走った回数, 主導権を取った回数]。all＝全部、f＝前受のとき、k＝それ以外のとき"""
    return {k: collections.defaultdict(lambda: [0, 0]) for k in ("all", "f", "k")}


def _lines(r):
    ent = {e["car"]: e for e in r.get("entries") or []}
    src = r.get("line") if isinstance(r.get("line"), dict) else {}
    lines = [l for l in (src.get("lines") or r.get("lines") or []) if l and all(c in ent for c in l)]
    return ent, lines, src.get("tactics") or r.get("tactics") or {}


def _sb(r):
    """公式記録の S（前受）と B（主導権）の車番。どちらかがちょうど1人でなければ None"""
    s = [y.get("car") for y in r.get("result") or [] if "S" in (y.get("sb") or "")]
    b = [y.get("car") for y in r.get("result") or [] if "B" in (y.get("sb") or "")]
    return (s[0], b[0]) if len(s) == 1 and len(b) == 1 else None


def hist_add(H, r):
    x = _sb(r)
    ent, lines, _ = _lines(r)
    if not x or len(lines) < 2:
        return
    for l in lines:
        if len(l) < 2:
            continue
        nm, got = ent[l[0]]["name"], x[1] == l[0]
        for k in ("all", "f" if x[0] in l else "k"):
            H[k][nm][0] += 1
            H[k][nm][1] += got


def rows(r, H):
    """{先頭の車番: 材料の値のリスト（FEAT の順）}。2車以上のラインが2本以上あるレースだけ"""
    ent, lines, tac = _lines(r)
    heads = [l for l in lines if len(l) > 1]
    if len(heads) < 2:
        return {}
    g = lambda e, k: e.get(k) or 0
    sc = [g(e, "score") for e in ent.values() if e.get("score")]
    mean = sum(sc) / len(sc) if sc else 0
    S = [sum(g(ent[c], "S") for c in l) for l in lines]
    T = lambda c: TAC.get(tac.get(str(c), tac.get(c)), 6)
    rate = lambda nm: (H["all"][nm][1] + 4) / (H["all"][nm][0] + 10) if nm in H["all"] else .4
    rt = r.get("race_type") or ""
    v = r.get("venue")
    out = {}
    for i, l in enumerate(lines):
        if len(l) < 2:
            continue
        e, b, nm = ent[l[0]], ent[l[1]], ent[l[0]]["name"]
        riv = [ent[m[0]] for m in heads if m is not l]
        top = max(riv, key=lambda z: g(z, "B"))
        f, k = H["f"].get(nm, (0, 0)), H["k"].get(nm, (0, 0))
        o = max(s for j, s in enumerate(S) if j != i)
        x = dict(pf=int(S[i] > o), Sd=S[i] - o, B=g(e, "B"), nige=g(e, "nige"), mak=g(e, "makuri"), age=g(e, "age"), score=g(e, "score") - mean,
                 rB=g(top, "B"), rBs=sum(g(z, "B") for z in riv), rn=max(g(z, "nige") for z in riv), rsc=max(g(z, "score") for z in riv) - g(e, "score"),
                 rh=max(rate(z["name"]) for z in riv), nr=len(riv), ln=len(l), n=len(ent), bs=g(b, "score") - mean, bage=g(b, "age"),
                 t=T(l[0]), rt0=min(T(z["car"]) for z in riv), bank=3 if v in BANK3 else 5 if v in BANK5 else 4, day=int(str(r["race_id"])[10:12]),
                 fin=int("決勝" in rt and "準" not in rt), yo=int("予選" in rt), cl=CLS.get(rt[:1], 3),
                 h=rate(nm), hn=H["all"].get(nm, (0, 0))[0], f=(f[1] + 5.5) / (f[0] + 10), k=(k[1] + 2.5) / (k[0] + 10))
        out[l[0]] = [float(x[c]) for c in FEAT]
    return out


def dataset(data, until):
    """until より前の全レースから、材料と答え（主導権を取ったか）を作る。材料に使う記録は、そのレースより前の分だけ"""
    H, X, y, meta = new_hist(), [], [], []
    for f in sorted((Path(data) / "races").glob("*/*.jsonl.gz")):
        if f.name[:10] >= until:
            continue
        rs = []
        for line in gzip.open(f, "rt", encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("result") and "ガールズ" not in (r.get("race_type") or ""):
                rs.append(r)
        for r in rs:   # その日の結果は、その日の材料には使わない
            x = _sb(r)
            if not x:
                continue
            for c, v in rows(r, H).items():
                X.append(v)
                y.append(int(c == x[1]))
                meta.append((r["race_id"], r["date"], c))
        for r in rs:
            hist_add(H, r)
    return X, y, meta


def train(data, until):
    import lightgbm as lgb
    import numpy as np
    X, y, _ = dataset(data, until)
    m = lgb.train(PARAMS, lgb.Dataset(np.array(X), np.array(y)), ROUNDS)
    p = Path(data) / "models" / "lead.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"until": until, "n": len(y), "feat": FEAT, "model": m.model_to_string()}), encoding="utf-8")
    print(f"主導権の見込みを学習して保存 {p} {until}より前の{len(y):,}本", flush=True)


def load(data, d):
    """d の日に使ってよいモデル。無い、材料が今と違う、d 以降のレースで学習している、のどれかなら None"""
    p = Path(data) / "models" / "lead.json"
    if not p.exists():
        return None
    import lightgbm as lgb
    j = json.loads(p.read_text(encoding="utf-8"))
    if j["feat"] != FEAT or j["until"] > str(d):
        return None
    return lgb.Booster(model_str=j["model"])


def predict(model, r, H):
    """{先頭の車番: 主導権を取る見込み（0〜1）}"""
    x = rows(r, H)
    if not x:
        return {}
    import numpy as np
    p = model.predict(np.array(list(x.values())))
    # 主導権を取るのは1人なので、合計を98%にそろえる（残りは単騎など）。そろえない場合より、ずれが少し小さかった（0.5145→0.5130、S級 0.5242→0.5224）
    return {c: round(float(v) / float(p.sum()) * .98, 3) for c, v in zip(x, p)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("train")
    q.add_argument("--data", default="data")
    q.add_argument("--until", default=None, help="この日より前のレースで学習（空なら今日）")
    a = ap.parse_args(argv)
    train(a.data, a.until or datetime.now(timezone(timedelta(hours=9))).date().isoformat())


if __name__ == "__main__":
    main()
