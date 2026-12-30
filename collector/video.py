"""
レース映像（keirin.jp 公式ダイジェスト）を Gemini に読ませ、展開・駆け引き・選手ごとの内容評価を保存する。

  python -m collector.video run --data DIR [--days 30] [--limit 1000] [--workers 8] [--minutes 330]

  比較用の分析し直し: --mode karte --compare 40（横の動きがあった分析済みレースを、今のやり方で video_karte_compare/ へ）
  毎日の追加分（video-slow）: --mode karte --workers 2 --interval 5（無料枠のキーで回すなら --workers 1 --interval 90。1日の上限に達したら翌日に続きから）
  ワークフロー video-slow が collect-daily の後にこの形で回す。カルテ用は実況の音声も送る（KARTE_VERSION 2 から）。

  選手カルテ用（S級、直近3節）: python -m collector.video run --data DIR --mode karte [--since 2026-10-01]
    保存先は DIR/video_karte/。選手ごとに 戦法・仕掛けた位置・番手の仕事（追走・ブロック・番手捲り）・
    ブロックされた時の耐久・直線の中割り を答えさせる（ai/karte.py が選手ごとに集計する）。
    過去分をまとめて足す: --mode karte --since 2026-09-01 --until 2026-09-30 --max-yen 4000
      --until を付けると「直近3節」に絞らず、その期間のS級のレースを新しい日付から全部分析する。
      --max-yen は費用の上限（円の目安）。使ったトークンから計算し、達したら新しいレースを始めずに終わる。
      過去分で映像が見つからないレースは「映像なし」と記録しない（公式サイトが止まっているだけのことがあるため）。
      始めから続けて映像が無いときは、サイト側の問題とみて打ち切る。
    KARTE_VERSION 6 から、周回中・赤板・打鐘・最終ホーム・最終バックの隊列（tairetsu：前から順の組、併走は同じ組。
    映っていない時点は空）も記録する（ai/flow.py のレースの流れに使う）。

保存先: DIR/video/YYYY-MM-DD.jsonl.gz（1行=1レース）。済んだレースは飛ばすので、何度でも続きから回せる。
        映像がまだ公開されていないレースは記録せず、開催日から14日たつまで毎回取り直す（それでも無ければ skip="no_video" と記録）。
着順・S/B・決まり手は渡さない（盲検）。最終バック先頭・上位3着・S/B を確認問題として答えさせ、
実際の結果と照合して読み取りの信頼度に使う。
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures as cf
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
GEMINI = "https://generativelanguage.googleapis.com/v1beta"
COLORS = "1白 2黒 3赤 4青 5黄 6緑 7橙 8桃 9紫"
PROMPT_VERSION = 3

TROUBLE = ["なし", "詰まり", "接触", "外に振られた", "前が離れた", "落車回避", "牽制で止まった"]
MOVE = ["早い", "適切", "遅い", "仕掛けず"]
ITYPE = ["切り替え", "捌き", "競り", "中割り", "内すくい", "外へ持ち出し", "ブロック", "追い上げ", "離れ", "カマシ", "捲り", "突っ張り", "その他"]


def nullable(t, enum=None):
    d = {"type": [t, "null"]}
    if enum:
        d["enum"] = enum + [None]
    return d


SCHEMA = {
    "type": "object",
    "properties": {
        "last_back_leader": nullable("integer"),
        "top3": {"type": "array", "items": {"type": "integer"}},
        "S": nullable("integer"),
        "B": nullable("integer"),
        "interactions": {"type": "array", "items": {"type": "object", "properties": {
            "time": {"type": "string"}, "type": {"type": "string", "enum": ITYPE},
            "actor": {"type": "integer"}, "target": nullable("integer"),
            "result": {"type": "string", "enum": ["成功", "失敗"]}, "detail": {"type": "string"}},
            "required": ["time", "type", "actor", "target", "result", "detail"]}},
        "riders": {"type": "array", "items": {"type": "object", "properties": {
            "car": {"type": "integer"},
            "waste": {"type": "integer", "minimum": 0, "maximum": 3},
            "trouble": {"type": "string", "enum": TROUBLE},
            "trouble_cost": {"type": "integer", "minimum": 0, "maximum": 3},
            "reserve": {"type": "integer", "minimum": 0, "maximum": 3},
            "move": {"type": "string", "enum": MOVE},
            "true_strength": {"type": "integer", "minimum": 1, "maximum": 5},
            "intent": nullable("string", ["先行", "カマシ", "捲り", "位置取り", "様子見"]),
            "executed": nullable("string", ["できた", "途中で崩れた", "できなかった"]),
            "reason": nullable("string", ["他ラインに先に動かれた", "突っ張られた", "脚不足", "位置が悪い", "その他"]),
            "job": nullable("string", ["しっかり援護", "最低限", "離れた", "自分から外した"]),
            "evidence": {"type": "string"}},
            "required": ["car", "waste", "trouble", "trouble_cost", "reserve", "move", "true_strength",
                         "intent", "executed", "reason", "job", "evidence"]}},
        "pace": {"type": "string", "enum": ["速い", "普通", "遅い"]},
        "confidence": {"type": "number"},
        "better_than_result": {"type": "array", "items": {"type": "integer"}},
        "worse_than_result": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["last_back_leader", "top3", "S", "B", "interactions", "riders", "pace", "confidence",
                 "better_than_result", "worse_than_result"],
}


def build_prompt(r: dict) -> str:
    E = sorted(r["entries"], key=lambda e: e["car"])
    ent = " / ".join(f"{e['car']}{e['name']}({e.get('style') or '-'})" for e in E)
    lines = r["line"]["lines"]
    heads = [l[0] for l in lines if len(l) >= 2]
    secs = [l[1] for l in lines if len(l) >= 2]
    return f"""あなたは競輪のレース映像を分析する専門家です。添付はダイジェスト映像（終盤約1周半〜ゴール）です。
