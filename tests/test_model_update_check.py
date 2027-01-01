from __future__ import annotations

import unittest

from src.comfyui_support_tools.shared.model_update_check import (
    ModelUpdateStatus,
    judge_model_update,
    parse_model_version,
)


# {
#   責務: [ModelUpdateCheckTests: モデル更新判定と版正規化の振る舞いを検証する]
#   フィールド: []
# }
class ModelUpdateCheckTests(unittest.TestCase):
    # {
    #   責務: [test_newer_remote_version_reports_update_available: 配布元の版が新しい場合に更新ありになることを検証する]
    #   処理: [1: 新しい版の組を順に渡す, 2: UPDATE_AVAILABLEになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_newer_remote_version_reports_update_available(self):
        cases = (
            ("1.0", "1.1"),
            ("1.9", "1.10"),
            ("1.2.3", "2.0"),
            ("v1.0", "v1.0.1"),
            ("1.2", "1.2.1"),
        )
        for local, remote in cases:
            with self.subTest(local=local, remote=remote):
                self.assertIs(
                    judge_model_update(local, remote),
                    ModelUpdateStatus.UPDATE_AVAILABLE,
                )

    # {
    #   責務: [test_same_version_reports_up_to_date: 同一版（末尾0・先頭v・空白を含む）が更新なしになることを検証する]
    #   処理: [1: 同一とみなす版の組を渡す, 2: UP_TO_DATEになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_same_version_reports_up_to_date(self):
        cases = (
            ("1.2", "1.2"),
            ("1.2", "1.2.0"),
            ("v2", "2.0.0"),
            (" 3.1 ", "3.1"),
        )
        for local, remote in cases:
            with self.subTest(local=local, remote=remote):
                self.assertIs(
                    judge_model_update(local, remote),
                    ModelUpdateStatus.UP_TO_DATE,
                )

    # {
    #   責務: [test_local_newer_than_remote_reports_up_to_date: ローカルが新しい場合に更新なしになることを検証する]
    #   処理: [1: ローカルの方が新しい版を渡す, 2: UP_TO_DATEになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_local_newer_than_remote_reports_up_to_date(self):
        self.assertIs(judge_model_update("2.0", "1.9"), ModelUpdateStatus.UP_TO_DATE)

    # {
    #   責務: [test_numeric_segments_are_compared_as_integers: 版の区間を文字列ではなく整数として比較することを検証する]
    #   処理: [1: 1.10と1.9を比較する, 2: 1.10が新しいと判定されることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_numeric_segments_are_compared_as_integers(self):
        # 文字列比較なら "1.9" > "1.10" となるが、整数として比較する
        self.assertIs(judge_model_update("1.10", "1.9"), ModelUpdateStatus.UP_TO_DATE)

    # {
    #   責務: [test_missing_or_unparseable_versions_report_unknown: 未指定や解釈不能な版が判定不能になることを検証する]
    #   処理: [1: 不明値の組を順に渡す, 2: UNKNOWNになることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_missing_or_unparseable_versions_report_unknown(self):
        cases = (
            (None, "1.0"),
            ("1.0", None),
            ("", "1.0"),
            ("1.0", "   "),
            ("latest", "1.0"),
            ("1.0", "1.0-beta"),
            ("1..0", "1.0"),
            ("1.0", "v"),
            ("1.0", "١.٠"),
            (1, "1.0"),
            ("1.0", 1.0),
            ((1, 0), (1, 1)),
        )
        for local, remote in cases:
            with self.subTest(local=local, remote=remote):
                self.assertIs(
                    judge_model_update(local, remote),
                    ModelUpdateStatus.UNKNOWN,
                )

    # {
    #   責務: [test_parse_model_version_normalizes_prefix_and_trailing_zeros: 先頭v・末尾0・空白の正規化を検証する]
    #   処理: [1: 正規化対象の版を渡す, 2: 整数の並びが期待値と一致することを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_parse_model_version_normalizes_prefix_and_trailing_zeros(self):
        self.assertEqual(parse_model_version("v1.2.0"), (1, 2))
        self.assertEqual(parse_model_version("0"), (0,))
        self.assertEqual(parse_model_version("0.0"), (0,))
        self.assertEqual(parse_model_version(" 4.5.6 "), (4, 5, 6))

    # {
    #   責務: [test_parse_model_version_returns_none_for_invalid_input: 解釈不能な入力がNoneになることを検証する]
    #   処理: [1: 不正な値を順に渡す, 2: Noneが返ることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_parse_model_version_returns_none_for_invalid_input(self):
        for value in (None, "", "abc", "1.a", "-1", "1,2", 3):
            with self.subTest(value=value):
                self.assertIsNone(parse_model_version(value))


if __name__ == "__main__":
    unittest.main()
