"""WINTICKET から選手コメント（前検・レース後）が取れるかを調べる（1回きりの調査用）。
  python -m tools.probe_winticket
ページの構造・リンクの形・コメントらしい文字があるかをログに出すだけ。保存はしない。"""
import json
import re

import requests

UA = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
      "Accept-Language": "ja"}
s = requests.Session()
s.headers.update(UA)


def get(u):
    try:
        r = s.get(u, timeout=20)
        print("GET", u, r.status_code, len(r.text), flush=True)
        return r.text if r.ok else ""
    except Exception as e:
        print("GET", u, "失敗", e, flush=True)
        return ""


top = get("https://www.winticket.jp/keirin/")
links = sorted(set(re.findall(r'/keirin/[a-z0-9_-]+/(?:racecard|raceresult|race)/[0-9]+/[0-9]+/[0-9]+', top)))
print("リンクの例", links[:10], flush=True)
print("トップの __NEXT_DATA__", "__NEXT_DATA__" in top, "window.__", re.findall(r"window\.__[A-Z_]+", top)[:5], flush=True)
cand = [l for l in links if "racecard" in l][:2] + [l for l in links if "result" in l][:1]
for l in cand:
    h = get("https://www.winticket.jp" + l)
    for kw in ("コメント", "comment", "前検", "インタビュー", "談話", "interview"):
        print("  含む", kw, h.count(kw), flush=True)
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    if m:
        d = json.loads(m.group(1))
        txt = json.dumps(d, ensure_ascii=False)
        print("  NEXT_DATA 長さ", len(txt), flush=True)
        for kw in ("comment", "Comment", "interview"):
            for mm in list(re.finditer(kw, txt))[:3]:
                print("   ", kw, "…", txt[max(0, mm.start() - 120): mm.start() + 200].replace("\n", " "), flush=True)
    else:
        for mm in list(re.finditer("コメント", h))[:3]:
            print("   本文…", re.sub(r"<[^>]+>", " ", h[mm.start() - 200: mm.start() + 400])[:300], flush=True)
    # 他の形のページ（ギア・コメント、結果・インタビュー）も試す
    for suf in ("/comment", "/gear", "/interview", "?tab=comment"):
        h2 = get("https://www.winticket.jp" + l + suf)
        if h2:
            print("   ", suf, "コメント", h2.count("コメント"), "interview", h2.count("interview"), flush=True)
# API の形を推測して試す
for u in re.findall(r'https://api\.winticket\.jp/[^"\' ]+', top)[:5]:
    print("API の例", u, flush=True)
