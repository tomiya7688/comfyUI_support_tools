from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.flat_file_copy_settings import FlatFileCopySettings


# {
#   責務: [FlatFileCopySettingsTests: フラットファイルコピー設定のプリセットキー互換を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class FlatFileCopySettingsTests(unittest.TestCase):
    # {
    #   責務: [test_keys_are_unchanged: 保存キーが従来のsave_presetと同じことを検証する]
    #   処理: [to_presetの結果を従来のdictと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_keys_are_unchanged(self):
        settings = FlatFileCopySettings(operation="copy", input_dir="i", output_dir="o")
        self.assertEqual(
            settings.to_preset(), {"operation": "copy", "input_dir": "i", "output_dir": "o"}
        )

    # {
    #   責務: [test_empty_preset_keeps_current: 空のプリセットで現在値が残ることを検証する]
    #   処理: [from_presetに空dictを渡し、currentと同じ値になるか比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_preset_keeps_current(self):
        current = FlatFileCopySettings(operation="copy", input_dir="i", output_dir="o")
        self.assertEqual(FlatFileCopySettings.from_preset({}, current), current)
