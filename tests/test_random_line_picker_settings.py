from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.random_line_picker_settings import (
    RandomLinePickerSettings,
)
from scripts.backend.random_line_picker_text import expand_choices, parse_loops, resolve_root_dir


# {
#   責務: [RandomLinePickerSettingsTests: ランダム行抽出の設定契約と純粋関数を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class RandomLinePickerSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_defaults_match_legacy_tk_defaults: 既定値が従来のTk初期値と一致することを検証する]
    #   処理: [既定構築した値のloops, auto_root_dir, show_each_lineを従来値と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_defaults_match_legacy_tk_defaults(self):
        settings = RandomLinePickerSettings()
        self.assertEqual(settings.loops, "100000")
        self.assertTrue(settings.auto_root_dir)
        self.assertTrue(settings.show_each_line)

    # {
    #   責務: [test_preset_keys_are_unchanged: 保存キーが従来のsave_presetと同じことを検証する]
    #   処理: [to_presetの結果キーを従来の6キーと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preset_keys_are_unchanged(self):
        preset = RandomLinePickerSettings().to_preset()
        self.assertEqual(
            set(preset),
            {"input_file", "output_file", "loops", "root_dir", "auto_root_dir", "show_each_line"},
        )

    # {
    #   責務: [test_round_trip_keeps_values: 保存した値を読み直しても同じになることを検証する]
    #   処理: [任意値をto_presetしてfrom_presetし、元の値と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_round_trip_keeps_values(self):
        original = RandomLinePickerSettings(
            input_file="a.txt",
            output_file="out",
            loops="5",
            root_dir="r",
            auto_root_dir=False,
            show_each_line=False,
        )
        restored = RandomLinePickerSettings.from_preset(
            original.to_preset(), RandomLinePickerSettings()
        )
        self.assertEqual(restored, original)

    # {
    #   責務: [test_missing_keys_use_current_values: 欠損キーで現在値を使うことを検証する]
    #   処理: [空のプリセットから現在値を受け継ぐことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_missing_keys_use_current_values(self):
        current = RandomLinePickerSettings(
            input_file="cur.txt", loops="7", root_dir="cur", auto_root_dir=False
        )
        restored = RandomLinePickerSettings.from_preset({}, current)
        self.assertEqual(restored, current)

    # {
    #   責務: [test_loops_and_flags_are_coerced: loopsの文字列化と真偽値の変換を検証する]
    #   処理: [数値のloopsと文字列のチェック値を読み、型が揃うことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loops_and_flags_are_coerced(self):
        restored = RandomLinePickerSettings.from_preset(
            {"loops": 12, "auto_root_dir": 0, "show_each_line": 1}, RandomLinePickerSettings()
        )
        self.assertEqual(restored.loops, "12")
        self.assertFalse(restored.auto_root_dir)
        self.assertTrue(restored.show_each_line)

    # {
    #   責務: [test_parse_loops_accepts_positive_integers: 正の整数を受け付けることを検証する]
    #   処理: [前後に空白がある値を変換し、整数になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_loops_accepts_positive_integers(self):
        self.assertEqual(parse_loops(" 25 "), 25)

    # {
    #   責務: [test_parse_loops_rejects_invalid_values: 不正な生成回数を拒否することを検証する]
    #   処理: [空文字、文字列、0、負数でValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_loops_rejects_invalid_values(self):
        for text in ("", "abc", "0", "-3"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_loops(text)

    # {
    #   責務: [test_expand_choices_uses_chooser: 選択関数で波括弧を展開することを検証する]
    #   処理: [先頭の選択肢を返す関数で展開し、入れ子も処理されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_expand_choices_uses_chooser(self):
        # {
        #   責務: [first: 選択肢の先頭を返す選択関数]
        #   処理: [options[0]を返す]
        #   引数: [options: 選択肢のlist]
        #   戻り値: [str: 先頭の選択肢]
        # }
        def first(options):
            return options[0]

        self.assertEqual(expand_choices("a {x | y} b", first), "a x b")
        self.assertEqual(expand_choices("{ {p|q} }", first), "p")

    # {
    #   責務: [test_expand_choices_without_braces_is_unchanged: 波括弧がない文字列は変えないことを検証する]
    #   処理: [波括弧のない文字列を渡し、同じ文字列が返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_expand_choices_without_braces_is_unchanged(self):
        self.assertEqual(expand_choices("plain text"), "plain text")

    # {
    #   責務: [test_resolve_root_dir_modes: 自動と手動それぞれの基準フォルダを検証する]
    #   処理: [自動では入力のフォルダ、手動では空白除去した指定値、手動の空では入力のフォルダを返す]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_resolve_root_dir_modes(self):
        self.assertEqual(resolve_root_dir("/w/a/x.txt", True, "/other"), "/w/a")
        self.assertEqual(resolve_root_dir("/w/a/x.txt", False, "  /custom  "), "/custom")
        self.assertEqual(resolve_root_dir("/w/a/x.txt", False, "  "), "/w/a")


if __name__ == "__main__":
    unittest.main()
