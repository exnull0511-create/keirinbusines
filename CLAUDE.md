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
| `collector/notify_line.py` | LINE への通知（Messaging API。オートレースの auotrace と同じ仕組み）。送るのは急落×来やすい展開の目だけ（監視の `notify_kyu`）。LINE に送らない級の目も、判定してすぐ保存し、予想アシストの「レース」タブの上とレースの画面に出す。範囲は `odds-watch.yml` の `KYU_LINE`（S / all / off）。鍵は Secrets の `LINE_CHANNEL_ACCESS_TOKEN`・`LINE_USER_ID`。無料枠は月200通 |
| `collector/weather.py` | 各場の1時間ごとの風・気温・降水量 |
| `collector/video.py` | レース映像を Gemini で数値化（盲検・確認問題つき） |
| `ai/train.py` | 確率AI（LightGBM）とライン補正の学習 → `models/latest.pkl` |
| `ai/line.py` | ライン補正と、混戦レースの買い方 `MIXED`（H/I。2026-12-21 から記録。旧推奨ルール A〜E・G は同日にやめた） |
| `ai/live.py`, `ai/score.py` | 当日分の採点、買い目の期待値の採点 |
| `ai/flow.py` | レースの流れ：映像分析の選手ごとの動き＋公式記録（S・B・着順・短評）を時点ごとの文章に → `flow/` |
| `ai/power.py` | 今日の戦力（土台×調子）、展開別の成績、勝ち切り力（1着がオッズの見込みより多いか）と節目の印（落車明け・昇級初戦・久しぶり・降級初戦・地元初日）、ラインの先頭の「逃げたとき・逃げなかったとき」の3着内と直近5回の逃げの印（`nige`）、番手・3番手の上りの印（`agari`）、先頭の前受の突っ張り率（`mae`）、得点を自分で取ったか流れ込みかの印（`toku`）、当地の過去2年の成績（`tochi`）→ `assist/` の `power` |
| `ai/lead.py` | 主導権の見込み（条件込み。ラインの先頭ごとに最終バックを先頭で通過する見込み）の学習 → `models/lead.json`、当日の見込み → `assist/` の `power` の `lp`。画面は予想アシストの「市場の想定が崩れるか」と穴の形、「主導権の見込み」 |
| `ai/kuzure.py` | 逃げた線と、人気の買い目が来なくなる原因：その選手が先頭の線が同じ売れ方（前から・番手から）をした過去のレースを、逃げたか・10通りの原因で分けて数え、短評の理由と実例を付ける → `assist/` の `power` の `ks`。画面は予想アシストの「逃げる線と、人気が来なくなる原因」（推奨ではない） |
| `ai/tenkai_stats.py` | 売れ方のパターン（独占・一強・二強・混戦 × 1番人気のオッズ）ごとの「市場が見ている展開」の実績 → `assist/tenkai_stats.json`（毎朝の収集のあと） |
| `ai/stack.py` | 重ねた条件のペーパートレード（記録だけ・推奨ではない）：市場の展開1位が「先頭押し切り・番手2着」×333バンク×映像の自力×締切前の動き、と単騎×勝ち切り力の上位2割、叩く線の折り返し（`tataki`。2026-12-27 から）、崩れたときの穴の形（`ori`。2026-12-28 から） → `paper_stack/`（毎朝の収集のあと。2026-12-22 から） |
| `ai/kyu.py` | 急落×来やすい展開×人気の2人以外の記録（記録だけ・推奨ではない。条件は 2027-01-01 に固定、途中で変えない）。`ai/stack.py` から毎朝呼ばれる → `paper_stack/`（`kind: kyu`、`summary.json` の `kyu`）。画面は予想アシストの「自分の記録」タブ |
| `ai/sakusen.py` | 線ごとの作戦：勝ち上がり条件（`advance_rule`）から何着まで上がれるかを読み、線ごとに先頭の作戦・番手の立場と、その線が逃げたときの10〜300倍の目を3点出す（記録だけ・推奨ではない。選び方は 2027-01-01 に固定、途中で変えない）。表は data の `models/sakusen.json`。画面（`docs/assist.html` の `sakuHtml`）と同じ計算なので、変えるときは両方直す。記録は `ai/stack.py` から毎朝 → `paper_stack/`（`kind: saku`、`summary.json` の `saku`） |
| `ai/past.py` | 過去の日を予想アシストで見られるようにする：その日より前のデータだけで出走表・結果・予想アシスト用データを作る（オッズは締切2〜5分前の記録、無い日は確定オッズ）。画面は `assist.html?d=YYYY-MM-DD`、結果を隠して練習できる |
| `ai/neba.py` | インネバ（内で粘る）・飛びつきを短評から Gemini に読ませて、誰が・誰に・本当に起きたかを記録し、選手ごとに数える → `neba/`（手動の neba ワークフロー） |
| `ai/paper.py` | ペーパートレードの集計とオッズのずれ → `paper/summary.json` |
| `tools/health.py` | 見張り係。異常の Issue 化、監視の自動再起動、`health/dashboard.json` |
| `tools/data_branch.sh` | data ブランチの checkout / push |
| `supabase/functions/odds/index.ts` | 予想アシストの「最新オッズで取り直す」ボタン用の窓口（Supabase Edge Function。Kドリームスから今の3連単オッズを取る） |
| `docs/note.html` | noteの公開成績（買い手が見るページ。GitHubの名前やAIの数字は載せない）。予想アシストの「noteで売る」で登録した買い目を載せ、締切前に登録した分だけを成績に数える。買い目は締切後に公開 |
| `supabase/functions/note-results/index.ts` | 公開成績の窓口（結果待ちに当たり外れを付けてから、公開してよい分だけ返す）。記録は Supabase の `keirin.bets`（`note_at`・`note_url`） |
| `docs/assist.html` | 予想アシスト。レース画面で開いたまま出すのは「まとめ」（`matomeHtml`）と「並び」だけ。ほかは題名だけの欄にたたむ（`foldsHtml`）。**新しい分析は、上に欄を足さずに、たたんだ欄の中に入れる**。「自分の読みを記録」で選んだ逃げる線と決まり方は Supabase の `keirin.yomi` に残し、「自分の記録」タブの「読みの成績」で画面の一番手と比べる（本番＝締切前、練習＝過去の日で結果を見る前） |
| `docs/index.html` | ダッシュボード「競輪AIオフィス」（GitHub Pages） |
| `docs/tenkai_method.md` | 展開予想のやり方（S級）：初手→主導権の本命→位置→分かれ道→市場からずらしてよい量（2年分で確かめた数字だけ） |
| `kdreams_app.py` ほか直下の旧ファイル | 旧システム（Streamlit、S級のみ）。今は使っていない |

