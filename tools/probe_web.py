"""
前検コメントが取れるかの調査（netkeiba・チャリロト・Kドリームスのニュース）。Winticket は GitHub のサーバーからはアクセス制限なので対象外。GitHub Actions 上で動かす（手動の probe ワークフロー）。

使い方: python tools/probe_web.py <保存先フォルダ> [URL ...]（URL を渡したときは、そのページだけ取る）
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
WORDS = ["前検日", "インタビュー", "並び予想", "並び", "前検", "コメント", "談話", "ライン", "__NEXT_DATA__", "lineup", "comment", "prediction"]


def get(url, tag):
    try:
        r = s.get(url, timeout=25, stream=True)
        ct = r.headers.get("Content-Type", "")
        if ct.startswith(("video/", "audio/", "image/")) or "octet-stream" in ct:   # 映像などは中身を取らず、あるかどうかだけ見る
            index.append({"tag": tag, "url": url, "status": r.status_code, "type": ct, "length": r.headers.get("Content-Length"),
                          "modified": r.headers.get("Last-Modified")})
            r.close()
            print(f"{r.status_code} {ct} {r.headers.get('Content-Length')} {tag} {url}", flush=True)
            time.sleep(1.5)
            return ""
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


if len(sys.argv) > 2:
    for k, u in enumerate(sys.argv[2:]):
        get(u, f"url{k}")
    (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.exit(0)

# Winticket は GitHub のサーバーからは「アクセス制限」のページになる（2026-12-24 確認）。相手が制限しているので取りに行かない。

# netkeiba の競輪：トップ → レースの出走表・コメント
N = "https://keirin.netkeiba.com"
top = get(N + "/", "nk_top")
for u in links(top, N, r"race_id=\d+|/race/", 5):
    h = get(u, "nk_race")
    for u2 in links(h, N, r"comment|danwa|interview|zenken", 2):
        get(u2, "nk_sub")

# チャリロト：前検コメントの記事があるか
C = "https://www.chariloto.com"
top = get(C + "/", "cl_top")
for u in links(top, C, r"comment|zenken|news|keirin/", 4):
    get(u, "cl_sub")

# Kドリームス：ニュース（前検日の記事・インタビュー）
K = "https://keirin.kdreams.jp"
top = get(K + "/news/", "kd_news")
for u in links(top, K, r"/news/\d|interview|zenken", 4):
    get(u, "kd_sub")

(OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
print("保存", OUT, len(index), "件", flush=True)
