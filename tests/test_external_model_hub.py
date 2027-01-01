"""外部モデル取得の単体テスト。実際の通信はしない（偽の opener を使う）。"""

import hashlib
import http.server
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from scripts.backend import external_model_hub as hub


# {
#   責務: [ローカルのテスト用サーバとして、受け取った Authorization を記録し、本体または 302 を返す。]
#   フィールド: [ なし ]
# }
class ScriptedHandler(http.server.BaseHTTPRequestHandler):
    """
    責務: ローカルのテスト用サーバとして、受け取った Authorization を記録し、本体または 302 を返す。
    補足: server.redirect_to が設定されていれば /example/ 配下への要求を 302 で転送先へ送る。
    """

    # {
    #   責務: [GET 要求を記録し、設定に応じて 302 か本体を返す。]
    #   処理: [ 1: path と Authorization を記録する, 2: redirect_to があれば 302 を返す, 3: 無ければ本体を返す ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def do_GET(self):
        """
        責務: GET 要求を記録し、設定に応じて 302 か本体を返す。
        """
        self.server.requests.append((self.path, self.headers.get("Authorization")))
        if self.server.redirect_to and self.path.startswith("/example/"):
            self.send_response(302)
            self.send_header("Location", self.server.redirect_to)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.server.body)))
        self.end_headers()
        self.wfile.write(self.server.body)

    # {
    #   責務: [テスト中のアクセスログを標準出力に出さない。]
    #   処理: [ 1: 何もしない ]
    #   引数: [*args]
    #   戻り値: [ なし ]
    # }
    def log_message(self, *args):
        """
        責務: テスト中のアクセスログを標準出力に出さない。
        """


# {
#   責務: [urlopen の戻り値の代わりに、バイト列を読ませる偽の応答。]
#   フィールド: [ なし ]
# }
class FakeResponse(io.BytesIO):
    """
    責務: urlopen の戻り値の代わりに、バイト列を読ませる偽の応答。
    """

    # {
    #   責務: [with 文に入る時、自身を返す。]
    #   処理: [ 1: 自身（self）を返す ]
    #   引数: [ なし ]
    #   戻り値: [FakeResponse 自身。]
    # }
    def __enter__(self):
        return self

    # {
    #   責務: [with 文を抜ける時、例外を抑止せず False を返す。]
    #   処理: [ 1: 例外を握りつぶさないため False を返す ]
    #   引数: [ *exc（例外情報） ]
    #   戻り値: [False。]
    # }
    def __exit__(self, *exc):
        return False


# {
#   責務: [テスト用の登録簿を作る。サイズと SHA-256 は payload から計算する。]
#   処理: [ 1: payload からサイズと SHA-256 を計算する, 2: revision を入れた登録簿 dict を組み立てる ]
#   引数: [payload, revision]
#   戻り値: [登録簿 dict。]
# }
def make_registry(payload, revision="a" * 40):
    """
    責務: テスト用の登録簿を作る。サイズと SHA-256 は payload から計算する。
    引数: payload（bytes）、revision（文字列）。
    戻り値: 登録簿 dict。
    """
    return {
        "schema_version": 1,
        "models": [
            {
                "id": "demo",
                "repo": "example/demo",
                "revision": revision,
                "slot": "checkpoints",
                "files": [
                    {
                        "path": "demo.safetensors",
                        "size": len(payload),
                        "sha256": hashlib.sha256(payload).hexdigest(),
                    }
                ],
            }
        ],
    }


