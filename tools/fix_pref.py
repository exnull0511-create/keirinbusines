"""
保存済みの出走表で、府県に名前の一部が混ざった選手を直す（1回きりの修復用）。
  python -m tools.fix_pref --data DIR [--dry]
対象: DIR/races/YYYY/*.jsonl.gz の entries。2025-04-19〜2026-11-14 の分は古い解析で
「名前=伊藤、府県=のぞみ北海道」のように分かれていた（北海道・神奈川・和歌山・鹿児島の選手）。
これを「名前=伊藤 のぞみ、府県=北海道」に直す（今の解析と同じ形）。済んだファイルはそのまま。
"""
import argparse
import glob
import gzip
import json
from pathlib import Path

from collector.kdreams import PREFS


def fix_entry(e):
    p = e.get("pref")
    if not p or p in PREFS:
        return False
    for x in sorted(PREFS, key=len, reverse=True):
        if p.endswith(x):
            e["name"] = f"{e.get('name', '')} {p[: -len(x)]}".strip()
            e["pref"] = x
            return True
    return False


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)
    files = n = 0
    for f in sorted(glob.glob(str(a.data / "races" / "*" / "*.jsonl.gz"))):
        rows, changed = [], 0
        for line in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(line)
            changed += sum(fix_entry(e) for e in r.get("entries", []))
            rows.append(r)
        if changed:
            files += 1
            n += changed
            if not a.dry:
                with gzip.open(f, "wt", encoding="utf-8") as w:
                    for r in rows:
                        w.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("直したファイル", files, "直した選手の行", n, "（試し）" if a.dry else "", flush=True)


if __name__ == "__main__":
    main()
