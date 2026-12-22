# CLAUDE.md — 競輪分析システム（keirinbusines）

このリポジトリで作業する Claude 向けの前提とルール。現在の進捗・課題・次のタスクは [docs/HANDOFF.md](docs/HANDOFF.md) を読むこと。

## 目的
- 競輪で勝ち続けること。主な狙いは 3連単の 10〜300倍（特に50倍以上）の目。
- 考え方：よく当たる目を探すのではなく、市場の確率より本当の確率が高い目を見分ける（期待値 = AIの確率 × オッズ > 1）。
- 使い方の方針：AIだけで買うより、Shotaさんが組んだ買い目をAIに採点させる（割安・割高の判定）。
- 公開情報（競走得点、S/B、ライン、コメント、短評、調子、ペアの相性）は、ほぼオッズに織り込まれていると検証済み。新しい材料（締切直前のオッズの動き、レース映像の数値化）で差を作る。
- 将来は予想販売（note・X）も考えている。自分のエッジと食い合うため、売るのは売上の大きいG戦に絞る。実績は締切前に自動で公開して、改ざんできない形にする予定。

## 利用者と報告のしかた
- 利用者は Shotaさん。**スマホから操作する**ので、GitHub上でのマージやレビューはできない。
- 返答と報告は日本語で、短く、結論を先に。専門用語・英語の略語は避け、平易に書く。
- 数字で答えるときは、点数が少ない・偶然の幅が大きいことを必ず添える。都合のよい結論に寄せない。
- 異常や確認結果は、何が・いつから・どこを見ればよいか（Actionsのワークフロー名、IssueのURL）まで書く。

## 運用ルール
- **変更は main へ直接コミットして push する**（Shotaさんがスマホでマージできないため）。PRは作らない。
- コミットメッセージは日本語で、何を・なぜ変えたかを1行目に書く（例「オッズ監視の引き継ぎで記録が途切れないようにする（11/20 福井5Rで記録が抜けた対策）」）。
- データは `data` ブランチに置く。main にデータを入れない。data ブランチへの保存は `tools/data_branch.sh push` を使う（rebaseして再試行する）。
- 秘密情報（`.env`、APIキー、サービスアカウントJSON）は絶対にコミットしない。Gemini のキーは GitHub Secrets の `GEMINI_API_KEY`。
- 推奨ルール（買い方H/Iの条件）の変更や、利用者への通知の追加・再開は、勝手にせず提案にとどめる。明らかなバグの修正はしてよい。
- 動いているオッズ監視（odds-watch）は止めなくてよい。コードを更新したら odds-watch を手動起動すれば、新しい回が準備を済ませてから自動で引き継ぐ（途切れは10秒程度）。
- 開催中（8:40〜23:30 JST）に監視へ影響する変更を出すときは、出したあと実際に記録が続いているかを `odds_ts/` で確かめる。
- 検証は「学習に使っていない期間」で行う（半年ごとに、それより前のデータだけで学習）。たくさんの条件から一番良いものを選んだ結果は、良く出すぎていると明記する。

## 技術構成
- 実行環境：GitHub Actions のみ（サーバーなし）。Python 3.11。
- 収集元：楽天Kドリームスのレース詳細ページ（1レース1アクセス、間隔を空ける）。天気は Open-Meteo。映像は keirin.jp 公式ダイジェストを Gemini に読ませる。
  - オッズパークは GitHub のサーバーを拒否するので使えない。Winticket・keirin.jp・netkeirin は接続できる。

### ディレクトリ
| 場所 | 中身 |
|---|---|
| `collector/kdreams.py` | Kドリームスの取得と解析（`Client`、`parse_race`、`SiteDown`） |
| `collector/run.py` | 日次収集・過去分の取得（`races_on`、`Store`） |
| `collector/watch.py` | 締切前のオッズ監視と直前の推奨判定。引き継ぎの仕組みもここ |
| `collector/weather.py` | 各場の1時間ごとの風・気温・降水量 |
| `collector/video.py` | レース映像を Gemini で数値化（盲検・確認問題つき） |
| `ai/train.py` | 確率AI（LightGBM）とライン補正の学習 → `models/latest.pkl` |
| `ai/line.py` | ライン補正と、混戦レースの買い方 `MIXED`（H/I。2026-12-21 から記録。旧推奨ルール A〜E・G は同日にやめた） |
| `ai/live.py`, `ai/score.py` | 当日分の採点、買い目の期待値の採点 |
| `ai/flow.py` | レースの流れ：映像分析の選手ごとの動き＋公式記録（S・B・着順・短評）を時点ごとの文章に → `flow/` |
| `ai/tenkai_stats.py` | 売れ方のパターン（独占・一強・二強・混戦 × 1番人気のオッズ）ごとの「市場が見ている展開」の実績 → `assist/tenkai_stats.json`（毎朝の収集のあと） |
| `ai/stack.py` | 重ねた条件のペーパートレード（記録だけ・推奨ではない）：市場の展開1位が「先頭押し切り・番手2着」×333バンク×映像の自力×締切前の動き → `paper_stack/`（毎朝の収集のあと。2026-12-22 から） |
| `ai/paper.py` | ペーパートレードの集計とオッズのずれ → `paper/summary.json` |
| `tools/health.py` | 見張り係。異常の Issue 化、監視の自動再起動、`health/dashboard.json` |
| `tools/data_branch.sh` | data ブランチの checkout / push |
| `supabase/functions/odds/index.ts` | 予想アシストの「最新オッズで取り直す」ボタン用の窓口（Supabase Edge Function。Kドリームスから今の3連単オッズを取る） |
| `docs/index.html` | ダッシュボード「競輪AIオフィス」（GitHub Pages） |
| `kdreams_app.py` ほか直下の旧ファイル | 旧システム（Streamlit、S級のみ）。今は使っていない |