ユニフォームの色：{COLORS}

【事前情報】
{r['venue']}{r['race_no']}R {r.get('race_type', '')}
出走：{ent}
並び（予想）：{'  '.join('-'.join(map(str, l)) for l in lines)}

【確認問題】映像で見えたままを答える
- last_back_leader：最終バックで先頭の車番
- top3：ゴール順の上位3車の車番
- S：正面スタンドで先頭を取った車番（映像に映らなければnull）／B：最終バックで先頭の車番

【駆け引き（最重要・見落とさないこと）】選手同士の攻防を、時系列ですべて interactions に列挙する
- 例：「7番が4番の後ろを捨てて1番ラインの番手へ切り替えを狙い、5番に捌かれて失敗」「5番が4番と6番の間を割って伸びた」
- 番手選手が位置を守った（捌いた・ブロックした）場合は、守った技術として true_strength に反映する
- 「展開の恩恵」と判断する前に、その選手が自分で位置を取った・守った・コースを割った動きがないか確認する

【各選手の評価】全車について riders に。evidence には映像の何秒あたりのどんな場面かを必ず書く
- waste：無駄に脚を使った量 0〜3（外を回された・踏み直し・競りなど）
- trouble：不利の種類 ／ trouble_cost：不利がなければ着順がいくつ上がったか 0〜3
- reserve：ゴール時の余力 0（出し切った）〜3（まだ伸びていた）
- move：仕掛けのタイミング
- true_strength：今日の脚力 1〜5（ゴール順ではなく、道中の脚の使い方・不利・駆け引きの技術を加味）
- 先頭選手（{','.join(map(str, heads)) or 'なし'}番）だけ intent / executed / reason を答え、それ以外は null
- 番手選手（{','.join(map(str, secs)) or 'なし'}番）だけ job を答え、それ以外は null

