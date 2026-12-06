from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.zipper_settings import ZipperSettings
from scripts.backend.zipper_priority import priority_creation_flags


# {
#   責務: [ZipperSettingsTests: 7-Zip圧縮設定のプリセットキー互換と優先度変換を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ZipperSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_keys_are_unchanged: 保存キーが従来のsave_presetと同じことを検証する]
    #   処理: [to_presetの結果を従来のdictと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_keys_are_unchanged(self):
        settings = ZipperSettings(
            input_dir="i",
            output_dir="o",
            seven_zip="z",
            split_size="3G",
            max_cpu_percent=10,
            priority_mode="idle",
        )
        self.assertEqual(
            settings.to_preset(),
            {
                "input_dir": "i",
                "output_dir": "o",
                "seven_zip": "z",
                "split_size": "3G",
                "max_cpu_percent": 10,
                "priority_mode": "idle",
            },
        )

    # {
    #   責務: [test_empty_preset_keeps_current: 空のプリセットで現在値が残ることを検証する]
    #   処理: [from_presetに空dictを渡し、currentと同じ値になるか比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_preset_keeps_current(self):
        current = ZipperSettings(input_dir="i", max_cpu_percent=40)
        self.assertEqual(ZipperSettings.from_preset({}, current), current)

    # {
    #   責務: [test_priority_creation_flags: 優先度指定が従来のcreationflagsへ変換されることを検証する]
    #   処理: [idle, normal, below_normal, 空指定の各値を変換し、期待値と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_priority_creation_flags(self):
        self.assertEqual(priority_creation_flags("idle"), 0x00000040)
        self.assertEqual(priority_creation_flags("IDLE"), 0x00000040)
        self.assertEqual(priority_creation_flags("normal"), 0)
        self.assertEqual(priority_creation_flags("below_normal"), 0x00004000)
        self.assertEqual(priority_creation_flags(""), 0x00004000)
        self.assertEqual(priority_creation_flags(None), 0x00004000)