### ワークフロー（`.github/workflows/`）
| 名前 | いつ | 役割 |
|---|---|---|
| collect-daily（collect.yml） | 毎朝7:10 JST | 前日の全レース（結果・確定オッズ・払戻）を保存し、ペーパートレードを集計 |
| odds-watch | 24時間（夜は翌朝7:50まで待機し自分で次を起動。予約は予備） | 締切12分前〜締切2分後の3連単オッズを記録し、締切3分前〜締切に混戦レースの買い方H/Iを判定 |
| health | 毎時13分・43分、開催中は監視からも30分ごと | 健康チェックと自動対応 |
| train-ai | 毎週月曜5:17 JST | AIとライン補正の学習 |
| weather | 3時間ごと | 天気 |
| video | 手動 | 映像分析（3系統で一気に。支払い設定後用） |
| video-slow | collect-daily の最後に起動（予備 10:23 JST） | 前日分の映像分析（カルテ用）→ 選手カルテの集計 → レースの流れ（`ai/flow.py`）の作り直し |
| live-score, backfill | 手動のみ（定期は停止） | 旧方式の採点、過去分の取得（2024-01以降は取得済み） |

### data ブランチ
| 場所 | 中身 |
|---|---|
| `races/YYYY/YYYY-MM-DD.jsonl.gz` | 1行1レース（出走表、ライン、コメント、結果、払戻、確定オッズ、票数など）。2024-01〜 |
| `odds_ts/YYYY-MM-DD/<race_id>.jsonl.gz` | 締切前オッズの時系列。1行1時点：`at`、`close`、`min_to_close`、`votes`、`n`、`v`（3連単、車番の順列順） |
| `paper_stack/YYYY-MM-DD.jsonl`, `paper_stack/summary.json` | 重ねた条件の記録（`ai/stack.py`）。`rules.<組み合わせ>.all / ana / dutch` が全目・穴目・均等払戻の回収 |
| `paper/YYYY-MM-DD.jsonl`, `paper/summary.json` | 推奨の判定記録（`src=watch` が監視の判定）と集計（`rules.<買い方>.total / months / drift / hits`） |
| `live/`, `models/latest.pkl` | 当日の採点、学習済みモデル |
| `health/` | `status.json`、`watch_status.json`、`dashboard.json`、`log.jsonl` |
| `flow/YYYY-MM-DD.json` | レースの流れ（映像分析したS級のレース。予想アシストの「レースの流れ」ボタンで読む） |
| `weather/`, `video/`, `state/` | 天気、映像分析の結果、収集の状態（キャッシュ） |

- race_id は「場コード2桁＋開催初日YYYYMMDD＋何日目2桁＋レース番号4桁」。例 `5120261119020005` = 福井、11/19初日の開催の2日目（11/20）の5R。場コードの例：24 宇都宮、26 西武園、38 静岡、44 大垣、51 福井、74 高知、75 松山、81 小倉。
- 3連単のオッズ配列は `itertools.permutations(range(1, n+1), 3)` の順。

## コーディング方針
- 各モジュールの先頭の docstring に、使い方（コマンド）、保存先、ファイル形式を日本語で書く。仕様を変えたら docstring も直す。
- コメントとログは日本語で、何をしているか・なぜかを平易に書く。ログは `print(..., flush=True)`。失敗は理由が分かるように出す（例「! 取得失敗 <race_id> あと2.3分 状態503」）。
- 長く動く処理は、1件の失敗で全体を止めない（例外を記録して続ける）。サイトが応答しないときは待って再開する。
- 途中で止まっても続きから再開できるようにする（済んだものは飛ばす）。
- データは gzip した JSON Lines で、1行1件の追記を基本にする。キーは短い英語、値は日本語でもよい。
- 外部サイトへのアクセスは間隔を空けて、負荷をかけない（`Client(sleep=...)`）。
- 依存は増やしすぎない（requests、beautifulsoup4、lxml、pandas、numpy、scikit-learn、lightgbm）。
- 試すときはローカルでモックや data ブランチの一部（`git clone --depth 1 --filter=blob:none --sparse -b data ...`）を使う。本番ワークフローを試しに動かすのは、開催中の監視に影響しないときだけ。