【レース全体】pace、confidence（読み取りの自信 0〜1）
最後に、次走で「着順以上に評価すべき選手」を better_than_result、「着順ほど評価できない選手」を worse_than_result に車番で。"""


KARTE_VERSION = 6   # 6: 各時点の隊列（周回中・赤板・打鐘・最終ホーム・最終バック）を追加（ai/flow.py のレースの流れに使う）／ 5: 先行の末脚・仕掛けの加速・届き方・展開の恵まれ・着順と内容（Shotaさんが映像で見ている所）／ 4: 4: 飛びつき（tobi）と飛びつかれた番手（tobi_def）を追加／ 2: 音声（実況）も送り、牽制・ブロックの判断の参考にする／3: 最後の伸び（nobi）とゴール時の余力（reserve）を追加
TACTIC = ["先行", "カマシ", "捲り", "巻き返し", "番手捲り", "追込", "マーク", "切り替え", "仕掛けず"]
WHERE = ["打鐘前", "打鐘", "最終ホーム", "最終1〜2角", "最終バック", "最終3〜4角", "直線", "仕掛けず"]
# 隊列を記録する時点（キー, 表示名）。値は前から順の組の並び（横に並んだ車は同じ組に内側から）。映っていなければ空の配列
FORMATION = [("shuukai", "周回中"), ("akaban", "赤板"), ("dasho", "打鐘"), ("home", "最終ホーム"), ("back", "最終バック")]
_ROWS = {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}}
KARTE_SCHEMA = {
    "type": "object",
    "properties": {
        "last_back_leader": nullable("integer"),
        "top3": {"type": "array", "items": {"type": "integer"}},
        "B": nullable("integer"),
        "riders": {"type": "array", "items": {"type": "object", "properties": {
            "car": {"type": "integer"},
            "role": {"type": "string", "enum": ["先頭", "番手", "3番手以降", "単騎"]},
            "tactic": {"type": "string", "enum": TACTIC},
            "start_where": {"type": "string", "enum": WHERE},
            "start_pos": nullable("integer"),
            "follow": nullable("string", ["しっかり付いた", "少し離れた", "千切れた"]),
            "block": nullable("string", ["した・止めた", "した・止められず", "しなかった"]),
            "bante_makuri": nullable("string", ["した", "しなかった"]),
            "blocked": {"type": "string", "enum": ["されなかった", "乗り越えた", "耐えた", "位置を下げた", "飛ばされた"]},
            "nakawari": {"type": "string", "enum": ["しなかった", "割って伸びた", "割ろうとして詰まった"]},
            "saved_legs": {"type": "boolean"},
            "nobi": {"type": "string", "enum": ["鋭く伸びた", "伸びた", "横ばい", "失速した"]},
            "tobi": {"type": "string", "enum": ["しなかった", "飛びついて番手を奪った", "飛びついたが奪えず"]},
            "tobi_def": {"type": "string", "enum": ["されなかった", "飛びつかれたが守った", "飛びつかれて奪われた"]},
            "reserve": {"type": "string", "enum": ["余裕あり", "普通", "一杯"]},
            "sue": {"type": "string", "enum": ["該当なし", "最後まで踏み切った", "ゴール前でタレた", "早めに失速した"]},
            "kasoku": {"type": "string", "enum": ["該当なし", "一気に加速した", "じわじわ", "加速しなかった"]},
            "todoki": {"type": "string", "enum": ["該当なし", "先頭まで届いた", "届きかけた", "届かなかった"]},
            "luck": {"type": "string", "enum": ["恵まれた", "普通", "不利だった"]},
            "naiyou": {"type": "string", "enum": ["着順以上の内容", "着順どおり", "着順ほどの内容ではない"]},
            "evidence": {"type": "string"}},
            "required": ["car", "role", "tactic", "start_where", "start_pos", "follow", "block", "bante_makuri",
                         "blocked", "nakawari", "saved_legs", "nobi", "reserve", "tobi", "tobi_def",
                         "sue", "kasoku", "todoki", "luck", "naiyou", "evidence"]}},
        "tairetsu": {"type": "object", "properties": {k: _ROWS for k, _ in FORMATION}, "required": [k for k, _ in FORMATION]},
        "confidence": {"type": "number"},
        "narration": {"type": "string"},
    },
    "required": ["last_back_leader", "top3", "B", "riders", "tairetsu", "confidence", "narration"],
}


def build_karte_prompt(r: dict) -> str:
    E = sorted(r["entries"], key=lambda e: e["car"])
    ent = " / ".join(f"{e['car']}{e['name']}({e.get('style') or '-'})" for e in E)
    lines = r["line"]["lines"]
    return f"""あなたは競輪のレース映像を分析する専門家です。添付はダイジェスト映像（終盤約1周半〜ゴール）です。
目的は選手ごとの「癖」の記録です。結果の良し悪しではなく、各選手が何をしたかを映像で見えたとおりに記録してください。
ユニフォームの色：{COLORS}

【事前情報】
{r['venue']}{r['race_no']}R {r.get('race_type', '')}
出走：{ent}
並び（予想）：{'  '.join('-'.join(map(str, l)) for l in lines)}

【確認問題】映像で見えたままを答える（記録の信頼度の確認に使う）
- last_back_leader / B：最終バックで先頭の車番 ／ top3：ゴール順の上位3車

【全選手について riders に】evidence には映像の何秒あたりのどんな場面かを必ず書く
- role：このレースで実際にいた立場（先頭／番手／3番手以降／単騎）。予想の並びと違えば実際の方
- tactic：取った戦法。先行（主導権を取って逃げた）／カマシ（後方から一気に叩いた）／捲り（中団・後方から外を捲った）／
  巻き返し（一度下げてから再度仕掛けた）／番手捲り（番手から前の選手を見切って自分で出た）／追込（後方から直線で伸ばした）／
  マーク（前の選手に付いて行った）／切り替え（付いていたラインを捨てて別の位置へ）／仕掛けず
