"""
並び予想（Winticket）と前検コメント（Winticket・netkeirin・keirin.jp）が取れるかの調査。GitHub Actions 上で動かす（手動の probe ワークフロー）。

使い方: python tools/probe_web.py <保存先フォルダ>
保存先: <保存先>/index.json（取得したURL・状態・大きさ・見つかった言葉）と、取得したページそのもの（NNN_<名前>.html）
各サイト 1.5秒おきに、トップ → 開催・レースのページの順にたどる。1サイト最大12ページ。
"""
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

import requests

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "probe_out")
OUT.mkdir(parents=True, exist_ok=True)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
s = requests.Session()
s.headers.update({"User-Agent": UA, "Accept-Language": "ja,en;q=0.8"})
index = []
WORDS = ["並び予想", "並び", "前検", "コメント", "談話", "ライン", "__NEXT_DATA__", "lineup", "comment", "prediction"]


def get(url, tag):
    try:
        r = s.get(url, timeout=25)
        r.encoding = r.apparent_encoding if r.encoding in (None, "ISO-8859-1") else r.encoding
        fn = f"{len(index):03d}_{tag}.html"
        (OUT / fn).write_text(r.text, encoding="utf-8")
        hit = {w: r.text.count(w) for w in WORDS if w in r.text}
        index.append({"tag": tag, "url": url, "status": r.status_code, "file": fn, "bytes": len(r.text), "words": hit})
        print(f"{r.status_code} {len(r.text):>8} {tag} {url} {hit}", flush=True)
        time.sleep(1.5)
        return r.text if r.status_code == 200 else ""
    except Exception as e:  # noqa: BLE001
        index.append({"tag": tag, "url": url, "error": str(e)})
        print(f"! 取得失敗 {tag} {url} {e}", flush=True)
        return ""


def links(html, base, pat, k):
    out = []
    for h in re.findall(r'href="([^"]+)"', html):
        u = urljoin(base, h)
        if re.search(pat, u) and u not in out:
            out.append(u)
    return out[:k]


# Winticket：トップ → 開催（racecard）→ レース
W = "https://www.winticket.jp"
top = get(W + "/keirin/", "wt_top")
for u in links(top, W, r"/keirin/[a-z]+/racecard/\d+", 4):
    h = get(u, "wt_card")
    for u2 in links(h, W, r"/keirin/[a-z]+/racecard/\d+/\d+/\d+", 3):
        h2 = get(u2, "wt_race")
        for u3 in links(h2, W, r"comment|interview|lineup|prediction", 2):
            get(u3, "wt_sub")
    if len(index) > 12:
        break

# netkeirin：トップ → レース
N = "https://keirin.netkeirin.jp"
top = get(N + "/", "nk_top")
for u in links(top, N, r"race_id=\d+|/race/", 6):
    get(u, "nk_race")
get(N + "/news/", "nk_news")

# keirin.jp（公式）：トップ
get("https://keirin.jp/pc/top", "kj_top")

(OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
print("保存", OUT, len(index), "件", flush=True)