# {
#   責務: [取得、検証、状態確認、トークンの扱いを確かめる。]
#   フィールド: [ なし ]
# }
class ExternalModelHubTest(unittest.TestCase):
    """
    責務: 取得、検証、状態確認、トークンの扱いを確かめる。
    """

    # {
    #   責務: [テスト用の一時ディレクトリと payload を用意する。]
    #   処理: [ 1: TemporaryDirectory を作る, 2: 配置先の root と payload を保持する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.payload = b"weights" * 1000

    # {
    #   責務: [テスト用の一時ディレクトリを削除する。]
    #   処理: [ 1: 一時ディレクトリを cleanup で消す ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def tearDown(self):
        self.tmp.cleanup()

    # {
    #   責務: [検証済みファイルが配置され、状態が fetched になることを確かめる。]
    #   処理: [ 1: 正しい payload で取得する, 2: 配置件数と、サイズ・ハッシュ両方の確認で fetched になることを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_fetch_places_verified_file_and_reports_status(self):
        registry = make_registry(self.payload)
        placed = hub.fetch_model(
            registry, "demo", self.root, opener=lambda request: FakeResponse(self.payload)
        )
        self.assertEqual(len(placed), 1)
        self.assertEqual(hub.model_status(registry, "demo", self.root), "fetched")
        self.assertEqual(hub.model_status(registry, "demo", self.root, verify_hash=True), "fetched")

    # {
    #   責務: [同サイズの偽データでも SHA-256 不一致で拒否され、.part と配置先が残らないことを確かめる。]
    #   処理: [ 1: 同サイズの偽データで取得する, 2: ModelIntegrityError と、配置先・.part が無いことを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_hash_mismatch_is_rejected_and_partial_is_removed(self):
        registry = make_registry(self.payload)
        tampered = b"X" * len(self.payload)
        with self.assertRaises(hub.ModelIntegrityError):
            hub.fetch_model(
                registry, "demo", self.root, opener=lambda request: FakeResponse(tampered)
            )
        target = self.root / "checkpoints" / "demo.safetensors"
        self.assertFalse(target.exists())
        self.assertFalse(target.with_name(target.name + ".part").exists())
        self.assertEqual(hub.model_status(registry, "demo", self.root), "not_fetched")

    # {
    #   責務: [配置後に中身が変わった時、ハッシュ確認だけが corrupt を検出することを確かめる。]
    #   処理: [ 1: 正しく取得後にファイルを書き換える, 2: サイズ確認では fetched、ハッシュ確認では corrupt になることを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_corrupt_file_is_detected_by_hash_check(self):
        registry = make_registry(self.payload)
        hub.fetch_model(
            registry, "demo", self.root, opener=lambda request: FakeResponse(self.payload)
        )
        target = self.root / "checkpoints" / "demo.safetensors"
        target.write_bytes(b"Y" * len(self.payload))
        self.assertEqual(hub.model_status(registry, "demo", self.root), "fetched")
        self.assertEqual(hub.model_status(registry, "demo", self.root, verify_hash=True), "corrupt")

    # {
    #   責務: [revision が未確定の登録簿を ValueError で拒否することを確かめる。]
    #   処理: [ 1: revision を空にした登録簿で取得する, 2: ValueError になることを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_unpinned_revision_is_refused(self):
        registry = make_registry(self.payload, revision="")
        with self.assertRaises(ValueError):
            hub.fetch_model(
                registry, "demo", self.root, opener=lambda request: FakeResponse(self.payload)
            )

    # {
    #   責務: [トークンが Authorization ヘッダにだけ載り、URL に含まれないことを確かめる。]
    #   処理: [ 1: 偽の opener で request を受け取る, 2: Bearer ヘッダがあり URL に含まれないことを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_token_is_sent_only_in_header_not_in_url(self):
        registry = make_registry(self.payload)
        seen = {}

        # {
        #   責務: [取得要求の URL と Authorization を記録し、偽の応答を返す。]
        #   処理: [ 1: request の URL と Authorization を記録する, 2: payload の偽応答を返す ]
        #   引数: [request]
        #   戻り値: [FakeResponse。]
        # }
        def opener(request):
            seen["url"] = request.full_url
            seen["auth"] = request.get_header("Authorization")
            return FakeResponse(self.payload)

        hub.fetch_model(registry, "demo", self.root, opener=opener, token="secret-token")
        self.assertEqual(seen["auth"], "Bearer secret-token")
        self.assertNotIn("secret-token", seen["url"])

    # {
    #   責務: [未登録 id と、親を指す path が拒否されることを確かめる。]
    #   処理: [ 1: 未登録 id で ModelNotRegisteredError になることを確かめる, 2: ../ を含む path で ValueError になることを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_unknown_id_and_unsafe_path_are_rejected(self):
        registry = make_registry(self.payload)
        with self.assertRaises(hub.ModelNotRegisteredError):
            hub.find_model(registry, "missing")
        registry["models"][0]["files"][0]["path"] = "../escape.safetensors"
        with self.assertRaises(ValueError):
            hub.fetch_model(
                registry, "demo", self.root, opener=lambda request: FakeResponse(self.payload)
            )

    # {
    #   責務: [127.0.0.1 上のテスト用サーバを起動し、テスト後に停止する。]
    #   処理: [ 1: 空きポートでサーバを作る, 2: 本体と転送先を設定する, 3: 別スレッドで応答させ、停止を登録する ]
    #   引数: [body, redirect_to]
    #   戻り値: [起動したサーバ（requests に受信記録が入る）。]
    # }
    def start_server(self, body, redirect_to=""):
        """
        責務: 127.0.0.1 上のテスト用サーバを起動し、テスト後に停止する。
        引数: body（bytes）、redirect_to（302 の転送先 URL、空なら 302 しない）。
        戻り値: 起動したサーバ。
        """
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ScriptedHandler)
        server.body = body
        server.redirect_to = redirect_to
        server.requests = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    # {
    #   責務: [別 origin（別ポート）へのリダイレクトでは Authorization が転送先に届かないことを確かめる。]
    #   処理: [ 1: 起点サーバと別ポートの配布サーバを立てる, 2: 起点で 302 させて取得する, 3: 配布サーバに Authorization が無いことを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_authorization_is_dropped_on_cross_origin_redirect(self):
        registry = make_registry(self.payload)
        cdn = self.start_server(self.payload)
        cdn_url = f"http://127.0.0.1:{cdn.server_address[1]}/cdn/demo.safetensors"
        origin = self.start_server(b"", redirect_to=cdn_url)
        base = f"http://127.0.0.1:{origin.server_address[1]}"
        with mock.patch.object(hub, "HF_BASE_URL", base):
            placed = hub.fetch_model(registry, "demo", self.root, token="secret-token")
        self.assertEqual(len(placed), 1)
        self.assertEqual(origin.requests[0][1], "Bearer secret-token")
        self.assertEqual(len(cdn.requests), 1)
        self.assertIsNone(cdn.requests[0][1])

    # {
    #   責務: [同一 origin へのリダイレクトでは Authorization が維持されることを確かめる。]
    #   処理: [ 1: 同じサーバ内で 302 させて取得する, 2: 転送先への要求に Authorization が残ることを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_authorization_is_kept_on_same_origin_redirect(self):
        registry = make_registry(self.payload)
        server = self.start_server(self.payload)
        base = f"http://127.0.0.1:{server.server_address[1]}"
        server.redirect_to = f"{base}/cdn/demo.safetensors"
        with mock.patch.object(hub, "HF_BASE_URL", base):
            hub.fetch_model(registry, "demo", self.root, token="secret-token")
        self.assertEqual(len(server.requests), 2)
        self.assertEqual(server.requests[1][0], "/cdn/demo.safetensors")
        self.assertEqual(server.requests[1][1], "Bearer secret-token")

    # {
    #   責務: [絶対 slot と親参照の slot が拒否され、root の外に何も書かれないことを確かめる。]
    #   処理: [ 1: 各 slot で取得すると ValueError になることを確かめる, 2: 偽の opener が呼ばれず、root が空のままなことを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_unsafe_slot_is_rejected_and_nothing_is_written(self):
        registry = make_registry(self.payload)
        calls = []

        # {
        #   責務: [呼ばれたことを記録する偽の opener。]
        #   処理: [ 1: 呼び出しを記録し、偽応答を返す ]
        #   引数: [request]
        #   戻り値: [FakeResponse。]
        # }
        def opener(request):
            calls.append(request)
            return FakeResponse(self.payload)

        absolute_slot = str(self.root.parent / "absolute_outside")
        for slot in ["../outside", absolute_slot]:
            registry["models"][0]["slot"] = slot
            with self.subTest(slot=slot):
                with self.assertRaises(ValueError):
                    hub.fetch_model(registry, "demo", self.root, opener=opener)
        self.assertEqual(calls, [])
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertFalse((self.root.parent / "absolute_outside").exists())

    # {
    #   責務: [予測可能な .part 名に既存の symlink があっても、外のファイルを書き換えず、配置先も symlink にならないことを確かめる。]
    #   処理: [ 1: 外部ファイルを指す symlink を .part 名に置く, 2: 取得する, 3: 外部ファイルが不変で、配置先が通常ファイルかつ正しいサイズになることを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_preexisting_symlink_at_partial_name_is_not_followed(self):
        registry = make_registry(self.payload)
        outside_dir = tempfile.TemporaryDirectory()
        self.addCleanup(outside_dir.cleanup)
        outside = Path(outside_dir.name) / "outside.bin"
        outside.write_bytes(b"ORIGINAL")
        target = self.root / "checkpoints" / "demo.safetensors"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.with_name(target.name + ".part").symlink_to(outside)
        hub.fetch_model(
            registry, "demo", self.root, opener=lambda request: FakeResponse(self.payload)
        )
        self.assertEqual(outside.read_bytes(), b"ORIGINAL")
        self.assertFalse(target.is_symlink())
        self.assertEqual(target.read_bytes(), self.payload)

    # {
    #   責務: [取得途中で TimeoutError が出ても、その例外が伝わり、一時ファイルが残らないことを確かめる。]
    #   処理: [ 1: 1 チャンク返した後に TimeoutError を出す偽の応答を使う, 2: TimeoutError が伝わることを確かめる, 3: 配置先ディレクトリに .part が残らず、配置先も無いことを確かめる ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_timeout_mid_download_propagates_and_removes_partial(self):
        registry = make_registry(self.payload)
        first_half = self.payload[: len(self.payload) // 2]

        # {
        #   責務: [1 チャンクを返した後に TimeoutError を出す偽の応答。]
        #   フィールド: [ なし ]
        # }
        class TimeoutAfterOneChunk:
            # {
            #   責務: [with 文に入る時、自身を返す。]
            #   処理: [ 1: 自身（self）を返す ]
            #   引数: [ なし ]
            #   戻り値: [自身。]
            # }
            def __enter__(self):
                return self

            # {
            #   責務: [with 文を抜ける時、例外を抑止せず False を返す。]
            #   処理: [ 1: 例外を握りつぶさない ]
            #   引数: [ *exc（例外情報） ]
            #   戻り値: [False。]
            # }
            def __exit__(self, *exc):
                return False

            # {
            #   責務: [1 回目は先頭のバイト列を返し、2 回目以降は TimeoutError を出す。]
            #   処理: [ 1: 初回なら先頭半分のバイト列を返す, 2: 以降は TimeoutError を送出する ]
            #   引数: [size（読み取り上限）]
            #   戻り値: [bytes。]
            # }
            def read(self, size=-1):
                """
                責務: 1 回目は先頭のバイト列を返し、2 回目以降は TimeoutError を出す。
                """
                if not getattr(self, "sent", False):
                    self.sent = True
                    return first_half
                raise TimeoutError("timed out")

        with self.assertRaises(TimeoutError):
            hub.fetch_model(
                registry, "demo", self.root, opener=lambda request: TimeoutAfterOneChunk()
            )
        target = self.root / "checkpoints" / "demo.safetensors"
        self.assertEqual(list((self.root / "checkpoints").iterdir()), [])
        self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
