"""外部モデル取得基盤（SHA-256照合・一時ファイル経由の配置）の検証。"""

import hashlib
import tempfile
import unittest
from pathlib import Path

from scripts.backend.model_acquisition import (
    ModelAcquisitionEntry,
    ModelAcquisitionError,
    acquire_model_file,
    compute_sha256,
)

PAYLOAD = b"fake-model-weights"
PAYLOAD_SHA256 = hashlib.sha256(PAYLOAD).hexdigest()


# {
#   責務: [_make_entry: テスト用の正しい登録項目を生成する]
#   処理: [固定の取得元と版を使い、指定されたSHA-256とファイル名で登録項目を組み立てる]
#   引数: [sha256: 期待するSHA-256, file_name: 配置ファイル名]
#   戻り値: [ModelAcquisitionEntry: テスト用の登録項目]
# }
def _make_entry(
    sha256: str = PAYLOAD_SHA256, file_name: str = "fake.safetensors"
) -> ModelAcquisitionEntry:
    return ModelAcquisitionEntry(
        entry_id="fake-model",
        source_url="https://example.invalid/fake.safetensors",
        revision="0123456789abcdef",
        file_name=file_name,
        sha256=sha256,
        file_format="safetensors",
        slot="checkpoint",
        license_name="CreativeML Open RAIL-M",
        commercial_use=True,
    )


# {
#   責務: [_fake_fetch_writing: 指定内容を書き込み、呼び出されたURLを記録する取得fakeを作る]
#   処理: [呼び出しURLを記録するリストを作り、受け取ったURLの記録と内容の書き込みを行う関数を返す]
#   引数: [content: 一時ファイルへ書き込む内容]
#   戻り値: [fetch: 取得処理と同じ形の関数（呼び出し履歴をcallsに持つ）]
# }
def _fake_fetch_writing(content: bytes):
    calls = []

    # {
    #   責務: [fetch: 取得fakeとして、URLを記録し一時ファイルへ内容を書き込む]
    #   処理: [URLを記録し、出力先へ指定内容を書き込む]
    #   引数: [url: 取得元URL, output_path: 一時ファイルのパス]
    #   戻り値: [None]
    # }
    def fetch(url: str, output_path: Path) -> None:
        calls.append(url)
        output_path.write_bytes(content)

    fetch.calls = calls
    return fetch


# {
#   責務: [ModelAcquisitionTests: モデル取得基盤の配置・照合・失敗時の後始末を検証するテスト群]
#   フィールド: []
# }
class ModelAcquisitionTests(unittest.TestCase):
    # {
    #   責務: [test_places_file_when_sha256_matches: SHA-256が一致した取得結果だけを配置することを検証する]
    #   処理: [一致する内容を返すfakeで取得し、配置先のファイルと内容を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_places_file_when_sha256_matches(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination_dir = Path(temporary_directory) / "checkpoints"
            fetch = _fake_fetch_writing(PAYLOAD)

            placed = acquire_model_file(_make_entry(), destination_dir, fetch)

            self.assertEqual(placed, destination_dir / "fake.safetensors")
            self.assertEqual(placed.read_bytes(), PAYLOAD)
            self.assertEqual(fetch.calls, ["https://example.invalid/fake.safetensors"])
            self.assertEqual(compute_sha256(placed), PAYLOAD_SHA256)

    # {
    #   責務: [test_rejects_mismatch_and_leaves_no_file: SHA-256不一致を失敗にし、配置も一時ファイルも残さないことを検証する]
    #   処理: [別内容を返すfakeで取得し、ModelAcquisitionErrorと配置先・一時ファイルの不在を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_mismatch_and_leaves_no_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination_dir = Path(temporary_directory) / "checkpoints"
            fetch = _fake_fetch_writing(b"tampered-bytes")

            with self.assertRaises(ModelAcquisitionError) as context:
                acquire_model_file(_make_entry(), destination_dir, fetch)

            self.assertIn("SHA-256が一致しません", str(context.exception))
            self.assertFalse((destination_dir / "fake.safetensors").exists())
            self.assertEqual(list(destination_dir.iterdir()), [])

    # {
    #   責務: [test_fetch_failure_removes_temporary_file: 取得処理が失敗した時に一時ファイルを削除することを検証する]
    #   処理: [途中で例外を送出するfakeを使い、例外の伝播と一時ファイルの削除を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_fetch_failure_removes_temporary_file(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination_dir = Path(temporary_directory) / "checkpoints"

            # {
            #   責務: [failing_fetch: 一時ファイルを書いた後に例外を送出する取得fakeを表す]
            #   処理: [部分的な内容を書き込み、ConnectionErrorを送出する]
            #   引数: [url: 取得元URL, output_path: 一時ファイルのパス]
            #   戻り値: [None: 例外を送出するため返らない]
            # }
            def failing_fetch(url: str, output_path: Path) -> None:
                output_path.write_bytes(b"partial")
                raise ConnectionError("network down")

            with self.assertRaises(ConnectionError):
                acquire_model_file(_make_entry(), destination_dir, failing_fetch)

            self.assertEqual(list(destination_dir.iterdir()), [])

    # {
    #   責務: [test_skips_fetch_when_existing_file_matches: 配置済みで一致するファイルがあれば取得を省くことを検証する]
    #   処理: [一致する内容を先に配置し、取得処理が呼ばれないことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_skips_fetch_when_existing_file_matches(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination_dir = Path(temporary_directory)
            (destination_dir / "fake.safetensors").write_bytes(PAYLOAD)
            fetch = _fake_fetch_writing(b"should-not-be-used")

            placed = acquire_model_file(_make_entry(), destination_dir, fetch)

            self.assertEqual(placed.read_bytes(), PAYLOAD)
            self.assertEqual(fetch.calls, [])

    # {
    #   責務: [test_rejects_invalid_registry_entries: 登録簿の不正な項目を生成時に拒否することを検証する]
    #   処理: [SHA-256の形式違反、http取得元、パス区切りを含むファイル名をそれぞれ与え、ValueErrorを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_invalid_registry_entries(self):
        with self.assertRaises(ValueError):
            _make_entry(sha256="ABC")
        with self.assertRaises(ValueError):
            _make_entry(file_name="../escape.safetensors")
        with self.assertRaises(ValueError):
            ModelAcquisitionEntry(
                entry_id="fake-model",
                source_url="http://example.invalid/fake.safetensors",
                revision="v1",
                file_name="fake.safetensors",
                sha256=PAYLOAD_SHA256,
                file_format="safetensors",
                slot="checkpoint",
                license_name="MIT",
                commercial_use=True,
            )


if __name__ == "__main__":
    unittest.main()
