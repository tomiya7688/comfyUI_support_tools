from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.images_to_webp_settings import ImagesToWebpSettings
from scripts.backend.webp_conversion_options import parse_webp_quality, webp_save_kwargs


# {
#   責務: [ImagesToWebpSettingsTests: 画像WEBP変換タブ設定と品質検証の純粋関数を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class ImagesToWebpSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_to_preset_keeps_original_keys: 保存キーが従来のプリセットと同じであることを検証する]
    #   処理: [既定値の設定をto_presetへ通し、キー集合を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_keeps_original_keys(self):
        self.assertEqual(
            set(ImagesToWebpSettings().to_preset()), {"input_dir", "quality", "lossless"}
        )

    # {
    #   責務: [test_from_preset_empty_keeps_current: 空のプリセットでは現在値が残ることを検証する]
    #   処理: [現在値を持つ設定と空dictからfrom_presetし、現在値と一致することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_empty_keeps_current(self):
        current = ImagesToWebpSettings(input_dir="d", quality="75", lossless=True)
        self.assertEqual(ImagesToWebpSettings.from_preset({}, current), current)

    # {
    #   責務: [test_from_preset_stringifies_quality: 数値の品質が文字列へ変換されることを検証する]
    #   処理: [数値の品質を持つプリセットを読み、文字列の品質になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_stringifies_quality(self):
        s = ImagesToWebpSettings.from_preset({"quality": 80}, ImagesToWebpSettings())
        self.assertEqual(s.quality, "80")

    # {
    #   責務: [test_parse_webp_quality_accepts_range: 1-100の整数を受け付けることを検証する]
    #   処理: [空白付きの境界値を渡し、整数に変換されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_webp_quality_accepts_range(self):
        self.assertEqual(parse_webp_quality(" 1 "), 1)
        self.assertEqual(parse_webp_quality("100"), 100)

    # {
    #   責務: [test_parse_webp_quality_rejects_out_of_range: 範囲外と非整数をValueErrorにすることを検証する]
    #   処理: [0、101、非数値を順に渡し、いずれもValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_webp_quality_rejects_out_of_range(self):
        for value in ("0", "101", "abc"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_webp_quality(value)

    # {
    #   責務: [test_save_kwargs_switches_on_lossless: ロスレス指定で保存オプションが切り替わることを検証する]
    #   処理: [ロスレスと通常の両方でwebp_save_kwargsを呼び、期待するキーワード引数になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_save_kwargs_switches_on_lossless(self):
        self.assertEqual(webp_save_kwargs(True, "90"), {"lossless": True, "method": 6})
        self.assertEqual(webp_save_kwargs(False, "90"), {"quality": 90, "method": 6})


if __name__ == "__main__":
    unittest.main()
