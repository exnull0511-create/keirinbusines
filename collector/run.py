"""
競輪データ収集 CLI

  python -m collector.run collect  --data DIR [--date YYYY-MM-DD]
  python -m collector.run backfill --data DIR --start 2024-01-01 [--end YYYY-MM-DD] [--max-minutes 30]

保存先:
  DIR/races/YYYY/YYYY-MM-DD.jsonl.gz   1行=1レース（出走表・並び・コメント・結果・払戻・確定オッズ・戦評）
  DIR/state/done.txt                    取得が完了した日付
  DIR/state/meets/YYYYMM.json           月ごとの開催情報キャッシュ
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .kdreams import BASE, Client, SiteDown, meet_info, meets_in_month, parse_race, race_url, slug_in_schedule

JST = timezone(timedelta(hours=9))


def today_jst() -> date:
    return datetime.now(JST).date()


SCHEMA = "3"


class Store:
    def __init__(self, root: Path):
        self.root = root
        (root / "state" / "meets").mkdir(parents=True, exist_ok=True)
        sp = root / "state" / "schema.txt"
        if not sp.exists() or sp.read_text().strip() != SCHEMA:
            # データ形式が変わったら全日付を取り直す。古いファイルは上書きされるまで残す（分析を止めない）
            (root / "state" / "done.txt").unlink(missing_ok=True)
            sp.write_text(SCHEMA + "\n")
        self.done_path = root / "state" / "done.txt"
        self.done = set(self.done_path.read_text().split()) if self.done_path.exists() else set()
        # 修復: データファイルの無い「完了」日付と、空の開催キャッシュを取り消す
        have = {p.name[:10] for p in (root / "races").glob("*/*.jsonl.gz")}
        lost = {d for d in self.done if d not in have}
        if lost:
            print(f"修復: データの無い完了日付 {len(lost)} 日を未取得に戻します")
            self.done -= lost
            self.done_path.write_text("\n".join(sorted(self.done)) + "\n")
        for p in (root / "state" / "meets").glob("*.json"):
            if p.read_text().strip() in ("{}", ""):
                p.unlink()
        # 修復(2026-11-16): 開催途中に記録した日程の抜けで取りこぼした可能性がある直近分を取り直す
        rp = root / "state" / "repair_meetdays.txt"
        if not rp.exists():
            recent = {d for d in self.done if d >= "2026-10-20"}
            self.done -= recent
            self.done_path.write_text("\n".join(sorted(self.done)) + "\n")
            for p in (root / "state" / "meets").glob("2026*.json"):
                if p.name >= "202610.json":
                    p.unlink()
            rp.write_text(f"{len(recent)}\n")
            print(f"修復: 直近 {len(recent)} 日分を取り直します")

    def mark_done(self, d: date):
        self.done.add(d.isoformat())
        self.done_path.write_text("\n".join(sorted(self.done)) + "\n")

    def race_file(self, d: date) -> Path:
        p = self.root / "races" / f"{d.year}" / f"{d.isoformat()}.jsonl.gz"
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def write_day(self, d: date, races: list[dict]):
        with gzip.open(self.race_file(d), "wt", encoding="utf-8") as f:
            for r in races:
                f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")

    def meets_cache(self, y: int, m: int) -> dict:
        p = self.root / "state" / "meets" / f"{y}{m:02d}.json"
        return json.loads(p.read_text()) if p.exists() else {}

    def save_meets(self, y: int, m: int, data: dict):
        p = self.root / "state" / "meets" / f"{y}{m:02d}.json"
        p.write_text(json.dumps(data, ensure_ascii=False, indent=0))


def slug_of_code(st: "Store", code: str):
    """場コード -> URL名（他の開催の記録から引く）"""
    for p in (st.root / "state" / "meets").glob("*.json"):
        for mid, v in json.loads(p.read_text()).items():
            if mid[:2] == code and v.get("slug"):
                return v["slug"]
    return None


def meets_for_month(cli: Client, st: Store, y: int, m: int, refresh: bool) -> dict:
    cache = st.meets_cache(y, m)
    if cache and not refresh:
        return cache
    html = cli.get(f"{BASE}/schedule/search/{y}/{m:02d}/") or ""
    ids = meets_in_month(html)
    if not ids:
        raise SiteDown(f"{y}/{m:02d} のスケジュールが取得できない")
    for mid in ids:
        start = datetime.strptime(mid[2:], "%Y%m%d").date()
        ongoing = (today_jst() - start).days <= 7  # 開催中・直近の開催は日程が増えるので毎回取り直す
        if mid in cache and cache[mid].get("slug") and cache[mid].get("days") and not ongoing:
            continue
        news = cli.get(f"{BASE}/kaisai/race-news/{mid}/{mid}0100/") or ""
        info = meet_info(news, mid)
        if not info.get("slug") or not info.get("days"):
            # GI・GII は開催ニュースの代わりに番組ページ（race-program）
            prog = cli.get(f"{BASE}/kaisai/race-program/{mid}/{mid}0100/") or ""
            info3 = meet_info(prog, mid)
            if info3.get("slug") and info3.get("days"):
                info = info3
        if not info.get("slug") or not info.get("days"):
            # それでも無ければ出走表のページから場名と日程を取る
            slug = info.get("slug") or slug_in_schedule(html, mid) or slug_of_code(st, mid[:2])
            if slug:
                card = cli.get(f"{BASE}/{slug}/racecard/{mid}0100/") or ""
                info2 = meet_info(card, mid)
                info = {"meet_id": mid, "slug": slug, "days": info2.get("days") or info.get("days") or []}
        cache[mid] = info
    st.save_meets(y, m, cache)
    return cache


def find_shifted(cli: Client, slug: str, mid: str, k: int, d: date):
    """中止・順延した開催で、日付 d のレースのアドレス（何日目, 番号）を探す。1Rのページの日付が d と合うものを返す。無ければ None"""
    for kk, seq in [(k, 1), (k - 1, 1), (k - 2, 1), (k, 2), (k - 1, 2), (k - 2, 2), (k - 3, 2), (k - 1, 3), (k - 2, 3), (k - 3, 3)]:
        if kk < 1:
            continue
        url = race_url(slug, mid, kk, 1, seq)
        html = cli.get(url)
        r = parse_race(html, url) if html else None
        if r and r.get("date") == d.isoformat():
            return kk, seq
    return None


def races_on(cli: Client, st: Store, d: date) -> tuple[list[dict], bool]:
    """日付dの全レースを取得。戻り値: (レース一覧, 全レースに結果があるか)"""
    recent = (today_jst() - d).days <= 10
    meets = {}
    for back in (0, 8):
        x = d - timedelta(days=back)
        meets.update(meets_for_month(cli, st, x.year, x.month, refresh=recent))
    targets = []
    for mid, info in meets.items():
        start = datetime.strptime(mid[2:], "%Y%m%d").date()
        k = (d - start).days + 1
        if not info.get("slug"):
            continue
        if k in (info.get("days") or []):
            targets.append((mid, info["slug"], k, 0))
        elif recent and 1 <= k <= 8:
            # 中止・順延した開催は、日程の一覧に今日が無く、レースのアドレスも変わる。1Rの日付が合う組み合わせを探す
            f = find_shifted(cli, info["slug"], mid, k, d)
            if f:
                print(f"  {d} {info['slug']} 順延した開催を見つけた（{f[0]}日目・アドレスの番号{f[1]:02d}）", flush=True)
                targets.append((mid, info["slug"], f[0], f[1]))
    races, complete = [], True
    for mid, slug, k, seq in sorted(targets):
        for rn in range(1, 13):
            url = race_url(slug, mid, k, rn, seq)
            html = cli.get(url)
            r = parse_race(html, url) if html else None
            if rn == 1 and r and r.get("date") and r["date"] != d.isoformat() and recent:
                # 日程の一覧では今日でも、順延でずれていることがある
                f = find_shifted(cli, slug, mid, k, d)
                if f and (f[0], f[1]) != (k, seq):
                    print(f"  {d} {slug} 順延でずれていたので {f[0]}日目・番号{f[1]:02d} に切り替え", flush=True)
                    k, seq = f[0], f[1]
                    url = race_url(slug, mid, k, rn, seq)
                    html = cli.get(url)
                    r = parse_race(html, url) if html else None
            if not r:
                break
            if r.get("date") and r["date"] != d.isoformat():
                print(f"  ! 日付不一致 {url} -> {r['date']}（順延の可能性）", file=sys.stderr)
            if not r["result"]:
                complete = False
            races.append(r)
        mine = [r for r in races if r["race_id"].startswith(mid)]
        bad = [r["race_no"] for r in mine if r.get("odds_check") is False]
        print(f"  {d} {slug} {k}日目: {len(mine)}R" + (f"  ! オッズと払戻の不一致: {bad}R" if bad else ""))
    return races, complete and bool(targets)


def repair_missing_meets(cli: Client, st: Store, start: date, end: date):
    """修復(2026-11-17): 開催ニュースの無い開催がスケジュールから漏れていた。
    月ごとにスケジュールを読み直し、抜けていた開催の日付を未取得に戻す（1か月1回だけ）。"""
    from .kdreams import month_range
    rp = st.root / "state" / "repair_schedule_v3.txt"
    done_months = set(rp.read_text().split()) if rp.exists() else set()
    for y, m in month_range(start, end):
        key = f"{y}{m:02d}"
        if key in done_months:
            continue
        before = set(st.meets_cache(y, m))
        try:
            after = meets_for_month(cli, st, y, m, refresh=True)
        except SiteDown as e:
            print("修復を中断:", e)
            return
        new = set(after) - before
        lost = 0
        for mid in new:
            for dd in (after[mid].get("days") or []):
                d = datetime.strptime(mid[2:], "%Y%m%d").date() + timedelta(days=dd - 1)
                if d.isoformat() in st.done:
                    st.done.discard(d.isoformat())
                    lost += 1
        if lost:
            st.done_path.write_text("\n".join(sorted(st.done)) + "\n")
        print(f"修復 {key}: 抜けていた開催 {len(new)} / 取り直す日付 {lost}", flush=True)
        done_months.add(key)
        rp.write_text("\n".join(sorted(done_months)) + "\n")


def do_date(cli: Client, st: Store, d: date) -> int:
    races, complete = races_on(cli, st, d)
    if races:
        st.write_day(d, races)
    # レースが1つも取れない日は完了にしない（全国でレースが無い日はほぼ無い）
    if complete:
        st.mark_done(d)
    return len(races)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect", "backfill", "remaining"])
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--date")
    ap.add_argument("--start", default="2024-01-01")
    ap.add_argument("--end")
    ap.add_argument("--max-minutes", type=float, default=30)
    ap.add_argument("--sleep", type=float, default=2.0)
    a = ap.parse_args(argv)
    st, cli = Store(a.data), Client(sleep=a.sleep)

    if a.cmd == "collect":
        days = [date.fromisoformat(a.date)] if a.date else [today_jst() - timedelta(days=2), today_jst() - timedelta(days=1)]
        for d in days:
            if a.date or d.isoformat() not in st.done:
                try:
                    print(d, "races:", do_date(cli, st, d))
                except SiteDown as e:
                    print("サイト応答なし:", e)
        return

    if a.cmd == "remaining":
        end = date.fromisoformat(a.end) if a.end else today_jst() - timedelta(days=1)
        d, n = date.fromisoformat(a.start), 0
        while d <= end:
            n += d.isoformat() not in st.done
            d += timedelta(days=1)
        print(n)
        return

    t0 = time.time()
    end = date.fromisoformat(a.end) if a.end else today_jst() - timedelta(days=1)
    start = date.fromisoformat(a.start)
    repair_missing_meets(cli, st, start, end)
    d = end
    while d >= start:  # 新しい日付から順に遡る
        if d.isoformat() not in st.done:
            try:
                n = do_date(cli, st, d)
            except SiteDown as e:
                print("サイト応答なし。今回は中断して次回再開:", e, flush=True)
                break
            print(d, "races:", n, f"requests={cli.n}", f"elapsed={(time.time()-t0)/60:.1f}m", flush=True)
            if (time.time() - t0) / 60 > a.max_minutes:
                break
        d -= timedelta(days=1)


if __name__ == "__main__":
    main()
