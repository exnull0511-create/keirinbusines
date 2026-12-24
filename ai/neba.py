"""
インネバ（内で粘る）と飛びつきを、レース後の短評から Gemini に読ませて「誰が・誰に・本当に起きたか」を記録し、選手ごとに数える。

使い方:
  python -m ai.neba run --data data [--limit 800] [--interval 1] [--workers 4]   短評を読ませて記録（済んだレースは飛ばす）
  python -m ai.neba summary --data data                                          選手ごとの集計を作り直す

対象: data/races/*/*.jsonl.gz のうち、短評（review.summary）に「粘」「飛び付」「飛びつ」「番手争い」「競り」が出てくるレース
保存先:
  data/neba/events.jsonl   1行1レース {"race_id","date","venue","race_no","class","events":[{
        "kind": "インネバ"/"飛びつき", "car": した選手の車番, "name": 名前, "target_car": 粘った・飛びついた相手（位置を争った選手）,
        "target_name", "actual": 本当に起きたか（つもり・警戒だけなら false）, "outcome": "取り切った"/"併走のまま"/"取れなかった"/"不明",
        "quote": 根拠の文}], "err": 失敗したときの理由}
  data/neba/riders.json    {"updated", "races": 読ませたレース数, "riders": {名前: {"イン","飛","取り切った","短評のある出走","例":[...]}}}（同じレースの同じ選手は1回）
    「短評のある出走」＝短評が付いているレースに出た回数（その選手がインネバ・飛びつきをする割合の分母）
"""
import argparse
import glob
import gzip
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

PAT = re.compile(r"粘|飛び?付|飛びつ|番手(争い|競り)|競り")
SCHEMA = {
    "type": "object",
    "properties": {
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["インネバ", "飛びつき"]},
                    "car": {"type": ["integer", "null"]},
                    "target_car": {"type": ["integer", "null"]},
                    "actual": {"type": "boolean"},
                    "outcome": {"type": "string", "enum": ["取り切った", "併走のまま", "取れなかった", "不明"]},
                    "quote": {"type": "string"},
                },
                "required": ["kind", "car", "target_car", "actual", "outcome", "quote"],
            },
        }
    },
    "required": ["events"],
}


def prompt(r: dict) -> str:
    lines = (r.get("line") or {}).get("lines") or []
    ln = "　".join("-".join(str(c) for c in l) for l in lines)
    ents = "\n".join(f"{e['car']}番 {e.get('name', '')}（{e.get('pref', '')}・{e.get('style', '')}）" for e in r.get("entries") or [])
    return f"""競輪のレース後の記事を読んで、「インネバ」と「飛びつき」をすべて抜き出してください。

用語:
- インネバ：押さえられた（叩かれた）選手が、下がらずに内側で粘り、主導権を取ったラインの番手（や3番手）の位置を内から争うこと。「内で粘る」「イン粘り」「番手で粘る」「粘られた」など。
- 飛びつき：別のラインの選手が、主導権を取ったラインの番手（や3番手）の位置に外から・後ろから入り込むこと。「番手に飛び付く」「ハコに飛び付き」など。
- 先行選手がゴールまで「粘り込む」「粘りに粘って」は、どちらでもないので含めない。

注意:
- car は「した選手」の車番、target_car は「位置を争われた選手（もともとそこにいた番手など）」の車番。「AがBに飛び付いた」なら、した選手は A。「Cに粘られた」と言っているのが D なら、した選手は C、target は D。
- 選手のコメントで「飛び付こうと思った」「飛び付かれないように」「粘られるのを警戒」など、実際には起きていないものは actual を false にする。
- 分からない車番は null。記事に1つも無ければ events は空。
- quote は根拠の部分をそのまま短く（60字以内）。

並び予想: {ln}
出走:
{ents}

記事:
{(r.get('review') or {}).get('summary', '')}
"""


def candidates(data: Path) -> list[dict]:
    out = []
    for f in sorted(glob.glob(str(data / "races/*/*.jsonl.gz"))):
        for l in gzip.open(f, "rt"):
            r = json.loads(l)
            s = (r.get("review") or {}).get("summary", "") if isinstance(r.get("review"), dict) else ""
            if s and PAT.search(s):
                out.append(r)
    return out


def done_ids(data: Path) -> set:
    p = data / "neba/events.jsonl"
    if not p.exists():
        return set()
    return {json.loads(l)["race_id"] for l in open(p, encoding="utf-8") if '"err"' not in l or '"err": ""' in l}


