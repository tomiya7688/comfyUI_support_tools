from __future__ import annotations

import unittest

from scripts.backend.touka_ranking import (
    parse_ranking_rows,
    ranking_file_name,
    ranking_row_values,
)


# {
#   責務: [ToukaRankingTests: 東華のランキングJSONの読取と表の行変換を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ToukaRankingTests(unittest.TestCase):
    # {
    #   責務: [test_file_name_depends_on_profile: プロファイルで読むJSON名が変わることを検証する]
    #   処理: [allとそれ以外のプロファイルでファイル名を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_file_name_depends_on_profile(self):
        self.assertEqual(ranking_file_name("all"), "candidate_ranking.json")
        self.assertEqual(ranking_file_name("balanced"), "candidate_scores.json")

    # {
    #   責務: [test_parse_rejects_non_list: ランキングがlistでない場合に拒否することを検証する]
    #   処理: [dictのJSONを読ませ、ValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_rejects_non_list(self):
        with self.assertRaises(ValueError):
            parse_ranking_rows('{"a": 1}')
        self.assertEqual(parse_ranking_rows("[]"), [])

    # {
    #   責務: [test_row_values_use_defaults: 欠けた項目に既定値を使い、数値を書式化することを検証する]
    #   処理: [空の行データから列値を作り、既定のプロファイルと0の書式を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_row_values_use_defaults(self):
        self.assertEqual(
            ranking_row_values(2, {}, "balanced"),
            (2, "balanced", "0.00", "0.000", "0.00", "", ""),
        )


if __name__ == "__main__":
    unittest.main()
