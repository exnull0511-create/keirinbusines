"""LINE への通知（LINE Messaging API の push メッセージ。オートレースの auotrace/collector/notify_line.py と同じ仕組み）

必要な設定（GitHub のこのリポジトリの Settings → Secrets and variables → Actions → Repository secrets。値はチャットやコードに書かない）
  LINE_CHANNEL_ACCESS_TOKEN  LINE Developers の Messaging API チャネルの「チャネルアクセストークン（長期）」
  LINE_USER_ID               同じチャネルの「あなたのユーザーID」（チャネル基本設定の一番下、U から始まる33文字）
どちらかが無ければ送らない（エラーにもしない）。リポジトリもログも公開なので、値はログに出さない。

  python -m collector.notify_line "テスト"     # 試しに1通送り、今月の残りの通数を出す（line-test ワークフロー）

無料プランは月200通（送った相手の人数で数える。1通に何行入れても1通）。超えると LINE が断り、その月は届かなくなる。
"""
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.line.me/v2/bot/message/"


def enabled():
    return bool(os.environ.get("LINE_CHANNEL_ACCESS_TOKEN") and os.environ.get("LINE_USER_ID"))


def _call(path, body=None):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 method="GET" if body is None else "POST",
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["LINE_CHANNEL_ACCESS_TOKEN"].strip()})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b"{}")


def left():
    """今月あと何通送れるか。上限なし・確認できないときは None"""
    try:
        q = _call("quota")
        return max(0, q["value"] - _call("quota/consumption")["totalUsage"]) if q.get("type") == "limited" else None
    except Exception as e:
        print("  ! LINEの残りの通数を確認できない", type(e).__name__, getattr(e, "code", ""), flush=True)
        return None


def send(text):
    """1通送る。送れたら True。失敗しても例外は出さない（オッズの記録を止めないため）"""
    if not enabled():
        return False
    try:
        _call("push", {"to": os.environ["LINE_USER_ID"].strip(), "messages": [{"type": "text", "text": text[:4900]}]})
        return True
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read()).get("message")   # 例「You have reached your monthly limit.」
        except Exception:
            why = ""
        print("  ! LINEの送信に失敗 状態", e.code, why, flush=True)
    except Exception as e:
        print("  ! LINEの送信に失敗", type(e).__name__, flush=True)
    return False


if __name__ == "__main__":
    if not enabled():
        print("LINE_CHANNEL_ACCESS_TOKEN か LINE_USER_ID が登録されていないので送れません")
        sys.exit(1)
    ok = send(" ".join(sys.argv[1:]) or "競輪AIオフィスからのテスト通知です")
    print("送信" + ("成功" if ok else "失敗"), "／今月の残り", left(), "通")
    sys.exit(0 if ok else 1)