### ワークフロー（`.github/workflows/`）
| 名前 | いつ | 役割 |
|---|---|---|
| collect-daily（collect.yml） | 毎朝7:10 JST | 前日の全レース（結果・確定オッズ・払戻）を保存し、ペーパートレードを集計 |
| odds-watch | 24時間（夜は翌朝7:50まで待機し自分で次を起動。予約は予備） | 締切12分前〜締切2分後の3連単オッズを記録し、締切3分前〜締切に混戦レースの買い方H/Iを判定 |
| health | 毎時13分・43分、開催中は監視からも30分ごと | 健康チェックと自動対応 |
| train-ai | 毎週月曜5:17 JST | AIとライン補正、主導権の見込み（`ai/lead.py`）の学習 |
| weather | 3時間ごと | 天気 |
| video | 手動 | 映像分析（3系統で一気に。支払い設定後用） |
| video-slow | collect-daily の最後に起動（予備 10:23 JST） | 前日分の映像分析（カルテ用）→ 選手カルテの集計 → レースの流れ（`ai/flow.py`）の作り直し |
| past | 手動 | 過去の日の予想アシストを作る（`ai/past.py`。4つに分けて同時に） |
| neba | 手動 | インネバ・飛びつきの記録（`ai/neba.py`） |
| probe | 手動 | サイト調査（`tools/probe_web.py`）。Winticket は GitHub から「アクセス制限」なので対象外 |
| line-test | 手動 | LINE のテスト送信と、今月の残りの通数の確認 |
| live-score, backfill | 手動のみ（定期は停止） | 旧方式の採点、過去分の取得（2024-01以降は取得済み） |

### data ブランチ
| 場所 | 中身 |
|---|---|
| `races/YYYY/YYYY-MM-DD.jsonl.gz` | 1行1レース（出走表、ライン、コメント、結果、払戻、確定オッズ、票数など）。2024-01〜 |
| `odds_ts/YYYY-MM-DD/<race_id>.jsonl.gz` | 締切前オッズの時系列。1行1時点：`at`、`close`、`min_to_close`、`votes`、`n`、`v`（3連単、車番の順列順） |
| `paper_stack/YYYY-MM-DD.jsonl`, `paper_stack/summary.json` | 重ねた条件の記録（`ai/stack.py`）。`rules.<組み合わせ>.all / ana / dutch` が全目・穴目・均等払戻の回収。`kyu` は急落の記録（`ai/kyu.py`）、`kyu_types.json` はその固定した展開の一覧（消さない・変えない）、`line/YYYY-MM-DD.jsonl` は締切前に判定した全部の級の目（予想アシストに出る。`sent` が LINE に送れたか） |
| `paper/YYYY-MM-DD.jsonl`, `paper/summary.json` | 推奨の判定記録（`src=watch` が監視の判定）と集計（`rules.<買い方>.total / months / drift / hits`） |
| `live/`, `models/latest.pkl`, `models/lead.json` | 当日の採点、学習済みモデル |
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