- start_where：最初に仕掛けた（踏み出した）場所。仕掛けなければ「仕掛けず」
- start_pos：仕掛けた瞬間に前から何番目にいたか（仕掛けなければ null）
- follow：番手選手だけ。前の選手への追走（しっかり付いた／少し離れた／千切れた）。番手以外は null
- block：番手選手だけ。後ろから来た捲り・カマシに横の動き（ブロック・牽制）をしたか、その結果。番手以外は null
- bante_makuri：番手選手だけ。番手捲りをしたか。番手以外は null
- blocked：自分がブロック・牽制・競りを受けたか、受けたときどうなったか（されなかった／乗り越えた＝受けても前に出た／耐えた＝位置を守った／位置を下げた／飛ばされた）
- nakawari：直線（4角以降）で選手と選手の間を割ろうとしたか、その結果
- saved_legs：4コーナー付近まで脚を使っていなかったか（温存していれば true）
- tobi：飛びつき。自分のラインで戦わず、他のライン（主に先行する選手）の番手に横から入り込んで、その位置を取りに行ったか。
  飛びついて番手を奪った／飛びついたが奪えず（競り負け・外に浮いた）／しなかった。実況の「飛びつき」「番手を取りに」「競り」も参考にする
- tobi_def：飛びつかれた側（その番手にいた選手）。飛びつかれたが守った／飛びつかれて奪われた／されなかった
- nobi：最終3〜4角からゴールまでの伸び。周りの選手と比べて 鋭く伸びた／伸びた／横ばい（同じ脚色）／失速した。位置や着順ではなく脚色で判断する
- reserve：ゴールした時の余力。余裕あり（まだ脚がある、流している、前が詰まって脚を余した）／普通／一杯（脚が上がった、ふらついた）
- sue：先行・カマシで前に出た選手の末脚。最後まで踏み切った（ゴールまでスピードが落ちない）／ゴール前でタレた／早めに失速した（3〜4角までに）。前に出ていなければ「該当なし」
- kasoku：自分で仕掛けた選手（捲り・カマシ・巻き返し・先行）の踏み出しの加速。一気に加速した（周りを置き去りにする）／じわじわ／加速しなかった。仕掛けていなければ「該当なし」
- todoki：仕掛けた選手が、仕掛けた位置から先頭まで届いたか。先頭まで届いた／届きかけた（並んだが前に出られない）／届かなかった。仕掛けていなければ「該当なし」
- luck：展開の恵まれ方。恵まれた（脚を使わずに好位、前が止まった、内が空いた等）／普通／不利だった（外を回された、詰まった、落車の影響、ブロックを受けた等）
- naiyou：着順と比べた内容。着順以上の内容（不利や展開の悪さの中で強い走り。外を回して伸びた、先行して最後まで粘った等）／着順どおり／着順ほどの内容ではない（展開に恵まれた着順）。
  着順に引っ張られず、上の sue・kasoku・todoki・luck・blocked と映像の事実から判断する
