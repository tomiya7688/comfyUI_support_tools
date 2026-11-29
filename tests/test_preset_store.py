from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.widgets.preset_store import PresetStore


# {
#   責務: [PresetStoreTests: プリセットのschema_version保存・旧形式読込・未対応versionの拒否を検証する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PresetStoreTests(unittest.TestCase):
    # {
    #   責務: [setUp: 一時フォルダをプリセット保存先にしたPresetStoreを作る]
    #   処理: [一時ディレクトリを作り、directoryを差し替える]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = PresetStore("tab")
        self.store.directory = Path(self._tmp.name)

    # {
    #   責務: [tearDown: 一時フォルダを破棄する]
    #   処理: [TemporaryDirectoryを閉じる]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def tearDown(self):
        self._tmp.cleanup()

    # {
    #   責務: [test_save_writes_schema_version: 保存JSONに現行schema_versionが付くことを検証する]
    #   処理: [保存後のファイルをJSONとして読み、先頭キーと値を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_save_writes_schema_version(self):
        path = self.store.save("p1", {"width": 768})
        document = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(document["schema_version"], 1)
        self.assertEqual(document["width"], 768)

    # {
    #   責務: [test_roundtrip_hides_schema_version: 読込結果に schema_version が含まれないことを検証する]
    #   処理: [保存→読込し、値だけが返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_roundtrip_hides_schema_version(self):
        self.store.save("p1", {"width": 768, "prompt": "x"})
        self.assertEqual(self.store.load("p1"), {"width": 768, "prompt": "x"})

    # {
    #   責務: [test_legacy_preset_loads: schema_versionのない旧presetがそのまま読めることを検証する]
    #   処理: [旧形式JSONを直接書き、loadの結果が同じ値になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_legacy_preset_loads(self):
        (self.store.directory / "old.json").write_text(json.dumps({"width": 512}), encoding="utf-8")
        self.assertEqual(self.store.load("old"), {"width": 512})

    # {
    #   責務: [test_rejects_future_version: 現行より新しいschema_versionを拒否することを検証する]
    #   処理: [version 99のJSONを書いてloadがValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   エラー: [AssertionError: 拒否されなかった場合]
    # }
    def test_rejects_future_version(self):
        (self.store.directory / "new.json").write_text(
            json.dumps({"schema_version": 99}), encoding="utf-8"
        )
        with self.assertRaises(ValueError):
            self.store.load("new")

    # {
    #   責務: [test_rejects_invalid_versions: bool・非整数・0・負数・範囲外のschema_versionを拒否することを検証する]
    #   処理: [代表的な不正値を書き、loadがValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   エラー: [AssertionError: 拒否されなかった場合]
    # }
    def test_rejects_invalid_versions(self):
        for bad in (True, 1.0, "1", None, 0, -5, 2):
            with self.subTest(version=bad):
                (self.store.directory / "bad.json").write_text(
                    json.dumps({"schema_version": bad, "width": 1}), encoding="utf-8"
                )
                with self.assertRaises(ValueError):
                    self.store.load("bad")

    # {
    #   責務: [test_rejects_path_escape: 名前によるフォルダ外の読込を拒否または閉じ込めることを検証する]
    #   処理: [フォルダ外のJSONを用意し、名前に../を含めても読めないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   エラー: [AssertionError: フォルダ外の値が読めた場合]
    # }
    def test_rejects_path_escape(self):
        outside = self.store.directory.parent / "outside.json"
        outside.write_text(json.dumps({"width": 9}), encoding="utf-8")
        try:
            with self.assertRaises((ValueError, FileNotFoundError)):
                self.store.load("../outside")
        finally:
            outside.unlink(missing_ok=True)

    # {
    #   責務: [test_rejects_reserved_key: 保存値にschema_versionを含めると拒否することを検証する]
    #   処理: [schema_versionキー付きvaluesでsaveがValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   エラー: [AssertionError: 拒否されなかった場合]
    # }
    def test_rejects_reserved_key(self):
        with self.assertRaises(ValueError):
            self.store.save("p", {"schema_version": 1})


if __name__ == "__main__":
    unittest.main()