def run(a):
    from collector.video import Gemini
    data = Path(a.data)
    (data / "neba").mkdir(parents=True, exist_ok=True)
    done = done_ids(data)
    todo = [r for r in candidates(data) if r["race_id"] not in done]
    todo.sort(key=lambda r: r["race_id"][2:], reverse=True)
    todo = todo[: a.limit]
    print(f"対象 {len(todo)} レース（済 {len(done)}）model={a.model}", flush=True)
    gem = Gemini(os.environ["GEMINI_API_KEY"], a.model, a.interval)
    lock = threading.Lock()
    out = open(data / "neba/events.jsonl", "a", encoding="utf-8")
    cnt = {"ok": 0, "ng": 0, "ev": 0}

    def work(r):
        try:
            res, use, err = gem.ask(None, prompt(r), SCHEMA)
            E = {e["car"]: e.get("name", "") for e in r.get("entries") or []}
            evs = []
            for e in (res or {}).get("events") or []:
                e["name"], e["target_name"] = E.get(e.get("car"), ""), E.get(e.get("target_car"), "")
                evs.append(e)
            rec = {"race_id": r["race_id"], "date": r["date"], "venue": r["venue"], "race_no": r.get("race_no"),
                   "class": (r.get("race_type") or "")[:1], "events": evs, "err": "" if res is not None else (err or "応答なし")[:200]}
        except Exception as ex:  # noqa: BLE001
            rec = {"race_id": r["race_id"], "date": r["date"], "events": [], "err": repr(ex)[:200]}
        with lock:
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            cnt["ok" if not rec["err"] else "ng"] += 1
            cnt["ev"] += sum(1 for e in rec["events"] if e.get("actual"))
            n = cnt["ok"] + cnt["ng"]
            if n % 50 == 0:
                print(f"  {n}/{len(todo)} 済　失敗 {cnt['ng']}　起きた件数 {cnt['ev']}", flush=True)
            if rec["err"]:
                print(f"  ! 失敗 {r['race_id']} {rec['err'][:120]}", flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(work, todo))
    out.close()
    print(f"終了 成功 {cnt['ok']} 失敗 {cnt['ng']} 起きた件数 {cnt['ev']}", flush=True)
    summary(a)


def summary(a):
    data = Path(a.data)
    p = data / "neba/events.jsonl"
    if not p.exists():
        return
    recs = {}
    for l in open(p, encoding="utf-8"):
        x = json.loads(l)
        if not x.get("err"):
            recs[x["race_id"]] = x
    R = {}
    starts = {}
    for f in sorted(glob.glob(str(data / "races/*/*.jsonl.gz"))):
        for l in gzip.open(f, "rt"):
            r = json.loads(l)
            if isinstance(r.get("review"), dict) and r["review"].get("summary"):
                for e in r.get("entries") or []:
                    starts[e.get("name", "")] = starts.get(e.get("name", ""), 0) + 1
    for x in recs.values():
        seen = set()  # 同じレースで同じ選手を2回数えない（1つの動きがインネバと飛びつきの両方に書かれることがある）
        for e in x["events"]:
            if not e.get("actual") or not e.get("name") or e["name"] in seen:
                continue
            seen.add(e["name"])
            k = "イン" if e["kind"] == "インネバ" else "飛"
            d = R.setdefault(e["name"], {"イン": 0, "飛": 0, "取り切った": 0, "例": []})
            d[k] += 1
            d["取り切った"] += e.get("outcome") == "取り切った"
            if len(d["例"]) < 5:
                d["例"].append(f"{x['date']} {x.get('venue', '')}{x.get('race_no', '')}R {e['kind']}（相手 {e.get('target_name') or '?'}・{e.get('outcome')}）{e.get('quote', '')}")
    for n, d in R.items():
        d["短評のある出走"] = starts.get(n, 0)
    out = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "races": len(recs),
           "riders": dict(sorted(R.items(), key=lambda kv: -(kv[1]["イン"] + kv[1]["飛"])))}
    (data / "neba/riders.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"集計 {len(recs)} レース　選手 {len(R)} 人 → neba/riders.json", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    q = sp.add_parser("run")
    q.add_argument("--data", default="data")
    q.add_argument("--limit", type=int, default=800)
    q.add_argument("--interval", type=float, default=1.0)
    q.add_argument("--workers", type=int, default=4)
    q.add_argument("--model", default=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"))
    s = sp.add_parser("summary")
    s.add_argument("--data", default="data")
    a = ap.parse_args(argv)
    (run if a.cmd == "run" else summary)(a)


if __name__ == "__main__":
    main()