【実況の音声】映像には実況の声が入っている。「牽制」「ブロック」「張った」「止めた」「飛ばした」「競り」「割った」などの言葉は、
block・blocked・nakawari の判断の参考にする。ただし実況は言い間違いや言い漏れがあるので、最後は映像で確かめ、映像と合わなければ映像を優先する。
narration には、実況が言った駆け引き（牽制・ブロック・競りなど）を何秒あたりで誰について言ったか、短くまとめる（なければ「なし」）。
【隊列 tairetsu】次の各時点で、全体の並びを前から順に車番で記録する。横に並んでいる（併走している）車は同じ組に内側から入れる。
例：[[9], [4], [3, 5], [7], [1], [8], [6], [2]] ＝ 先頭9、2番目4、3番目で3（内）と5（外）が併走、…
- shuukai：周回中（赤板より前）／akaban：赤板（残り2周）／dasho：打鐘（鐘が鳴った時）／home：最終ホーム／back：最終バック
- その時点が映像に映っていない、または並びが読み取れないときは空の配列 [] にする（推測で埋めない）。映像が打鐘の後から始まるなら shuukai・akaban は []
- 途中で離れた・落車した車も、その時点で見えた位置に入れる。見えない車は入れなくてよい
最後に confidence（読み取りの自信 0〜1）。"""


class Gemini:
    def __init__(self, key: str, model: str, interval: float = 0.0):
        self.key, self.model = key, model
        self.lock = threading.Lock()
        self.pause_until = 0.0
        self.use_schema = True
        self.interval = interval  # 送信の最小間隔（秒）。無料枠で1分あたりの上限に当たらないように
        self.next_send = 0.0
        self.daily_out = False  # 1日の上限に達したら True（その日はもう送らない）

    def _wait_turn(self):
        with self.lock:
            t = max(self.next_send, self.pause_until, time.time())
            self.next_send = t + self.interval
        if t > time.time():
            time.sleep(t - time.time())

    def ask(self, video: bytes | None, prompt: str, schema: dict | None = None) -> tuple[dict | None, dict, str]:
        for attempt in range(8):
            if self.daily_out:
                return None, {}, "daily_quota"
            self._wait_turn()
            gen = {"temperature": 0.2, "responseMimeType": "application/json"}
            if video is not None:
                gen["mediaResolution"] = "MEDIA_RESOLUTION_HIGH"
            if self.use_schema:
                gen["responseJsonSchema"] = schema or SCHEMA
            # video=None なら文章だけで聞く（ai/yosoka.py の予想家AIが使う）
            parts = ([{"inline_data": {"mime_type": "video/mp4", "data": base64.b64encode(video).decode()}, "video_metadata": {"fps": 2}}]
                     if video is not None else []) + [{"text": prompt}]
            body = {"contents": [{"parts": parts}], "generationConfig": gen}
            try:
                r = requests.post(f"{GEMINI}/models/{self.model}:generateContent?key={self.key}", json=body, timeout=900)
            except requests.RequestException as e:
                print("  gemini接続エラー", repr(e)[:150], flush=True)
                time.sleep(20)
                continue
            if r.status_code == 200:
                j = r.json()
                try:
                    text = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
                    return json.loads(text), j.get("usageMetadata", {}), ""
                except (KeyError, IndexError, ValueError):
                    return None, j.get("usageMetadata", {}), json.dumps(j, ensure_ascii=False)[:500]
            if r.status_code == 400 and self.use_schema and "schema" in r.text.lower():
                print("  回答形式の指定が使えないモデルなので、指定なしに切り替え", flush=True)
                self.use_schema = False
                continue
            if r.status_code == 429:
                # どの上限に当たったかを残す（1日の上限なら、その日は打ち切って翌日に続きから）
                quota = ",".join(sorted(set(re.findall(r'"quotaId":\s*"([^"]+)"', r.text)))) or r.text[:200].replace("\n", " ")
                if "PerDay" in quota:
                    print(f"  gemini 1日の上限に達したので今日は終了（{quota}）", flush=True)
                    self.daily_out = True
                    return None, {}, "daily_quota"
                print(f"  gemini 429（{quota}）", flush=True)
            if r.status_code in (429, 500, 503):
                back = min(60 * (attempt + 1), 300)
                with self.lock:  # 全ワーカーでまとめて待つ
                    self.pause_until = max(self.pause_until, time.time() + back)
                print(f"  gemini {r.status_code} {back}秒待ち", flush=True)
                continue
            return None, {}, f"{r.status_code} {r.text[:300]}"
        return None, {}, "retry exhausted"


def key_check(gem: Gemini) -> str:
    """短い文章を1回だけ送り、キーとクレジットが使えるかを確かめる（ほぼ無料）。使えなければ理由を返す"""
    try:
        r = requests.post(f"{GEMINI}/models/{gem.model}:generateContent?key={gem.key}",
                          json={"contents": [{"parts": [{"text": "「はい」とだけ答えて"}]}]}, timeout=60)
    except requests.RequestException as e:
        return "接続できない " + type(e).__name__   # 例外の文にはキー入りのURLが含まれるので、種類だけ出す
    if r.status_code == 200:
        return "使える"
    try:
        msg = r.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        msg = r.text
    return f"使えない 状態{r.status_code} {msg[:300]}".replace(gem.key, "***").replace("\n", " ")


USD_IN, USD_OUT = 0.75, 3.75   # gemini-3.8-flash の料金（ドル、100万トークンあたり。考える分は出力に入る）。2027-01-01 から倍
YEN_PER_USD = 176              # 1ドル160円に消費税10%を足した、多めの見積もり


def cost_yen(usage: dict, day: date | None = None) -> float:
    """1回の分析にかかった費用の目安（円）。実際の請求額ではなく、使いすぎを防ぐための多めの見積もり"""
    day = day or datetime.now(timezone(timedelta(hours=9))).date()
    usd = (usage.get("promptTokenCount", 0) * USD_IN
           + (usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)) * USD_OUT) / 1e6
    return usd * YEN_PER_USD * (2 if day >= date(2027, 1, 1) else 1)


def digest(sess: requests.Session, r: dict) -> str | None:
    page = sess.get(r["url"], timeout=30).text
    m = re.search(r"loadDigestVideoFromApi\(([^)]*)\)", page)
    if not m:
        return None
    a = [x.strip().strip("'\"") for x in m.group(1).split(",")]
    res = sess.post("https://keirin.kdreams.jp/api/json/kaisai/get_keirinjp_digest_url",
                    data={"kyogijoCd": a[0], "gradeCd": a[1], "kaisaiDate": a[2], "raceNo": a[3]},
                    headers={"X-Requested-With": "XMLHttpRequest"}, timeout=20)
    try:
        u = res.json().get("data")
    except ValueError:
        return None
    return u if isinstance(u, str) and u.startswith("http") else None


def fetch_video(sess: requests.Session, url: str, audio: bool = False) -> bytes | None:
    with tempfile.TemporaryDirectory() as d:
        raw, out = Path(d) / "raw.mp4", Path(d) / "out.mp4"
        with sess.get(url, stream=True, timeout=120) as res:
            if res.status_code != 200:
                return None
            with open(raw, "wb") as f:
                for c in res.iter_content(1 << 16):
                    f.write(c)
        # 音声は実況を聞かせるときだけ残す（モノラル・低ビットレートで十分）
        snd = ["-c:a", "aac", "-ac", "1", "-b:a", "32k"] if audio else ["-an"]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-vf", "scale=-2:720", *snd,
                        "-c:v", "libx264", "-crf", "26", "-preset", "veryfast", str(out)], check=True)
        return out.read_bytes()


def truth(r: dict) -> dict:
    res = r["result"]
    order = [x["car"] for x in sorted([x for x in res if str(x["rank"]).isdigit()], key=lambda x: int(x["rank"]))]
    sb = {k: next((x["car"] for x in res if k in (x.get("sb") or "")), None) for k in ("S", "B")}
    return {"order": order, **sb}


def check(pred: dict | None, t: dict) -> dict:
    if not pred:
        return {}
    return {"top3": (pred.get("top3") or [])[:3] == t["order"][:3],
            "B": pred.get("B") == t["B"] or pred.get("last_back_leader") == t["B"],
            "S": pred.get("S") == t["S"] if pred.get("S") is not None else None}


def candidates(data: Path, days: int) -> list[dict]:
    since = (date.today() - timedelta(days=days)).isoformat()
    out = []
    for f in sorted((data / "races").glob("*/*.jsonl.gz"), reverse=True):
        if f.name[:10] < since:
            break
        for line in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(line)
            if r.get("result") and len(r.get("entries", [])) >= 5 and "ガールズ" not in r.get("race_type", "") \
                    and r.get("line", {}).get("lines"):
                out.append(r)
    return out


def karte_candidates(data: Path, since: str, meets: int = 3, until: str = "") -> list[dict]:
    """S級の各選手の直近 meets 節（since 以降）に入っている S級のレース。新しい日付から順に。
    until（この日まで）を渡したときは過去分の追加とみなし、節の数で絞らずその期間のS級のレースを全部返す"""
    races = []
    for f in sorted((data / "races").glob("*/*.jsonl.gz")):
        if f.name[:10] < since or (until and f.name[:10] > until):
            continue
        for line in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(line)
            if r.get("result") and len(r.get("entries", [])) >= 5 and r.get("line", {}).get("lines") \
                    and any(str(e.get("class") or "").startswith("S") for e in r["entries"]):
                races.append(r)
    if until:
        return sorted(races, key=lambda r: (r["date"], r["race_id"]), reverse=True)
    first = {}
    by_rider = {}
    for r in races:
        mk = r["race_id"][:10]   # 場コード＋開催初日 = 節
        first.setdefault(mk, r["date"])
        for e in r["entries"]:
            if str(e.get("class") or "").startswith("S"):
                by_rider.setdefault(e["name"], set()).add(mk)
    keep = {m for ms in by_rider.values() for m in sorted(ms, key=lambda m: first[m])[-meets:]}
    return sorted([r for r in races if r["race_id"][:10] in keep], key=lambda r: r["date"], reverse=True)


NO_VIDEO_STOP = 20   # 過去分：1件も分析できないまま、映像なしがこの数になったら打ち切る
NG_STOP = 10         # 過去分：分析の失敗がこの数になり、成功より多ければ打ち切る
RETRY_DAYS = 14   # 映像が見つからなくても、開催日からこの日数がたつまでは「まだ公開されていない」とみなして取り直す


def video_late(rec: dict) -> bool:
    """「映像なし」の記録が、開催日から間もない（公開待ちかもしれない）ときのものか。
    12/26 の12レースを翌朝に「映像なし＝済み」と記録し、その後ずっと飛ばしていた対策。
    12/26〜27 は開催再開の直後で、公式の映像そのものが翌日夜になっても出ていなかったので、長めに待つ"""
    try:
        d0 = datetime.fromisoformat(rec["date"]).date()
        return (datetime.fromisoformat(rec["fetched_at"]).astimezone(timezone.utc).date() - d0).days < RETRY_DAYS
    except (KeyError, ValueError):
        return False


def done_ids(data: Path, folder: str = "video") -> set[str]:
    s = set()
    for f in (data / folder).glob("*.jsonl.gz"):
        for line in gzip.open(f, "rt", encoding="utf-8"):
            j = json.loads(line)
            if j.get("result") is not None or (j.get("skip") and not video_late(j)):
                s.add(j["race_id"])
    return s


def run(a):
    data = Path(a.data)
    karte = a.mode == "karte"
    folder = "video_karte" if karte else "video"
    if a.compare:
        # 比べるための分析し直し：分析済みのカルテのうち、番手のブロックや横の動きがあったレースを、
        # 今のやり方（音声つき）でもう一度分析して video_karte_compare/ に保存する（本番の記録は変えない）
        old = {}
        for f in (data / folder).glob("*.jsonl.gz"):
            for line in gzip.open(f, "rt", encoding="utf-8"):
                j = json.loads(line)
                rs = (j.get("result") or {}).get("riders") or []
                if any(x.get("block") in ("した・止めた", "した・止められず") or x.get("blocked") not in (None, "されなかった") for x in rs):
                    old[j["race_id"]] = j
        folder = "video_karte_compare"
    (data / folder).mkdir(parents=True, exist_ok=True)
    gem = Gemini(os.environ["GEMINI_API_KEY"], a.model, a.interval)
    done = done_ids(data, folder)
    past = a.until if karte else ""   # 過去分をまとめて足すとき
    cands = karte_candidates(data, a.since, until=past) if karte else candidates(data, a.days)
    redo = [d.strip() for d in (a.redo or "").split(",") if d.strip()] if karte else []
    if redo:
        # 分析し直し：指定日の分析済みのレースを今のやり方（KARTE_VERSION）でもう一度分析し、終わったら古い記録を消す
        cur, old_ids, new_ids = f"karte{KARTE_VERSION}", set(), set()
        for d in redo:
            for f in (data / folder).glob(f"{d}*.jsonl.gz"):
                for line in gzip.open(f, "rt", encoding="utf-8"):
                    j = json.loads(line)
                    if j.get("result"):
                        (new_ids if j.get("prompt_version") == cur else old_ids).add(j["race_id"])
        old_ids -= new_ids
        done -= old_ids
        cands = []
        for d in redo:
            f = data / "races" / d[:4] / f"{d}.jsonl.gz"
            if f.exists():
                cands += [r for r in map(json.loads, gzip.open(f, "rt", encoding="utf-8")) if r["race_id"] in old_ids]
    if a.compare:
        cands = [r for r in cands if r["race_id"] in old][: a.compare]
    todo = [r for r in cands if r["race_id"] not in done
            and int(r["race_id"]) % a.shards == a.shard][: a.limit]
    tag = f".s{a.shard}" if a.shards > 1 else ""
    print(f"[分担 {a.shard + 1}/{a.shards}] 対象 {len(todo)} レース（済 {len(done)}）model={a.model} workers={a.workers}", flush=True)
    if todo:
        print("Gemini（キーとクレジット）：", key_check(gem), flush=True)
    t_end = time.time() + a.minutes * 60
    wlock = threading.Lock()
    stats = {"ok": 0, "ng": 0, "skip": 0, "wait": 0, "tok": 0, "yen": 0.0, "top3": 0, "B": 0}
    since_push = [0]

    def save(rec: dict, d: str):
        with wlock:
            with gzip.open(data / folder / f"{d}{tag}.jsonl.gz", "at", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            since_push[0] += 1
            if a.push_every and since_push[0] >= a.push_every:
                subprocess.run(["bash", "tools/data_branch.sh", "push", "video"], check=False)
                since_push[0] = 0

    def stop() -> str:
        """新しいレースを始めてよいか。止める理由があれば返す"""
        if a.max_yen and stats["yen"] >= a.max_yen:
            return f"費用の上限（約{a.max_yen:.0f}円）に達した"
        if past and stats["wait"] >= NO_VIDEO_STOP and not stats["ok"]:
            return f"始めから{NO_VIDEO_STOP}レース続けて映像が無い（公式サイト側の問題かもしれない）"
        if past and stats["ng"] >= NG_STOP and stats["ng"] > stats["ok"]:
            return f"分析の失敗が{NG_STOP}件を超えた（クレジット切れなどのおそれ）"
        return "時間切れ" if time.time() > t_end else "1日の上限" if gem.daily_out else ""

    def work(r: dict):
        if stop():
            return
        sess = requests.Session()
        sess.headers.update({"User-Agent": UA, "Referer": "https://keirin.kdreams.jp/"})
        base = {"race_id": r["race_id"], "date": r["date"], "model": a.model, "prompt_version": (f"karte{KARTE_VERSION}" if karte else PROMPT_VERSION),
                "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        try:
            url = digest(sess, r)
            vid = fetch_video(sess, url, audio=karte) if url else None
        except Exception as e:  # noqa: BLE001
            print("  映像取得エラー", r["race_id"], repr(e)[:120], flush=True)
            return
        if not vid:
            why = "映像のURLがまだ無い" if not url else "映像を取れない"
            if past:   # 過去分は記録しない（あとでもう一度試せるように）
                print(f"  ! 映像なし {r['race_id']} {r['date']} {r['venue']}{r['race_no']}R {why}（過去分なので記録しない）", flush=True)
                stats["wait"] += 1
                return
            if video_late(base):   # 済みにしない（次の回でもう一度試す）
                print(f"  ! 映像なし {r['race_id']} {r['date']} {r['venue']}{r['race_no']}R {why}（公開待ちとして次の回で取り直す）", flush=True)
                stats["wait"] += 1
                return
            print(f"  ! 映像なし {r['race_id']} {r['date']} {r['venue']}{r['race_no']}R {why}（{RETRY_DAYS}日たったので、あきらめる）", flush=True)
            save({**base, "skip": "no_video", "video_url": url}, r["date"])
            stats["skip"] += 1
            return
        pred, usage, err = gem.ask(vid, build_karte_prompt(r) if karte else build_prompt(r), KARTE_SCHEMA if karte else None)
        if err == "daily_quota":  # 記録しない（翌日に続きから回す）
            return
        t = truth(r)
        c = check(pred, t)
        save({**base, "video_url": url, "result": pred, "usage": usage, "error": err or None, "truth": t, "check": c}, r["date"])
        stats["ok" if pred else "ng"] += 1
        stats["tok"] += usage.get("totalTokenCount", 0)
        stats["yen"] += cost_yen(usage)
        stats["top3"] += bool(c.get("top3"))
        stats["B"] += bool(c.get("B"))
        n = stats["ok"]
        print(f"{r['date']} {r['venue']}{r['race_no']}R {'ok' if pred else 'NG ' + err[:80]} "
              f"上位3{'○' if c.get('top3') else '×'} B{'○' if c.get('B') else '×'} | 累計 {n}件 "
              f"上位3一致{stats['top3']}/{n} B一致{stats['B']}/{n} トークン{stats['tok']:,} 約{stats['yen']:.0f}円", flush=True)

    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(work, todo))
    stats["yen"] = round(stats["yen"])
    why = stop()
    print("完了", stats, f"（途中で終了：{why}）" if why else "", flush=True)
    for d in redo:
        compact(data / folder, d)


def compact(folder: Path, d: str):
    """指定日の古い記録を消して1レース1件にする（結果のある記録のうち、いちばん新しいやり方のもの）。
    新しい記録の着順の読み取りが外れて、古い記録が合っていたときだけ古い方も残す（カルテの集計は着順の合った記録しか使わないため）。"""
    ver = lambda x: int(str(x.get("prompt_version") or "karte1").replace("karte", "") or 1)
    for f in folder.glob(f"{d}*.jsonl.gz"):
        recs = [json.loads(l) for l in gzip.open(f, "rt", encoding="utf-8")]
        best, good = {}, {}
        for j in recs:
            k = j["race_id"]
            if best.get(k) is None or (bool(j.get("result")), ver(j)) >= (bool(best[k].get("result")), ver(best[k])):
                best[k] = j
            if j.get("result") and (j.get("check") or {}).get("top3") and (k not in good or ver(j) >= ver(good[k])):
                good[k] = j
        keep = list(best.values()) + [g for k, g in good.items() if g is not best[k]]
        with gzip.open(f, "wt", encoding="utf-8") as w:
            for j in keep:
                w.write(json.dumps(j, ensure_ascii=False) + "\n")
        print(f"{f.name}: {len(recs)} 件 → {len(keep)} 件", flush=True)

def main(argv=None):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("run")
    q.add_argument("--data", required=True)
    q.add_argument("--days", type=int, default=30)
    q.add_argument("--limit", type=int, default=1000)
    q.add_argument("--workers", type=int, default=1)
    q.add_argument("--interval", type=float, default=0, help="Gemini への送信の最小間隔（秒）")
    q.add_argument("--minutes", type=float, default=330)
    q.add_argument("--push-every", type=int, default=20)
    q.add_argument("--shard", type=int, default=0)
    q.add_argument("--shards", type=int, default=1)
    q.add_argument("--model", default=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"))
    q.add_argument("--mode", choices=["eval", "karte"], default="eval", help="karte: S級の選手カルテ用（保存先 video_karte/）")
    q.add_argument("--since", default="2026-10-01", help="karte: この日以降のレースから直近3節を選ぶ")
    q.add_argument("--until", default="", help="karte: 過去分をまとめて足すとき、この日まで（--since からこの日までのS級のレースを全部）")
    q.add_argument("--max-yen", type=float, default=0, help="費用の上限（円の目安）。達したら新しいレースを始めない。0なら上限なし")
    q.add_argument("--redo", default="", help="karte: この日（カンマ区切り）の分析済みレースを今のやり方で分析し直して上書き（例 2026-12-14,2026-12-15）")
    q.add_argument("--compare", type=int, default=0, help="karte: 横の動きがあった分析済みレースを N 件、今のやり方で分析し直して video_karte_compare/ に保存（比較用）")
    a = p.parse_args(argv)
    if a.cmd == "run":
        run(a)


if __name__ == "__main__":
    sys.exit(main())
