"""
締切前のオッズ監視と、締切直前の推奨判定（ペーパートレード）。開催時間中ずっと動く。
  python -m collector.watch --data DIR --prepare   # 当日のレース一覧を先に取っておく（/tmp に保存）
  python -m collector.watch --data DIR --wait      # 前の回が終わるのを待ち、その保存分を取り込む
  python -m collector.watch --data DIR [--max-minutes 335]

引き継ぎ（監視が途切れないように）
  GitHubの1回の上限（約6時間）があるので、終わる約45分前に次の回を起動する。次の回はレース一覧の取得（数分かかる）を
  済ませてから「引き継ぎ待ち」に入る。今の回はそれを見つけたら、締切4分前以内のレースが無い瞬間に保存して終わる。
  次の回は終了を確認して最新のデータを取り込み、すぐ記録を再開する（途切れるのは1分弱）。
  手動の起動（コードの更新後など）も同じ流れで引き継ぐので、今の回を止める必要はない。
  定期実行（予備）で起動され、すでに監視が動いていれば何もせず終わる。

夜の待機（GitHubの定期実行は30分〜1時間半遅れたり飛んだりするので、朝の起動をそれに頼らない）
  その日のレースが全部終わったら、終わらずに翌朝7:50まで待機する。7:50になったら次の回を起動して終わり、
  次の回がその日のレース一覧を取って監視を始める。待機中に1回の上限が来たら次の回を起動し、次の回も7:50まで待機する。
  夜間に起動された回（手動・予備）も7:50まで待機してから準備を始める。待機中に新しい回が来たら、古い回は何もせず終わる。
  予備の定期実行は、前の回が動いていても最大2時間は控えて様子を見て、前の回が消えたら自分が引き継ぐ。

AIの採点
  起動時に採点し、その後も採点に入っていないレース（朝にまだオッズが出ていなかったレースなど）があれば30分ごとに採点し直す。

オッズの記録
  締切12分前〜3分前: 1分おき / 3分前〜締切: 20秒おき / 締切2分後: 1回
  Kドリームスのオッズ更新は約1分ごとで、前回と同じなら保存しないので、記録は3分前以降も約1分おきになる。
  保存先: DIR/odds_ts/YYYY-MM-DD/<race_id>.jsonl.gz（追記。1行 = 1時点。前回と同じなら保存しない）
    {"race_id", "at"(JST), "close", "min_to_close", "votes"(3連単の発売票数), "n", "v"(3連単オッズ、車番の順列順)}

推奨の判定
  起動時に当日の全レースをAIで採点し（DIR/live/日付.json.gz も更新）、目ごとの補正（AIの確率 ÷ 市場の確率）を覚えておく。
  締切3分前からは、取ったオッズで推奨の買い方を判定して（旧A〜E・Gは 2026-12-21 にやめた）
  DIR/paper/YYYY-MM-DD.jsonl に追記する。集計（ai/paper.py）は各レースの締切前の最後の判定を使う。
  混戦レースの買い方H/I（ai/line.py の MIXED）も同時に判定する。Iは今節・前節の短評を DIR/races/ から読む（前日分が届いたら読み直す）。

LINE の通知（急落×来やすい展開。条件は ai/kyu.py）
  締切4.1〜2.5分前の最初の記録で判定し、条件に合う目があれば LINE に1レース1通送る（collector/notify_line.py）。
  送る範囲は環境変数 KYU_LINE（S＝S級だけ / all＝全部 / off＝送らない）。LINE の設定が無ければ判定を残すだけ。
  判定は LINE に送らない級の分も DIR/paper_stack/line/YYYY-MM-DD.jsonl に書き、すぐ data ブランチへ送る（予想アシストが30秒ごとに読んで、締切前に出す）。送信は裏で行い、失敗してもオッズの記録は止めない。

全部つないだ展開予想（50〜200倍。計算は ai/tenkai_all.py。予想アシストに出すだけで、LINE には送らない）
  急落と同じ締切4.1〜2.5分前の最初の記録で7車のレースを判定し、DIR/paper_stack/yosou/YYYY-MM-DD.jsonl に1レース1行で残す（見送りは "t" が空か、全部0円）。
  買う目があればすぐ data ブランチへ送る。選手の力は裏で用意し（起動時と、前日分の結果が届いたとき）、用意できるまでは判定しない。

状態の保存: DIR/health/watch_status.json（今どのレースを見ているか、取得件数など。ダッシュボード用）
時間切れ（GitHubの1回の上限。ジョブ開始からの分数で数える）・夜の待機の終わりには /tmp/odds_watch_continue を作り、
ワークフローが次の回を起動する。
"""
import argparse
import gzip
import json
import os
import pickle
import subprocess
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .kdreams import Client, SiteDown, parse_race
from .run import Store, races_on, today_jst

JST = timezone(timedelta(hours=9))
WINDOW = 12      # 締切何分前から監視するか
FAST = 3         # 締切何分前から細かくするか（推奨の判定もここから）
STEP_SLOW, STEP_FAST = 60, 20
AFTER = 2        # 締切何分後に最後の1回を取るか
HANDOVER_AT = 45   # 上限の何分前に次の回を起動するか
CALM = 4           # 引き継ぎで終わるとき、締切何分前以内のレースが無いことを確かめるか
CALM_WAIT = 12     # その瞬間を最大何分待つか（来なければそのまま引き継ぐ）
WAIT_MAX = 20      # 次の回が前の回の終了を最大何分待つか（過ぎたら前の回を止める）
WAIT_STEP = "引き継ぎ待ち"   # odds-watch.yml のステップ名（前の回はこれで次の回の準備完了を知る）
MORNING = "07:50"  # 夜の待機を終えて当日の準備を始める時刻
GUARD_MAX = 120   # 予備の定期実行が、前の回の様子を見て控える最長の時間（分）
NIGHT = "23:30"    # これより後は当日の監視をしない
LIMIT = 335        # 1回の上限（ジョブ開始から何分。GitHub の上限は360分、ワークフローの timeout は355分）
STANDBY_MAX = 340  # 待機はジョブ開始から何分まで
RESCORE_EVERY = 30 # 採点に入っていないレースがあるとき、何分ごとに採点し直すか
CONTINUE = Path("/tmp/odds_watch_continue")
RACES_CACHE = Path("/tmp/watch_races.json")
SKIP = Path("/tmp/watch_skip")
ACTIVE = ("queued", "in_progress", "waiting", "pending", "requested")


