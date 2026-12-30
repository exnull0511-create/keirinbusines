#!/usr/bin/env bash
# data ブランチを ./data に用意する（無ければ作る）／変更を push する
set -euo pipefail
cmd=${1:-checkout}
REMOTE="https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"

# 予想アシスト用データ（assist/日付.json）だけがぶつかったときに、前日の結果まで入っている方（races_upto が新しい方。
# 同じなら自分の方）を選んで積み直しを続ける。朝は collect-daily とオッズ監視の両方がこのファイルを作るため、
# 同じ時間帯に保存すると全体の保存が止まっていた（12/31 朝、12/30 の全レースの保存に失敗した）。
# ほかのファイルがぶつかったときは何も選ばずに失敗を返す（どちらかのデータを黙って捨てないため）。
resolve_assist() {
  local files f
  files=$(git diff --name-only --diff-filter=U)
  [ -n "$files" ] || return 1
  if grep -qvE '^assist/[0-9]{4}-[0-9]{2}-[0-9]{2}\.json$' <<< "$files"; then return 1; fi
  for f in $files; do
    # 積み直しの途中では :2 が保存済みの方、:3 が自分の方
    if python3 - "$f" <<'PY'
import json, subprocess, sys
def upto(stage):
    try:
        return json.loads(subprocess.check_output(["git", "show", f":{stage}:{sys.argv[1]}"])).get("races_upto") or ""
    except Exception:
        return ""
sys.exit(0 if upto(3) >= upto(2) else 1)
PY
    then git checkout -q --theirs -- "$f"; echo "保存がぶつかったので自分の方を残す: $f"
    else git checkout -q --ours -- "$f"; echo "保存がぶつかったので保存済みの方を残す: $f"
    fi
    git add -- "$f"
  done
  GIT_EDITOR=true git rebase --continue >/dev/null
}

if [ "$cmd" = checkout ]; then
  if git ls-remote --exit-code "$REMOTE" data >/dev/null 2>&1; then
    git clone -q --depth 1 -b data "$REMOTE" data
  else
    mkdir -p data && cd data && git init -q -b data && git remote add origin "$REMOTE"
    echo "# 競輪データ（自動収集）" > README.md && git add README.md
    git -c user.name=github-actions -c user.email=actions@github.com commit -qm "init data branch"
    git push -q origin data
  fi
elif [ "$cmd" = push ]; then
  cd data
  # rebase でコミットを積み直すため、作業者情報を設定（未設定だと他ジョブと同時に動いたときに push できない）
  git config user.name github-actions
  git config user.email actions@github.com
  git add -A
  if ! git diff --cached --quiet; then
    git -c user.name=github-actions -c user.email=actions@github.com commit -qm "${2:-update} $(date -u +%FT%TZ)"
    ok=0
    for i in 1 2 3 4 5; do
      if { git pull -q --rebase origin data || resolve_assist; } && git push -q origin data; then ok=1; break; fi
      git rebase --abort 2>/dev/null || true
      sleep $((i * 5))
    done
    [ "$ok" = 1 ] || { echo "data ブランチへの push に失敗"; exit 1; }
  fi
fi
