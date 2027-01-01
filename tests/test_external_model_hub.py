"""外部モデル取得の単体テスト。実際の通信はしない（偽の opener を使う）。"""

import hashlib
import io
import tempfile
import unittest
from pathlib import Path

from scripts.backend import external_model_hub as hub


class FakeResponse(io.BytesIO):
    """
    責務: urlopen の戻り値の代わりに、バイト列を読ませる偽の応答。
    """

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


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


class ExternalModelHubTest(unittest.TestCase):
    """
    責務: 取得、検証、状態確認、トークンの扱いを確かめる。
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.payload = b"weights" * 1000

    def tearDown(self):
        self.tmp.cleanup()

    def test_fetch_places_verified_file_and_reports_status(self):
        registry = make_registry(self.payload)
        placed = hub.fetch_model(registry, "demo", self.root, opener=lambda request: FakeResponse(self.payload))
        self.assertEqual(len(placed), 1)
        self.assertEqual(hub.model_status(registry, "demo", self.root), "fetched")
        self.assertEqual(hub.model_status(registry, "demo", self.root, verify_hash=True), "fetched")

    def test_hash_mismatch_is_rejected_and_partial_is_removed(self):
        registry = make_registry(self.payload)
        tampered = b"X" * len(self.payload)
        with self.assertRaises(hub.ModelIntegrityError):
            hub.fetch_model(registry, "demo", self.root, opener=lambda request: FakeResponse(tampered))
        target = self.root / "checkpoints" / "demo.safetensors"
        self.assertFalse(target.exists())
        self.assertFalse(target.with_name(target.name + ".part").exists())
        self.assertEqual(hub.model_status(registry, "demo", self.root), "not_fetched")

    def test_corrupt_file_is_detected_by_hash_check(self):
        registry = make_registry(self.payload)
        hub.fetch_model(registry, "demo", self.root, opener=lambda request: FakeResponse(self.payload))
        target = self.root / "checkpoints" / "demo.safetensors"
        target.write_bytes(b"Y" * len(self.payload))
        self.assertEqual(hub.model_status(registry, "demo", self.root), "fetched")
        self.assertEqual(hub.model_status(registry, "demo", self.root, verify_hash=True), "corrupt")

    def test_unpinned_revision_is_refused(self):
        registry = make_registry(self.payload, revision="")
        with self.assertRaises(ValueError):
            hub.fetch_model(registry, "demo", self.root, opener=lambda request: FakeResponse(self.payload))

    def test_token_is_sent_only_in_header_not_in_url(self):
        registry = make_registry(self.payload)
        seen = {}

        def opener(request):
            seen["url"] = request.full_url
            seen["auth"] = request.get_header("Authorization")
            return FakeResponse(self.payload)

        hub.fetch_model(registry, "demo", self.root, opener=opener, token="secret-token")
        self.assertEqual(seen["auth"], "Bearer secret-token")
        self.assertNotIn("secret-token", seen["url"])

    def test_unknown_id_and_unsafe_path_are_rejected(self):
        registry = make_registry(self.payload)
        with self.assertRaises(hub.ModelNotRegisteredError):
            hub.find_model(registry, "missing")
        registry["models"][0]["files"][0]["path"] = "../escape.safetensors"
        with self.assertRaises(ValueError):
            hub.fetch_model(registry, "demo", self.root, opener=lambda request: FakeResponse(self.payload))


if __name__ == "__main__":
    unittest.main()