def gh_api(path, method="GET", body=None):
    """GitHub API（このリポジトリ）。Actions の外では使わない。"""
    import urllib.request
    req = urllib.request.Request(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                                          "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        t = r.read()
        return json.loads(t) if t else {}


def in_actions():
    return bool(os.environ.get("GITHUB_RUN_ID") and os.environ.get("GITHUB_TOKEN") and os.environ.get("GITHUB_REPOSITORY"))


def other_runs():
    """自分以外の動いている odds-watch の回（古い順）。"""
    me = int(os.environ["GITHUB_RUN_ID"])
    rs = gh_api("/actions/workflows/odds-watch.yml/runs?per_page=20").get("workflow_runs", [])
    return sorted([r for r in rs if r["id"] != me and r["status"] in ACTIVE], key=lambda r: r["id"])


def successor_ready():
    """自分より新しい回が「引き継ぎ待ち」に入っているか。"""
    me = int(os.environ["GITHUB_RUN_ID"])
    for r in other_runs():
        # 予備の定期実行は、監視が動いていれば何もせず終わるので、引き継ぎ先にしない
        if r["id"] < me or r["status"] != "in_progress" or r.get("event") == "schedule":
            continue
        for j in gh_api(f"/actions/runs/{r['id']}/jobs").get("jobs", []):
            if any(s["name"] == WAIT_STEP and s["status"] == "in_progress" for s in j.get("steps", [])):
                return r["id"]
    return None


def job_minutes():
    """ジョブ開始（ワークフローの最初のステップで JOB_T0 に記録）から何分たったか。"""
    t0 = float(os.environ.get("JOB_T0") or _T_PROC)
    return (time.time() - t0) / 60


_T_PROC = time.time()


def next_morning():
    """次の 7:50（JST）。"""
    n = now_jst()
    h, m = map(int, MORNING.split(":"))
    t = n.replace(hour=h, minute=m, second=0, microsecond=0)
    return t if n < t else t + timedelta(days=1)


def standby(data, why):
    """翌朝7:50まで待つ。戻り値: "morning"（7:50になった）/ "limit"（1回の上限）/ "superseded"（新しい回が来た）"""
    until = next_morning()
    me = int(os.environ["GITHUB_RUN_ID"])
    print(now_jst().strftime("%H:%M"), f"{why}。{until:%m/%d %H:%M} まで待機する", flush=True)
    try:
        hs = data / "health"
        hs.mkdir(parents=True, exist_ok=True)
        (hs / "watch_status.json").write_text(json.dumps({"updated_at": now_jst().isoformat(timespec="seconds"),
                                                          "date": until.date().isoformat(), "state": "standby",
                                                          "note": f"夜の待機中（{until:%H:%M}に当日の準備を始める）"},
                                                         ensure_ascii=False), encoding="utf-8")
        push("odds watch standby")   # 見張り係が「固まった」と誤って再起動しないよう、待機中であることを保存
    except Exception:
        pass
    checked = 0
    while now_jst() < until:
        if job_minutes() > STANDBY_MAX:
            print(now_jst().strftime("%H:%M"), "待機中に1回の上限。次の回に待機を引き継ぐ", flush=True)
            return "limit"
        if time.time() - checked >= 300:
            checked = time.time()
            try:
                newer = [r for r in other_runs() if r["id"] > me and r.get("event") != "schedule"]
                if newer:
                    print(now_jst().strftime("%H:%M"), "新しい回が来たので、この回は終わる", [r["id"] for r in newer], flush=True)
                    return "superseded"
            except Exception as e:
                print("  ! 他の回の確認に失敗", e, flush=True)
        time.sleep(30)
    return "morning"


def assist_stale(data, d, rids=None):
    """予想アシスト用データ（assist/当日.json）を作る（作り直す）必要があるか。
    無い、今日のレース（rids）が入っていない、または前日のレースファイルが手元にあるのにそれより前の状態で作られていたら True
    （12/26 順延した開催を後から見つけたとき、アシストに入らなかったため rids も見る）"""
    p = data / "assist" / f"{d.isoformat()}.json"
    if not p.exists():
        return True
    if rids:
        try:
            have = set(json.loads(p.read_text(encoding="utf-8")).get("races") or {})
        except Exception:
            return True
        if set(rids) - have:
            return True
    y = d - timedelta(days=1)
    if not (data / "races" / str(y.year) / f"{y.isoformat()}.jsonl.gz").exists():
        return False   # 前日分がまだ届いていない。届くまで待つ
    try:
        up = json.loads(p.read_text(encoding="utf-8")).get("races_upto") or ""
    except Exception:
        return True
    return up < y.isoformat()


def assist_no_line(data, d, R):
    """予想アシスト用データを作ったときは並びが未発表で、今は並びが分かっているレース。
    並びの発表が遅い場（ミッドナイトなど）は、朝に作ったデータに主導権の見込みや連係が入らないままになっていた（12/28 は25レース、12/31 は16レース）"""
    try:
        have = json.loads((data / "assist" / f"{d.isoformat()}.json").read_text(encoding="utf-8")).get("races") or {}
    except Exception:
        return []
    return [rid for rid, r in R.items() if rid in have and not have[rid].get("pairs") and "ガールズ" not in (r.get("race_type") or "")
            and any(len(l) > 1 for l in (r.get("line") or {}).get("lines") or [])]


def dispatch_next():
    gh_api("/actions/workflows/odds-watch.yml/dispatches", "POST", {"ref": os.environ.get("GITHUB_REF_NAME") or "main"})


def prepare(data):
    """準備: 予備の定期実行なら必要か判断し、当日のレース一覧を取って /tmp に置く。"""
    SKIP.unlink(missing_ok=True)
    if in_actions() and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        try:
            older = [r for r in other_runs() if r["id"] < int(os.environ["GITHUB_RUN_ID"])]
        except Exception as e:
            print("  ! 他の回の確認に失敗", e, flush=True)
            older = []
        if older:
            # すぐには引き下がらず、しばらく予備として控える。前の回が途中で消えたら（取り消し・失敗）、この回が引き継ぐ。
            # （11/26 朝、予備が「動いている」と見て引き下がった直後に前の回が取り消され、監視が丸ごと止まったため）
            print("監視はすでに動いている。予備として最大2時間控える", [r["id"] for r in older], flush=True)
            t_guard = time.time()
            while older and time.time() - t_guard < GUARD_MAX * 60:
                time.sleep(60)
                try:
                    me, rs = int(os.environ["GITHUB_RUN_ID"]), other_runs()
                    older = [r for r in rs if r["id"] < me]
                    # 引き継ぎ用の新しい回（監視や手動が起動したもの）が来たら、予備は先に身を引く。
                    # 残っていると、前の回が終わった瞬間に予備も名乗り出て、新しい回が予備の終わりを待つ間、記録が6〜8分抜けていた（12/22〜12/30 に確認）
                    newer = [r for r in rs if r["id"] > me and r.get("event") != "schedule"]
                    if newer:
                        SKIP.write_text("1")
                        print(now_jst().strftime("%H:%M"), "引き継ぎ用の新しい回が来たので、予備は終わる", [r["id"] for r in newer], flush=True)
                        return
                except Exception as e:
                    print("  ! 他の回の確認に失敗", e, flush=True)
            if older:
                SKIP.write_text("1")
                print("前の回は動き続けているので、この回は何もしない", [r["id"] for r in older], flush=True)
                return
            print(now_jst().strftime("%H:%M"), "前の回がいなくなったので、この回が引き継ぐ", flush=True)
    hm = now_jst().strftime("%H:%M")
    if hm >= NIGHT or hm < MORNING:
        if not in_actions():
            return
        res = standby(data, "夜間に起動された")
        if res != "morning":
            SKIP.write_text("1")
            if res == "limit":
                CONTINUE.write_text("1")
            return
    d = today_jst()
    st, cli = Store(data), Client(sleep=1.0)
    for _ in range(3):
        try:
            races, _ = races_on(cli, st, d)
            RACES_CACHE.write_text(json.dumps({"date": d.isoformat(), "races": races}, ensure_ascii=False), encoding="utf-8")
            print(d, "レース一覧", len(races), flush=True)
            return
        except Exception as e:
            print("  ! レース一覧の取得に失敗", e, flush=True)
            time.sleep(120)


def wait_older(data):
    """引き継ぎ待ち: 前の回が保存して終わるのを待ち、その保存分を data に取り込む。"""
    if SKIP.exists() or not in_actions():
        return
    me, t0, cancelled = int(os.environ["GITHUB_RUN_ID"]), time.time(), False
    while True:
        try:
            older = [r for r in other_runs() if r["id"] < me]
        except Exception as e:
            print("  ! 他の回の確認に失敗", e, flush=True)
            older = []
        if not older:
            break
        waited = (time.time() - t0) / 60
        if waited > WAIT_MAX and not cancelled:
            print(f"前の回が{WAIT_MAX}分たっても終わらないので止める", [r["id"] for r in older], flush=True)
            for r in older:
                try:
                    gh_api(f"/actions/runs/{r['id']}/cancel", "POST")
                except Exception as e:
                    print("  ! 停止に失敗", r["id"], e, flush=True)
            cancelled = True
        if waited > WAIT_MAX + 5:
            print("前の回の終了を確認できないまま始める", flush=True)
            break
        time.sleep(10)
    print(f"前の回の終了を確認（{(time.time() - t0) / 60:.1f}分待った）", flush=True)
    # 前の回が保存した最新の data を取り込む（この回はまだ何も保存していないので、そのまま置き換えてよい）
    subprocess.run(f"cd '{data}' && git fetch -q --depth 1 origin data && git reset -q --hard FETCH_HEAD && git clean -fdq state", shell=True)


def now_jst():
    return datetime.now(JST)


def close_dt(d, hm):
    try:
        h, m = map(int, hm.split(":"))
    except (AttributeError, ValueError):
        return None
    return datetime(d.year, d.month, d.day, h, m, tzinfo=JST)


RES_FIRST, RES_EVERY, RES_TRIES = 8, 7, 4


def res_pending(x):
    return x["done"] and "res" not in x and x.get("res_try", 0) < RES_TRIES


def res_due(x):
    return x["close"] + timedelta(minutes=RES_FIRST + RES_EVERY * x.get("res_try", 0))


def result_brief(r):
    """予想アシスト用の結果の要約：着順（車番・決まり手・上り）と、2車単・3連単の払戻"""
    order = sorted([y for y in r["result"] if str(y.get("rank", "")).isdigit()], key=lambda y: int(y["rank"]))
    return {"order": [{"car": y["car"], "rank": int(y["rank"]), "kimarite": y.get("kimarite"), "lap": y.get("last_lap"), "sb": y.get("sb")}
                      for y in order],
            "refund": [{"bet": x["bet"], "combo": x["combo"], "payout": x.get("payout"), "pop": x.get("pop")}
                       for x in r.get("refund", []) if x.get("bet") in ("2車単", "3連単")]}


def write_results(data, d, todo):
    """終わったレースの結果を live/YYYY-MM-DD-results.json に足していく（引き継いだ前の回の分も残す）"""
    try:
        p = data / "live" / f"{d.isoformat()}-results.json"
        old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        old.update({rid: x["res"] for rid, x in todo.items() if x.get("res")})
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(old, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception as e:
        print("  ! 結果の保存に失敗", e, flush=True)


def write_moves(data, todo):
    """予想アシスト用に、各レースのオッズの動き（最初に見た時点→今）を live/moves.json に書く"""
    try:
        from ai.assist import moves_for
        races = {}
        for rid, x in todo.items():
            if x.get("base") and x.get("now") and x["base"] is not x["now"]:
                m = moves_for(x["n"], x["base"], x["now"])
                if m:
                    # 買い目の採点用に、今のオッズ全部も載せる（3連単、車番の順列順）
                    m["n"] = x["n"]
                    m["v"] = [round(float(o), 1) if o else 0 for o in x["now"][2]]
                    races[rid] = m
        (data / "live").mkdir(parents=True, exist_ok=True)
        (data / "live" / "moves.json").write_text(json.dumps({"updated_at": now_jst().isoformat(timespec="seconds"), "races": races},
                                                            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except Exception as e:
        print("  ! オッズの動きの保存に失敗", e, flush=True)


def push(msg):
    subprocess.run("cd data && (git checkout -- state 2>/dev/null; git clean -fdq state 2>/dev/null); cd .. && "
                   f"bash tools/data_branch.sh push '{msg}'", shell=True)


def score_today(data, d, races):
    """AIで採点し、レースごとの補正（AIの確率 ÷ 市場の確率）を返す。失敗しても監視は続ける。"""
    try:
        from ai.live import write_live
        from ai import line
        meta = pickle.load(open(data / "models" / "latest.pkl", "rb"))
        scores = write_live(data, d, meta, races)
        fac = {}
        for rid, s in scores.items():
            p, q = np.array(s["p"]), np.array(s["q"])
            fac[rid] = np.where(q > 0, p / np.where(q > 0, q, 1), 0)
        return fac, line
    except Exception:
        traceback.print_exc()
        print("  ! AIの採点に失敗（オッズの記録だけ続ける）", flush=True)
        return {}, None


_HIST = {"key": None, "hist": None}


def review_hist(data, d):
    """買い方I用：今節・前節の短評（data の races/ から）。前日分が届いたら（最新のファイルが変わったら）読み直す。"""
    try:
        import glob
        files = sorted(glob.glob(f"{data}/races/{d.year}/*.jsonl.gz"))
        key = (d.isoformat(), files[-1] if files else None)
        if _HIST["key"] != key:
            from ai import line
            _HIST.update(key=key, hist=line.review_flags(str(data), d.isoformat()))
            print("  短評の記録を読み込み", len(_HIST["hist"]), "人", key[1], flush=True)
        return _HIST["hist"]
    except Exception as e:
        print("  ! 短評の読み込みに失敗", e, flush=True)
        return None


def judge(line, r, fac, v, ref=None, hist=None):
    """その時点のオッズで推奨A/Bを判定。ref（締切3分前ごろのオッズ）があれば、直前の動きを使う買い方C/D/Eも判定。
    買い方G（S級で4番人気以下が頭・同ラインの2着・10〜30倍）はオッズの形だけで判定する。
    買い方H/I（混戦レースだけ。ai/line.py の MIXED）もオッズの形と短評（hist）で判定する。"""
    o = np.array([x or 0 for x in v], float)
    q = np.where(o > 0, 1 / np.where(o > 0, o, 1), 0)
    if q.sum() <= 0:
        return None
    by = {}
    if line.PICKS and fac is not None and len(o) == len(fac):   # AIの期待値で選ぶ買い方（今は無し）
        p = q / q.sum() * fac
        p = p / p.sum() if p.sum() > 0 else p
        by = {k: line.picks(r, p, o, rule) for k, rule in line.PICKS.items()}
    if ref is not None and hasattr(line, "late_picks"):
        by.update(line.late_picks(r, by, o, ref))
    if hasattr(line, "pattern_picks"):
        try:
            by.update(line.pattern_picks(r, o))   # 買い方G（オッズの形だけで選ぶ）
        except Exception as e:
            print("  ! 買い方Gの判定に失敗", r.get("race_id"), e, flush=True)
    if hasattr(line, "mixed_picks"):
        try:
            by.update(line.mixed_picks(r, o, hist))   # 買い方H/I（混戦レースだけ）
        except Exception as e:
            print("  ! 買い方H/Iの判定に失敗", r.get("race_id"), e, flush=True)
    return by


LINE_FROM, LINE_TO = 4.1, 2.5   # 締切何分前の記録で、急落×来やすい展開の目を判定して LINE に送るか
_KYU = {"types": None, "read": False, "done": [], "threads": []}   # done＝判定が終わり、まだファイルに書いていない分


def notify_kyu(data, d, rid, x, r, f, mins):
    """急落×来やすい展開の目を判定し、LINE に送る。1レース1回だけ。何が起きてもオッズの記録は止めない"""
    if x.get("kyu") or not LINE_TO <= mins < LINE_FROM:
        return
    x["kyu"] = True
    try:
        import threading
        from ai import kyu
        from . import notify_line
        if not _KYU["read"]:
            _KYU.update(read=True, types=kyu.load_types(data))
        t = kyu.live(r, f, _KYU["types"]) if _KYU["types"] else []
        if not t:
            return
        log = data / "paper_stack" / "line" / f"{d.isoformat()}.jsonl"
        if log.exists() and f'"race_id": "{rid}"' in log.read_text(encoding="utf-8"):
            return   # 引き継ぐ前の回がもう判定している
        cls, mode = kyu.cls_of(r), os.environ.get("KYU_LINE", "off")
        rec = {"race_id": rid, "label": x["label"], "cls": cls, "at": now_jst().isoformat(timespec="seconds"), "min": round(mins, 2), "t": t,
               "line": mode == "all" or (mode == "S" and cls == "S"), "sent": False}

        if not rec["line"]:   # LINE に送らない目（A級など）は、予想アシストに出すだけ
            _KYU["done"].append(rec)
            print(now_jst().strftime("%H:%M"), "急落×来やすい展開", x["label"], len(t), "点（予想アシストに出す）", flush=True)
            return

        def _send():   # LINE が遅くてもオッズの取得を待たせないよう、裏で送る
            try:
                rec["sent"] = notify_line.send(kyu.message(x["label"], x["close"].strftime("%H:%M"), mins, t))
            except Exception as e:
                print("  ! 急落の通知に失敗", rid, type(e).__name__, flush=True)
            _KYU["done"].append(rec)
            print(now_jst().strftime("%H:%M"), "急落×来やすい展開", x["label"], len(t), "点", "LINEに送信" if rec["sent"] else "（LINEに送れず）", flush=True)
        th = threading.Thread(target=_send, daemon=True)
        _KYU["threads"].append(th)
        th.start()
    except Exception as e:
        print("  ! 急落の判定に失敗", rid, type(e).__name__, e, flush=True)


_ZEN = {"live": None, "busy": False, "at": 0.0, "done": []}   # live＝全部つないだ展開予想の計算（ai/tenkai_all.py の Live）


def ready_zen(data, d):
    """全部つないだ展開予想の用意（選手の力を前日まで進める）。数十秒かかるので裏で行う。前日分の結果が後から届いたら作り直す"""
    if _ZEN["busy"] or time.time() - _ZEN["at"] < 600:
        return
    _ZEN["at"] = time.time()
    try:
        from ai import tenkai_buy
        L = _ZEN["live"]
        last = max((Path(f).name[:10] for f in tenkai_buy.race_files(data, (d - timedelta(days=9)).isoformat()) if Path(f).name[:10] < d.isoformat()), default="")
        if L and L.upto >= last:
            return
    except Exception as e:
        print("  ! 展開予想の用意の確認に失敗", type(e).__name__, e, flush=True)
        return

    def _make():
        try:
            from ai import tenkai_all
            t = time.time()
            _ZEN["live"] = tenkai_all.Live(data, d.isoformat())
            print(now_jst().strftime("%H:%M"), "展開予想の用意ができた", _ZEN["live"].upto, "までの結果", f"{time.time() - t:.0f}秒", flush=True)
        except Exception as e:
            print("  ! 展開予想の用意に失敗（10分後にやり直す）", type(e).__name__, e, flush=True)
        finally:
            _ZEN["busy"] = False
    import threading
    _ZEN["busy"] = True
    threading.Thread(target=_make, daemon=True).start()


def judge_zen(data, d, rid, x, r, v, mins):
    """全部つないだ展開予想で、50〜200倍の買う目を判定する。1レース1回だけ。何が起きてもオッズの記録は止めない"""
    if x.get("zen") or not LINE_TO <= mins < LINE_FROM or not _ZEN["live"]:
        return
    x["zen"] = True
    try:
        from ai import kyu
        log = data / "paper_stack" / "yosou" / f"{d.isoformat()}.jsonl"
        if len(r.get("entries") or []) != 7 or kyu.is_girls(r) or (log.exists() and f'"race_id": "{rid}"' in log.read_text(encoding="utf-8")):
            return   # 7車以外、または引き継ぐ前の回がもう判定している
        g = _ZEN["live"].judge(r, v)
        _ZEN["done"].append({"race_id": rid, "label": x["label"], "date": d.isoformat(), "venue": r.get("venue"), "race_no": r.get("race_no"), "cls": kyu.cls_of(r),
                             "at": now_jst().isoformat(timespec="seconds"), "min": round(mins, 2), **(g or {"t": []})})
        if g and any(t[4] for t in g["t"]):
            print(now_jst().strftime("%H:%M"), "展開予想", x["label"], [(t[0], t[1], t[4]) for t in g["t"] if t[4]], flush=True)
    except Exception as e:
        print("  ! 展開予想の判定に失敗", rid, type(e).__name__, e, flush=True)


def write_zen(data, d):
    """判定した展開予想をファイルに残す。買う目があれば True（すぐ data ブランチへ送る）"""
    new = False
    try:
        if _ZEN["done"]:
            log = data / "paper_stack" / "yosou" / f"{d.isoformat()}.jsonl"
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as f:
                while _ZEN["done"]:
                    rec = _ZEN["done"].pop(0)
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    new = new or any(t[4] for t in rec["t"])
    except Exception as e:
        print("  ! 展開予想の保存に失敗", e, flush=True)
    return new


def write_kyu(data, d, wait=0):
    """判定した目をファイルに残す。data への書き込みは本体だけで行う（裏で書くと、data ブランチへの保存とぶつかるため）。wait＝送信中の分を最大何秒待つか。
    新しく書いたら True（予想アシストに締切前に出すため、3分おきの保存を待たずにすぐ data ブランチへ送る）"""
    new = False
    try:
        for th in _KYU["threads"] if wait else ():
            th.join(wait)
        if _KYU["done"]:
            log = data / "paper_stack" / "line" / f"{d.isoformat()}.jsonl"
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as f:
                while _KYU["done"]:
                    f.write(json.dumps(_KYU["done"].pop(0), ensure_ascii=False) + "\n")
                    new = True
    except Exception as e:
        print("  ! 急落の判定の保存に失敗", e, flush=True)
    return new


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--max-minutes", type=float, default=LIMIT, help="ジョブ開始から何分で次の回に引き継ぐか")
    ap.add_argument("--push-every", type=float, default=3, help="何分ごとに data ブランチへ保存するか（予想アシストのオッズの動きを早く見せるため3分）")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--prepare", action="store_true", help="レース一覧を先に取るだけ")
    ap.add_argument("--wait", action="store_true", help="前の回の終了を待つだけ")
    a = ap.parse_args(argv)
    if a.prepare:
        return prepare(a.data)
    if a.wait:
        return wait_older(a.data)
    if SKIP.exists():
        print("この回は何もしない（監視はすでに動いている）")
        return
    t0 = time.time()
    d = today_jst()
    hs = a.data / "health"
    hs.mkdir(parents=True, exist_ok=True)

    def status(**kw):
        try:
            (hs / "watch_status.json").write_text(json.dumps({"updated_at": now_jst().isoformat(timespec="seconds"), "date": d.isoformat(),
                                                              "started_at": datetime.fromtimestamp(t0, JST).isoformat(timespec="seconds"), **kw},
                                                             ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    if now_jst().strftime("%H:%M") >= NIGHT:
        print("本日の監視は終了時刻を過ぎています")
        status(state="done", note="本日の監視は終了")
        if in_actions() and standby(a.data, "本日の監視は終了") != "superseded":
            CONTINUE.write_text("1")
        return
    st, cli = Store(a.data), Client(sleep=1.0)
    status(state="starting", note="当日のレースを取得中")
    races = None
    try:
        c = json.loads(RACES_CACHE.read_text(encoding="utf-8"))
        if c.get("date") == d.isoformat():
            races = c["races"]
            print("準備で取ったレース一覧を使う", len(races), flush=True)
    except Exception:
        pass
    for _ in range(0 if races is not None else 3):
        try:
            races, _ = races_on(cli, st, d)
            break
        except Exception as e:
            print("  ! レース一覧の取得に失敗", e, flush=True)
            time.sleep(120)
    if races is None:
        # 一覧が取れない（サイトの障害など）。その日を丸ごと逃さないよう、少し待って次の回でやり直す
        print("レース一覧が取れないので、5分後に次の回でやり直す", flush=True)
        status(state="starting", note="レース一覧が取れず、やり直し待ち")
        if in_actions():
            time.sleep(300)
            CONTINUE.write_text("1")
        return
    R = {r["race_id"]: r for r in races}
    todo = {}
    for r in races:
        c = close_dt(d, r.get("close_time"))
        if c and not r["result"] and c > now_jst() - timedelta(minutes=AFTER):
            todo[r["race_id"]] = {"url": r["url"], "close": c, "next": c - timedelta(minutes=WINDOW), "last": None, "done": False,
                                  "label": f"{r['venue']}{r['race_no']}R"}
    print(d, "監視対象", len(todo), "レース", flush=True)
    # AIの採点は数分かかるので、裏で行い、その間もオッズの記録は続ける
    import threading
    ai = {"fac": {}, "line": None, "ready": False, "busy": False, "at": time.time()}

    def _score():
        ai["busy"] = True
        try:
            # 画面用の当日一覧は全レースで作る（引き継ぎ後も締切済みのレース名が消えないように）。
            # R は監視中に取った最新のページで更新されるので、朝はオッズが無かったレースも後で採点できる
            f, l = score_today(a.data, d, list(R.values()))
            if l is not None:
                ai["fac"].update(f)
                ai["line"] = l
            print(now_jst().strftime("%H:%M"), "採点", len(f), "レース", flush=True)
        finally:
            ai.update(ready=True, busy=False, at=time.time())

    asst = {"busy": False, "at": time.time(), "full": time.time(), "run": None}   # 予想アシスト用データの作り直し（at＝最後に確かめた時刻、full＝最後に作り直した時刻）
    if todo:
        # 採点は数分かかるので、先に出走表だけ保存しておく（選手カルテの「今日のレース」が朝から見られるように）
        if not (a.data / "live" / f"{d.isoformat()}.json.gz").exists():
            try:
                from ai.live import write_live
                write_live(a.data, d, None, list(R.values()), score=False)
            except Exception as e:
                print("  ! 出走表の先行保存に失敗", e, flush=True)
        threading.Thread(target=_score, daemon=True).start()
        # 予想アシスト用：ライン内の連係と、同じレースの相手との対戦成績（過去のレースを読むので背景で）
        # 前日分の結果（collect-daily）がまだ届いていない朝に作ると、今節の記録が初日だけになる。
        # 届いたら（保存のたびに data を取り込むので、その後に気づける）作り直す
        def _pairs():
            asst["busy"] = True
            try:
                from ai.assist import build_pairs
                build_pairs(a.data, d, list(R.values()))
                print(now_jst().strftime("%H:%M"), "連係・対戦の実績・今節の記録を保存", flush=True)
            except Exception as e:
                print("  ! 連係・対戦の実績の作成に失敗", e, flush=True)
            finally:
                asst["busy"] = False
        asst["run"] = _pairs
        if assist_stale(a.data, d, list(R)) or assist_no_line(a.data, d, R):
            asst["at"] = time.time()
            threading.Thread(target=_pairs, daemon=True).start()
    folder = a.data / "odds_ts" / d.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    paper = a.data / "paper" / f"{d.isoformat()}.jsonl"
    paper.parent.mkdir(parents=True, exist_ok=True)
    last_push, last_stat = 0, time.time()   # 最初の1周のあとすぐ保存（状態を早く見せる）
    last_health = time.time() - 1500         # 起動の約5分後に1回目
    stat = {"ok": 0, "same": 0, "no_html": 0, "no_odds": 0, "errors": 0, "judged": 0, "picks": 0}
    warned = set()
    ho = {"dispatched": False, "ready": None, "since": None, "checked": 0}
    handed = False
    while True:
        if all(x["done"] and not res_pending(x) for x in todo.values()):
            break
        el = job_minutes()
        ready_zen(a.data, d)
        # 予想アシスト用データが前日分の結果より前に作られていたら、届いた後に作り直す（10分ごとに確認）
        if asst["run"] and not asst["busy"] and time.time() - asst["at"] >= 600:
            asst["at"] = time.time()
            if assist_stale(a.data, d, list(R)):
                print(now_jst().strftime("%H:%M"), "前日分の結果が届いたので、予想アシスト用データ（今節の記録）を作り直す", flush=True)
                asst["full"] = time.time()
                threading.Thread(target=asst["run"], daemon=True).start()
            elif time.time() - asst["full"] >= 3600:   # 作り直しは1〜2分かかるので、並びの分は1時間に1回まで
                late = assist_no_line(a.data, d, R)
                if late:
                    print(now_jst().strftime("%H:%M"), "並びが後から出たレース", len(late), "→ 予想アシスト用データを作り直す", flush=True)
                    asst["full"] = time.time()
                    threading.Thread(target=asst["run"], daemon=True).start()
        # 採点に入っていない締切前のレースがあれば、30分ごとに採点し直す（入っていないと推奨の判定ができない）
        if ai["ready"] and not ai["busy"] and time.time() - ai["at"] >= RESCORE_EVERY * 60:
            miss = [rid for rid, x in todo.items() if not x["done"] and rid not in ai["fac"]
                    and (x["close"] - now_jst()).total_seconds() > (FAST + 2) * 60]
            ai["at"] = time.time()
            if miss:
                print(now_jst().strftime("%H:%M"), "採点に入っていないレース", len(miss), "→ 採点し直す", flush=True)
                threading.Thread(target=_score, daemon=True).start()
        if in_actions():
            # 上限が近づいたら次の回を起動（次の回は準備を済ませてから「引き継ぎ待ち」に入る）
            if el > a.max_minutes - HANDOVER_AT and not ho["dispatched"]:
                try:
                    dispatch_next()
                    ho["dispatched"] = True
                    print(now_jst().strftime("%H:%M"), "次の回を起動（準備ができたら引き継ぐ）", flush=True)
                except Exception as e:
                    print("  ! 次の回の起動に失敗", e, flush=True)
            # 次の回（手動の起動も含む）の準備ができたか、1分ごとに確認
            if not ho["ready"] and time.time() - ho["checked"] >= 60:
                ho["checked"] = time.time()
                try:
                    ho["ready"] = successor_ready()
                    if ho["ready"]:
                        ho["since"] = time.time()
                        print(now_jst().strftime("%H:%M"), "次の回の準備ができた", ho["ready"], flush=True)
                except Exception as e:
                    print("  ! 次の回の確認に失敗", e, flush=True)
            if ho["ready"]:
                soon = [x for x in todo.values() if not x["done"] and 0 < (x["close"] - now_jst()).total_seconds() / 60 <= CALM]
                if not soon or (time.time() - ho["since"]) / 60 > CALM_WAIT:
                    print(now_jst().strftime("%H:%M"), "次の回に引き継いで終わる", "（締切直前のレースあり）" if soon else "", flush=True)
                    handed = True
                    break
        if el > a.max_minutes:
            if not ho["ready"]:
                CONTINUE.write_text("1")   # 次の回をワークフローで起動
            print("時間切れ。次の回に引き継ぎます", flush=True)
            break
        now = now_jst()
        due = sorted([(rid, x) for rid, x in todo.items() if not x["done"] and x["next"] <= now], key=lambda t: t[1]["close"])
        for rid, x in due:
            try:
                html = cli.get(x["url"])
            except SiteDown as e:
                print("  ! サイト応答なし", e, flush=True)
                cli.fail_streak = 0
                time.sleep(60)
                break
            at = now_jst()
            mins = (x["close"] - at).total_seconds() / 60
            try:
                r = parse_race(html, x["url"]) if html else None
                if r and r.get("entries") and r.get("race_id") == rid:
                    R[rid] = r        # 採点し直すときに最新のページ（オッズ）を使う
                t = (r or {}).get("odds", {}).get("3連単")
                if not html:
                    stat["no_html"] += 1
                    print(f"  ! 取得失敗 {rid} あと{mins:.1f}分 状態{getattr(cli, 'last_status', '?')}", flush=True)
                elif not t:
                    stat["no_odds"] += 1
                    if rid not in warned:
                        warned.add(rid)
                        title = (r or {}).get("title_raw") or html[:200].replace("\n", " ")
                        print(f"  ! オッズなし {rid} あと{mins:.1f}分 長さ{len(html)} {title[:120]}", flush=True)
                if t:
                    key = (tuple(t["v"]), r["odds"].get("votes", {}).get("3連単"))
                    if key != x["last"]:
                        with gzip.open(folder / f"{rid}.jsonl.gz", "at", encoding="utf-8") as f:
                            f.write(json.dumps({"race_id": rid, "at": at.isoformat(timespec="seconds"), "close": x["close"].strftime("%H:%M"),
                                                "min_to_close": round(mins, 2), "votes": key[1], "n": t["n"], "v": t["v"]}, ensure_ascii=False) + "\n")
                        x["last"] = key
                        stat["ok"] += 1
                        # 予想アシスト用：最初に見た時点と今のオッズ（live/moves.json に出す）
                        snap = (at.strftime("%H:%M"), mins, t["v"])
                        x.setdefault("base", snap)
                        x["now"] = snap
                        x["n"] = t["n"]
                        if mins >= 2.5:
                            x["ref"] = t["v"]   # 締切3分前ごろのオッズ（直前の動きの基準）
                        notify_kyu(a.data, d, rid, x, R[rid], folder / f"{rid}.jsonl.gz", mins)
                        judge_zen(a.data, d, rid, x, R[rid], t["v"], mins)
                        # 締切3分前〜締切: 推奨の判定（ペーパートレード）
                        # 混戦の買い方H/IはAIを使わないので、AIの採点を待たずに判定する
                        if 0 < mins <= FAST:
                            from ai import line as _line
                            pk = judge(ai["line"] or _line, R[rid], ai["fac"].get(rid), t["v"], x.get("ref"), review_hist(a.data, d))
                            if pk is not None:
                                with open(paper, "a", encoding="utf-8") as f:
                                    f.write(json.dumps({"race_id": rid, "label": x["label"], "at": at.isoformat(timespec="seconds"), "src": "watch",
                                                        "min_to_close": round(mins, 2), "close_time": x["close"].strftime("%H:%M"),
                                                        "picks": next(iter(pk.values()), []), "picks_by": pk}, ensure_ascii=False) + "\n")
                                stat["judged"] += 1
                                stat["picks"] += sum(len(v) for v in pk.values())
                    else:
                        stat["same"] += 1
                if r and r.get("result") and "res" not in x:
                    x["res"] = result_brief(r)
                if mins < -AFTER + 0.01 or (r and r.get("result")):
                    x["done"] = True
                elif mins <= 0:
                    x["next"] = x["close"] + timedelta(minutes=AFTER)
                else:
                    x["next"] = at + timedelta(seconds=STEP_FAST if mins <= FAST else STEP_SLOW)
            except Exception:
                stat["errors"] += 1
                traceback.print_exc()
                x["next"] = at + timedelta(seconds=STEP_SLOW)
                if mins < -AFTER:
                    x["done"] = True
        # 予想アシスト用：終わったレースの結果を、締切8分後から取りに行く（確定が遅いときは7分おきに最大4回）
        for rid, x in todo.items():
            if res_pending(x) and now_jst() >= res_due(x):
                x["res_try"] = x.get("res_try", 0) + 1
                try:
                    html = cli.get(x["url"])
                    r = parse_race(html, x["url"]) if html else None
                    if r and r.get("result"):
                        x["res"] = result_brief(r)
                except SiteDown:
                    break
                except Exception as e:
                    print("  ! 結果の取得に失敗", rid, e, flush=True)
        upcoming = sorted([x for x in todo.values() if not x["done"]], key=lambda x: x["close"])
        watching = [x for x in upcoming if x["close"] - timedelta(minutes=WINDOW) <= now_jst()]
        status(state="watching", targets=len(todo), left=len(upcoming), stat=stat, ai_ready=ai["ready"],
               watching=[{"race": x["label"], "close": x["close"].strftime("%H:%M")} for x in watching[:6]],
               next=[{"race": x["label"], "close": x["close"].strftime("%H:%M")} for x in upcoming[:3]])
        if time.time() - last_stat >= 600:
            print(now_jst().strftime("%H:%M"), "取得", stat, "残り", len(upcoming), "レース", "失敗連続", cli.fail_streak, flush=True)
            last_stat = time.time()
        # 見張り係（health）を30分ごとに起こす。GitHubの定期実行は飛ぶことが多いため、監視が動いている間はこちらから起動する
        if not a.no_push and time.time() - last_health >= 1800:
            subprocess.run("gh workflow run health.yml --ref main", shell=True)
            last_health = time.time()
        new = write_kyu(a.data, d)
        new = write_zen(a.data, d) or new
        if not a.no_push and (new or (time.time() - last_push) / 60 >= a.push_every):
            write_moves(a.data, todo)
            write_results(a.data, d, todo)
            push("odds watch")
            last_push = time.time()
        nxt = min([x["next"] for x in todo.values() if not x["done"]] + [res_due(x) for x in todo.values() if res_pending(x)], default=now_jst())
        time.sleep(min(max((nxt - now_jst()).total_seconds(), 2), 60))
    write_kyu(a.data, d, wait=16)
    write_zen(a.data, d)
    write_moves(a.data, todo)
    write_results(a.data, d, todo)   # 最後の保存（ワークフローの最後の push で data ブランチへ）
    finished = all(x["done"] for x in todo.values()) and not handed
    status(state="done" if finished else "handover", targets=len(todo),
           left=sum(not x["done"] for x in todo.values()), stat=stat)
    print("保存", stat, flush=True)
    if finished and in_actions():
        # 今日のレースは全部終わった。翌朝7:50まで待機して、次の回を起動する（朝の定期実行の遅れに頼らない）
        if standby(a.data, "今日のレースは全て終了") != "superseded":
            CONTINUE.write_text("1")


if __name__ == "__main__":
    main()
