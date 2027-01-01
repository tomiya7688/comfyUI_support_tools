"""外部モデル取得の単体テスト。実際の通信はしない（偽の opener を使う）。"""

import hashlib
import io
import tempfile
import unittest
from pathlib import Path

from scripts.backend import external_model_hub as hub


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


if __name__ == "__main__":
    unittest.main()
