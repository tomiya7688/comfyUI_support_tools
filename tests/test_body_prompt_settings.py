from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.body_prompt_settings import BodyPromptSettings
from scripts.backend.body_prompt_generator import (
    build_body_prompt,
    estimate_cup,
    parse_body_input,
    parse_float,
    parse_int,
)


# {
#   責務: [BodyPromptSettingsTests: 身体プロンプト設定のキー互換と生成の純粋関数を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class BodyPromptSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_to_preset_keeps_original_keys: 保存キーが従来のプリセットと同じであることを検証する]
    #   処理: [既定値の設定をto_presetへ通し、キー集合を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_keeps_original_keys(self):
        self.assertEqual(
            set(BodyPromptSettings().to_preset()),
            {"height", "weight", "bust", "waist", "hips", "cup", "age"},
        )

    # {
    #   責務: [test_defaults_are_empty_strings: 既定値が従来のTk変数の初期値と同じ空文字であることを検証する]
    #   処理: [既定値の設定を作り、全項目が空文字であることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_defaults_are_empty_strings(self):
        self.assertEqual(set(BodyPromptSettings().to_preset().values()), {""})

    # {
    #   責務: [test_from_preset_empty_keeps_current: 空のプリセットでは現在値が残ることを検証する]
    #   処理: [現在値を持つ設定と空dictからfrom_presetし、現在値と一致することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_empty_keeps_current(self):
        current = BodyPromptSettings(height="160", cup="B")
        self.assertEqual(BodyPromptSettings.from_preset({}, current), current)

    # {
    #   責務: [test_from_preset_stringifies_values: 数値で保存されたプリセットも文字列として復元されることを検証する]
    #   処理: [数値を含むdictからfrom_presetし、各項目が文字列になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_stringifies_values(self):
        restored = BodyPromptSettings.from_preset(
            {"age": 16, "height": 160.5}, BodyPromptSettings()
        )
        self.assertEqual(restored.age, "16")
        self.assertEqual(restored.height, "160.5")

    # {
    #   責務: [test_parse_float_accepts_comma_variants: 全角と半角のカンマを小数点として扱うことを検証する]
    #   処理: [カンマ区切りの入力を渡し、小数へ変換されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_float_accepts_comma_variants(self):
        self.assertEqual(parse_float(" 1,5 "), 1.5)
        self.assertEqual(parse_float("1，5"), 1.5)
        self.assertIsNone(parse_float("  "))

    # {
    #   責務: [test_parse_int_truncates_via_float: 年齢の整数変換が従来どおり小数を経由することを検証する]
    #   処理: [小数の文字列を渡し、切り捨てた整数になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_int_truncates_via_float(self):
        self.assertEqual(parse_int("16.9"), 16)
        self.assertIsNone(parse_int(""))

    # {
    #   責務: [test_parse_body_input_normalizes_cup: カップの前後空白と大文字化が行われることを検証する]
    #   処理: [小文字と空白付きのカップを含む設定を変換し、大文字化と空値のNoneを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_body_input_normalizes_cup(self):
        data = parse_body_input(BodyPromptSettings(cup=" d "))
        self.assertEqual(data["cup"], "D")
        self.assertIsNone(parse_body_input(BodyPromptSettings())["cup"])

    # {
    #   責務: [test_estimate_cup_prefers_input_cup: 入力カップがあれば推定より優先されることを検証する]
    #   処理: [入力カップを持つ値dictと推定値を渡し、入力カップが返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_estimate_cup_prefers_input_cup(self):
        data = parse_body_input(BodyPromptSettings(cup="C", bust="90"))
        self.assertEqual(estimate_cup(data, 10.0), "C")

    # {
    #   責務: [test_build_body_prompt_matches_legacy_output: 代表的な入力で従来のプロンプト文字列と一致することを検証する]
    #   処理: [年齢・身体値を入れた設定から生成し、従来の計算結果と同じ文字列になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_body_prompt_matches_legacy_output(self):
        settings = BodyPromptSettings(
            height="160", weight="50", bust="80", waist="60", hips="85", age="16"
        )
        expected = (
            "1girl, (16 years old girl), (teenager), (jk), (high school student girl), "
            "(slim body), (small breasts), (slim waist), (balanced hips), "
            "(feminine proportions), (compact build), "
            "(The girl's age is 16 years old), (The girl's height is 160cm), "
            "(The girl's weight is 50kg), (the girl's Bust size is 80cm), "
            "(B cup breasts), (the girl's Waist size is 60cm), (the girl's Hips size is 85cm)"
        )
        self.assertEqual(build_body_prompt(settings), expected)

    # {
    #   責務: [test_build_body_prompt_empty_input: 入力が空でも従来どおり例外なく生成されることを検証する]
    #   処理: [既定値の設定から生成し、従来の空入力の出力と一致することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_body_prompt_empty_input(self):
        self.assertEqual(
            build_body_prompt(BodyPromptSettings()),
            "1girl, (gigantic breasts), (feminine proportions), (compact build)",
        )
