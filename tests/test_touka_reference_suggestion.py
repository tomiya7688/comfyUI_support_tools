from __future__ import annotations

import json
import unittest

from scripts.backend.touka_reference_suggestion import (
    build_analysis_command,
    format_suggestion_details,
    parse_reference_suggestion,
)


# {
#   責務: [ToukaReferenceSuggestionTests: 参考画像解析の提案の組立と読取を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ToukaReferenceSuggestionTests(unittest.TestCase):
    # {
    #   責務: [test_build_analysis_command_adds_denoise_flag: ノイズ除去が有効な時だけフラグを付けることを検証する]
    #   処理: [無効と有効の2通りでコマンドを組み、末尾の並びを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_build_analysis_command_adds_denoise_flag(self):
        self.assertEqual(
            build_analysis_command("t", "/ref", False),
            ["t", "--analyze-reference", "--reference-dir", "/ref"],
        )
        self.assertEqual(build_analysis_command("t", "/ref", True)[-1], "--denoise-reference")

    # {
    #   責務: [test_parse_maps_preset_to_label_and_defaults: 内部名を表示名へ戻し、省略項目を既定値にすることを検証する]
    #   処理: [最小限のJSONを読み、表示名・画像数・既定の共通候補数を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_maps_preset_to_label_and_defaults(self):
        suggestion = parse_reference_suggestion(json.dumps({"preset": "bra", "image_count": 3}))
        self.assertEqual(suggestion.label, "ブラジャー")
        self.assertEqual(suggestion.image_count, 3)
        self.assertEqual(suggestion.common_count, 3)
        self.assertEqual(suggestion.outlier_count, 0)

    # {
    #   責務: [test_parse_rejects_bad_input: 不正な提案をValueErrorにすることを検証する]
    #   処理: [不正JSON、必須項目の欠落、未知のプリセット、内訳の型違いを読ませる]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_rejects_bad_input(self):
        cases = [
            "not json",
            json.dumps({"image_count": 1}),
            json.dumps({"preset": "unknown", "image_count": 1}),
            json.dumps({"preset": "bra", "image_count": 1, "distribution": []}),
        ]
        for text in cases:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_reference_suggestion(text)

    # {
    #   責務: [test_format_details_handles_empty: 空の内訳を有効な形状なしとして表示することを検証する]
    #   処理: [空dictと要素ありのdictを渡し、表示文字列を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_format_details_handles_empty(self):
        self.assertEqual(format_suggestion_details({}), "有効な形状なし")
        self.assertEqual(format_suggestion_details({"a": 1, "b": 2}), "a: 1, b: 2")


if __name__ == "__main__":
    unittest.main()
