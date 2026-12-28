"""HTTP Processor の代表実装（テスト用フィクスチャ）。

GET /health、POST /process、POST /cancel を持つ。
/process は入力を出力へ写して「|http」を追記し、{"ok": true, "warnings": []} を返す。
設定 fail を真にすると {"ok": false, "error": ...} を返し、sleep_seconds で遅延を再現する。
"""

from __future__ import annotations

import json
import shutil
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


# {
#   責務: [CopyProcessorHandler: HTTP 要求を Post Processor の契約どおりに処理する]
#   フィールド: []
#   処理: [パスに応じて健康確認・処理・キャンセルを行い、JSONで応答する]
#   補足: [キャンセル件数は server.cancel_count に数える]
# }
class CopyProcessorHandler(BaseHTTPRequestHandler):
    # {
    #   責務: [do_GET: 健康確認の要求に応答する]
    #   処理: [/health なら 200 を返し、それ以外は 404 を返す]
    #   引数: []
    #   戻り値: []
    # }
    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
        else:
            self._send_json(404, {"error": "not found"})

    # {
    #   責務: [do_POST: 処理要求とキャンセル要求を振り分ける]
    #   処理: [1: /process なら処理する, 2: /cancel なら件数を増やす, 3: それ以外は 404 を返す]
    #   引数: []
    #   戻り値: []
    # }
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/cancel":
            self.server.cancel_count += 1  # type: ignore[attr-defined]
            self._send_json(200, {"ok": True})
            return
        if self.path != "/process":
            self._send_json(404, {"ok": False, "error": "not found"})
            return
        settings = body.get("settings", {})
        time.sleep(float(settings.get("sleep_seconds", 0)))
        if settings.get("fail"):
            self._send_json(200, {"ok": False, "error": "意図的な失敗です"})
            return
        shutil.copyfile(body["input_path"], body["output_path"])
        with open(body["output_path"], "ab") as handle:
            handle.write(b"|http")
        self._send_json(200, {"ok": True, "warnings": ["http sample warning"]})

    # {
    #   責務: [_send_json: JSON 応答を書き出す]
    #   処理: [1: ステータスを書く, 2: JSON をUTF-8で書く]
    #   引数: [status: HTTP ステータス, payload: 応答の辞書]
    #   戻り値: []
    # }
    def _send_json(self, status: int, payload: dict[str, object]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # {
    #   責務: [log_message: 標準出力へのアクセスログを抑止する]
    #   処理: [何もしない]
    #   引数: [format: ログ書式, args: 書式の引数]
    #   戻り値: []
    # }
    def log_message(self, format: str, *args: object) -> None:
        return None


# {
#   責務: [make_server: 127.0.0.1 の空きポートで代表 HTTP Processor を起動可能な状態にする]
#   処理: [1: ポート0で ThreadingHTTPServer を作る, 2: キャンセル件数の属性を置く, 3: スレッドを終了可能にする]
#   引数: []
#   戻り値: [server: 未起動の HTTP サーバー（serve_forever で起動する）]
# }
def make_server() -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", 0), CopyProcessorHandler)
    server.cancel_count = 0  # type: ignore[attr-defined]
    server.daemon_threads = True
    return server
