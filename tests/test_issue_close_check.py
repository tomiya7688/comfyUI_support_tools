"""issue_close_check の判定規則を、本文の文字列だけで検証する。"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "completion"))

from issue_close_check import (  # noqa: E402
    VERDICT_BLOCKED,
    VERDICT_OK,
    VERDICT_PARTIAL,
    judge_body,
    main,
    parse_checkboxes,
    render_verdict,
)


# {
#   責務: [IssueCloseCheckTests: Issueを閉じてよいかの判定規則を検証する]
#   フィールド: [なし: 各testで本文文字列を作る]
# }
class IssueCloseCheckTests(unittest.TestCase):
    # {
    #   責務: [test_all_checked_is_close_ok: 全件チェック済みならCLOSE_OKになることを検証する]
    #   処理: [1: 全件 [x] の本文を判定する, 2: CLOSE_OKと件数を確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_all_checked_is_close_ok(self) -> None:
        body = "- [x] 実装する\n- [X] テストする\n"
        result = judge_body(body)
        self.assertEqual(result.verdict, VERDICT_OK)
        self.assertEqual((result.total, result.checked, result.unchecked), (2, 2, 0))
        self.assertEqual(result.unmet, ())

    # {
    #   責務: [test_untagged_unchecked_is_close_blocked: 理由タグの無い未チェックがあればCLOSE_BLOCKEDになることを検証する]
    #   処理: [1: 未チェックを含む本文を判定する, 2: CLOSE_BLOCKEDと未達の件数を確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_untagged_unchecked_is_close_blocked(self) -> None:
        body = "- [x] 済み\n- [ ] まだ\n- [ ] 理由なし [blocked:GPU]\n"
        result = judge_body(body)
        self.assertEqual(result.verdict, VERDICT_BLOCKED)
        self.assertEqual((result.unchecked, result.tagged), (2, 1))

    # {
    #   責務: [test_only_tagged_unchecked_is_partial: 理由タグ付きの未達だけならPARTIALになることを検証する]
    #   処理: [1: 3種の理由タグ付き未チェックを判定する, 2: PARTIALと理由付き件数を確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_only_tagged_unchecked_is_partial(self) -> None:
        body = (
            "- [x] 実装\n"
            "- [ ] 学習 [blocked:GPU]\n"
            "- [ ] 実機確認 [blocked:REAL_ENV]\n"
            "- [ ] 方針 [blocked:DECISION]\n"
        )
        result = judge_body(body)
        self.assertEqual(result.verdict, VERDICT_PARTIAL)
        self.assertEqual(
            (result.total, result.checked, result.unchecked, result.tagged), (4, 1, 3, 3)
        )
        self.assertEqual(len(result.unmet), 3)

    # {
    #   責務: [test_no_checkbox_is_close_blocked: チェックボックスが1件も無い本文は判定不能になることを検証する]
    #   処理: [1: チェックボックスの無い本文を判定する, 2: CLOSE_BLOCKEDと件数0を確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_no_checkbox_is_close_blocked(self) -> None:
        result = judge_body("## 背景\n本文だけで受け入れ条件が無い。\n")
        self.assertEqual(result.verdict, VERDICT_BLOCKED)
        self.assertEqual(result.total, 0)

    # {
    #   責務: [test_unknown_tag_is_not_a_reason: 未定義の理由タグは理由として扱わないことを検証する]
    #   処理: [1: 未定義タグ付きの未チェックを判定する, 2: タグ無しとしてCLOSE_BLOCKEDになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_unknown_tag_is_not_a_reason(self) -> None:
        result = judge_body("- [ ] 何か [blocked:OTHER]\n")
        self.assertEqual(result.verdict, VERDICT_BLOCKED)
        self.assertIsNone(result.unmet[0].reason)

    # {
    #   責務: [test_checked_line_with_tag_is_ignored: チェック済みの行に付いたタグは未達として数えないことを検証する]
    #   処理: [1: チェック済みかつタグ付きの行を判定する, 2: CLOSE_OKになり未達が0件であることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_checked_line_with_tag_is_ignored(self) -> None:
        result = judge_body("- [x] 完了 [blocked:GPU]\n")
        self.assertEqual(result.verdict, VERDICT_OK)
        self.assertEqual(result.tagged, 0)

    # {
    #   責務: [test_parse_checkboxes_reads_indented_lines: インデントされたチェックボックスも読めることを検証する]
    #   処理: [1: 字下げ付きの行と通常の行を解析する, 2: チェック状態と本文と理由を確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_parse_checkboxes_reads_indented_lines(self) -> None:
        lines = parse_checkboxes("  - [ ] 字下げ [blocked:DECISION]\n普通の文\n")
        self.assertEqual(len(lines), 1)
        self.assertFalse(lines[0].checked)
        self.assertEqual(lines[0].text, "字下げ [blocked:DECISION]")
        self.assertEqual(lines[0].reason, "DECISION")

    # {
    #   責務: [test_render_verdict_lists_unmet_lines: 表示に件数・判定行・未達の一覧が含まれることを検証する]
    #   処理: [1: PARTIAL の判定結果を表示用文字列にする, 2: 件数・判定・理由タグの各行を確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_render_verdict_lists_unmet_lines(self) -> None:
        text = render_verdict(judge_body("- [x] a\n- [ ] b [blocked:GPU]\n"))
        self.assertIn("件数: 全件=2 チェック済み=1 未チェック=1 理由タグ付き=1", text)
        self.assertIn("判定: PARTIAL", text)
        self.assertIn("[blocked:GPU] b", text)

    # {
    #   責務: [test_main_exit_codes_follow_verdict: 本文ファイルを使ったCLIの終了コードが判定に一致することを検証する]
    #   処理: [1: 3種の本文をリポジトリ内の一時ディレクトリに書く, 2: main を呼び終了コード0,2,1を確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_main_exit_codes_follow_verdict(self) -> None:
        cases = {
            "- [x] 完了\n": 0,
            "- [ ] 学習 [blocked:GPU]\n": 2,
            "- [ ] 未達\n": 1,
        }
        base = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            for index, (body, expected) in enumerate(cases.items()):
                path = Path(tmp) / f"body_{index}.md"
                path.write_text(body, encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    code = main(["1", "--body-file", str(path)])
                self.assertEqual(code, expected, body)


if __name__ == "__main__":
    unittest.main()
