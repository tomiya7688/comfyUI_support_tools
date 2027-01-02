from __future__ import annotations

import unittest

from scripts.backend.brace_balance_checker import find_brace_error
from scripts.backend.duplicate_line_remover import remove_duplicate_lines


# {
#   責務: [TextToolBackendTests: 重複行削除と波括弧チェックの純粋関数を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class TextToolBackendTests(unittest.TestCase):
    # {
    #   責務: [test_keeps_first_occurrence_in_order: 初出順を保って重複を消すことを検証する]
    #   処理: [重複を含む行列を渡し、初出だけが順に残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_keeps_first_occurrence_in_order(self):
        self.assertEqual(
            remove_duplicate_lines(["b\n", "a\n", "b\n", "c\n", "a\n"]), ["b\n", "a\n", "c\n"]
        )

    # {
    #   責務: [test_newline_is_not_part_of_line: 改行の有無が同じ行として扱われることを検証する]
    #   処理: ["a"と"a\n"を渡し、初出だけ残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_newline_is_not_part_of_line(self):
        self.assertEqual(remove_duplicate_lines(["a", "a\n"]), ["a"])

    # {
    #   責務: [test_balanced_returns_none: 釣り合った括弧はエラーなしになることを検証する]
    #   処理: [{}を含む行を渡し、Noneが返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_balanced_returns_none(self):
        self.assertIsNone(find_brace_error("x.txt", ["{a}\n", "{{b}}\n"]))

    # {
    #   責務: [test_too_many_closing_reports_line: 閉じ過ぎを行番号付きで報告することを検証する]
    #   処理: [2行目で閉じ過ぎになる入力を渡し、行番号2のメッセージを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_too_many_closing_reports_line(self):
        self.assertEqual(
            find_brace_error("x.txt", ["{}\n", "}\n"]),
            "[ERROR] Too many closing braces in x.txt at line 2",
        )

    # {
    #   責務: [test_unbalanced_reports_balance: 閉じ不足を残数付きで報告することを検証する]
    #   処理: [開き過ぎの入力を渡し、残数1のメッセージを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unbalanced_reports_balance(self):
        self.assertEqual(
            find_brace_error("x.txt", ["{\n"]),
            "[ERROR] Unbalanced braces in x.txt: final balance = 1",
        )


if __name__ == "__main__":
    unittest.main()
