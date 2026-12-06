from __future__ import annotations

import unittest
from pathlib import Path

from comfyui_support_tools.shared.contracts.wildcard_checker_settings import WildcardCheckerSettings
from scripts.backend.wildcard_reference_index import build_reference_index, reference_key


# {
#   責務: [WildcardCheckerSettingsTests: ワイルドカード検査タブ設定と参照照合の純粋関数を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class WildcardCheckerSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_to_preset_keeps_original_keys: 保存キーが従来のプリセットと同じであることを検証する]
    #   処理: [既定値の設定をto_presetへ通し、キー集合を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_keeps_original_keys(self):
        self.assertEqual(set(WildcardCheckerSettings().to_preset()), {"root_dir", "auto_fix"})

    # {
    #   責務: [test_from_preset_coerces_auto_fix_to_bool: auto_fixが真偽値へ変換されることを検証する]
    #   処理: [文字列以外の真値を含むプリセットを読み、auto_fixが真偽値になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_coerces_auto_fix_to_bool(self):
        s = WildcardCheckerSettings.from_preset({"auto_fix": 1}, WildcardCheckerSettings())
        self.assertIs(s.auto_fix, True)

    # {
    #   責務: [test_reference_key_rejects_lora_and_dotdot: 無効な参照名が空のキーになることを検証する]
    #   処理: [LORA_接頭辞と..を含む参照名を渡し、空の組が返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_reference_key_rejects_lora_and_dotdot(self):
        self.assertEqual(reference_key("LORA_x"), ("", ""))
        self.assertEqual(reference_key("a/../b"), ("", ""))

    # {
    #   責務: [test_reference_key_normalizes_separators: 区切り文字の違いを同じ照合キーにすることを検証する]
    #   処理: [バックスラッシュ区切りの参照名を渡し、スラッシュ区切りと同じ正式名になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_reference_key_normalizes_separators(self):
        self.assertEqual(reference_key("Hair\\Color"), ("Hair/Color", "hair/color"))

    # {
    #   責務: [test_build_reference_index_maps_files_and_folders: ファイルと上位フォルダが照合表へ登録されることを検証する]
    #   処理: [ルート配下のパスを与え、拡張子なしの名前とフォルダ名が正式名で登録されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_reference_index_maps_files_and_folders(self):
        root = Path("/w")
        index = build_reference_index(root, [root / "Hair" / "Color.txt"])
        self.assertEqual(index, {"hair/color": "Hair/Color", "hair": "Hair"})


if __name__ == "__main__":
    unittest.main()
