"""Loopback-only fake Tagger. Not an AI inference test."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread


# {
# 責務: [ TaggerFixture: タガーの HTTP 応答を模擬するテスト用サーバーを表す ]
# フィールド: [ ]
# }
class TaggerFixture:
    # {
    # 責務: [ __init__: タガーの応答内容を設定し、模擬サーバーを起動する ]
    # 処理: [ 1: 応答の内容を保持する, 2: HTTP ハンドラーを作る, 3: サーバーを起動する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def __init__(self):
        self.requests = []
        self.code = 200
        self.payload = {
            "general": {"landscape": 0.95, "sky": 0.7, "low_score": 0.1},
            "character": {"fixture_character": 0.9},
            "rating": {"safe": 0.9, "questionable": 0.1},
            "caption": "fixture caption",
            "style": {"must_not_be_content": 0.99},
        }
        self.models = {"models": ["fixture-model"]}
        self.redirect = None
        fixture = self

        # {
        # 責務: [ Handler: 模擬タガーの HTTP ハンドラーを表す ]
        # フィールド: [ ]
        # }
        class Handler(BaseHTTPRequestHandler):
            # {
            # 責務: [ log_message: HTTP サーバーの標準ログ出力を抑止する ]
            # 処理: [ 1: 何も出力しない ]
            # 引数: [ format: ログの書式, args: ログの引数 ]
            # 戻り値: [ ]
            # }
            def log_message(self, *args):
                pass

            # {
            # 責務: [ do_GET: GET 要求に対して模擬応答を返す ]
            # 処理: [ 1: respond で応答する ]
            # 引数: [ ]
            # 戻り値: [ ]
            # }
            def do_GET(self):
                fixture.requests.append(("GET", self.path, None))
                self.respond(fixture.models)

            # {
            # 責務: [ do_POST: POST 要求に対して模擬応答を返す ]
            # 処理: [ 1: respond で応答する ]
            # 引数: [ ]
            # 戻り値: [ ]
            # }
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fixture.requests.append(("POST", self.path, data))
                self.respond(fixture.payload)

            # {
            # 責務: [ respond: 設定された状態コードと本文で応答を書き出す ]
            # 処理: [ 1: 状態コードを送る, 2: 転送先があれば転送ヘッダーを付ける, 3: 本文を書き出す ]
            # 引数: [ payload: 書き出す本文 ]
            # 戻り値: [ ]
            # }
            def respond(self, payload):
                self.send_response(fixture.code)
                if fixture.redirect:
                    self.send_header("Location", fixture.redirect)
                self.send_header("Content-Type", "application/json")
                data = json.dumps(payload).encode()
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/pixai/v1/interrogate"

    # {
    # 責務: [ close: 模擬サーバーを停止し、リソースを解放する ]
    # 処理: [ 1: サーバーを停止する, 2: 待ち受けを閉じる ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
