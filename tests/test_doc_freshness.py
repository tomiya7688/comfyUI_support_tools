"""Tests for the pure documentation freshness check."""

import unittest

from tools.docs import doc_freshness


# {
#   責務: [DocFreshnessTests: 生成ドキュメントの鮮度判定が文字列だけで正しく差分を返すことを検証する]
#   フィールド: []
#   処理: [一致・変更・追加・削除・改行のみの差分と一括判定を文字列入力で確認する]
# }
class DocFreshnessTests(unittest.TestCase):
    # {
    #   責務: [test_identical_text_is_fresh: 本文が完全一致なら最新と判定される]
    #   処理: [1: 同一の本文を用意する, 2: check_freshnessを呼ぶ, 3: 最新判定と差分0件を検証する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_identical_text_is_fresh(self):
        result = doc_freshness.check_freshness("doc.mmd", "a\nb\n", "a\nb\n")

        self.assertTrue(result.is_fresh)
        self.assertEqual(result.differences, ())
        self.assertIn("最新", result.summary)

    # {
    #   責務: [test_changed_line_reports_actual_line_number: 1行の変更が生成物側の行番号で報告される]
    #   処理: [1: 2行目だけ異なる本文を用意する, 2: check_freshnessを呼ぶ, 3: 変更種別と行番号2を検証する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_changed_line_reports_actual_line_number(self):
        result = doc_freshness.check_freshness("doc.mmd", "a\nX\nc\n", "a\nY\nc\n")

        self.assertFalse(result.is_fresh)
        self.assertEqual(len(result.differences), 1)
        difference = result.differences[0]
        self.assertEqual(difference.kind, "変更")
        self.assertEqual(difference.actual_line, 2)
        self.assertEqual(difference.actual_lines, ("X",))
        self.assertEqual(difference.expected_lines, ("Y",))
        self.assertIn("2行目", result.summary)

    # {
    #   責務: [test_added_and_removed_lines_are_classified: 行の追加と削除が種別付きで報告される]
    #   処理: [1: 生成物に行を足し期待本文から行を消した組を用意する, 2: compare_textを呼ぶ, 3: 追加と削除の2件と行番号を検証する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_added_and_removed_lines_are_classified(self):
        differences = doc_freshness.compare_text("a\nb\nc\n", "a\nc\nd\n")

        kinds = [difference.kind for difference in differences]
        self.assertEqual(kinds, ["削除", "追加"])
        self.assertEqual(differences[0].actual_line, 2)
        self.assertEqual(differences[0].actual_lines, ("b",))
        self.assertEqual(differences[1].actual_line, 4)
        self.assertEqual(differences[1].expected_lines, ("d",))

    # {
    #   責務: [test_line_ending_only_difference_is_reported: 改行の有無だけの違いを鮮度不一致として扱う]
    #   処理: [1: 末尾改行の有無だけ異なる本文を用意する, 2: check_freshnessを呼ぶ, 3: 不一致と行末差分の種別を検証する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_line_ending_only_difference_is_reported(self):
        result = doc_freshness.check_freshness("doc.mmd", "a\nb", "a\nb\n")

        self.assertFalse(result.is_fresh)
        self.assertEqual(result.differences[0].kind, "行末")
        self.assertEqual(result.differences[0].actual_line, 2)

    # {
    #   責務: [test_batch_keeps_input_order: 一括判定が入力順に各生成物の結果を返す]
    #   処理: [1: 最新と古いの2組を用意する, 2: check_freshness_batchを呼ぶ, 3: 名前と判定の順序を検証する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_batch_keeps_input_order(self):
        results = doc_freshness.check_freshness_batch(
            [
                ("first.mmd", "same\n", "same\n"),
                ("second.mmd", "old\n", "new\n"),
            ]
        )

        self.assertEqual([result.name for result in results], ["first.mmd", "second.mmd"])
        self.assertEqual([result.is_fresh for result in results], [True, False])

    # {
    #   責務: [test_empty_batch_returns_empty_list: 組が無い場合は空の結果を返す]
    #   処理: [1: 空の入力を渡す, 2: check_freshness_batchを呼ぶ, 3: 空listを検証する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_empty_batch_returns_empty_list(self):
        self.assertEqual(doc_freshness.check_freshness_batch([]), [])

    # {
    #   責務: [test_parse_pair_arguments_preserves_order: CLIのペア引数がPathの組へ順序を保って変換される]
    #   処理: [1: 2組の文字列ペアを用意する, 2: parse_pair_argumentsを呼ぶ, 3: 変換結果の順序を検証する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_parse_pair_arguments_preserves_order(self):
        pairs = doc_freshness.parse_pair_arguments([["a.mmd", "exp_a.mmd"], ["b.mmd", "exp_b.mmd"]])

        self.assertEqual(
            [(str(actual), str(expected)) for actual, expected in pairs],
            [("a.mmd", "exp_a.mmd"), ("b.mmd", "exp_b.mmd")],
        )


if __name__ == "__main__":
    unittest.main()
