from __future__ import annotations

import unittest

from src.comfyui_support_tools.shared.lora_composition import (
    WARNING_PAIR_INTERFERENCE,
    WARNING_TOTAL_LOAD_EXCEEDED,
    WARNING_TOTAL_WEIGHT_EXCEEDED,
    LoraEntry,
    assess_lora_composition,
)


# {
#   責務: [LoraCompositionTests: 複数LoRA合成の干渉解析の単体テストをまとめる]
#   フィールド: []
#   処理: [
#     1: 空入力・上限内の入力で警告が出ないことを確認する
#     2: 合計重み・合計影響の上限超過を確認する
#     3: 組み合わせの干渉と0重みの除外を確認する
#     4: 同じ入力で同じ結果になることを確認する
#     5: 範囲外・不正な入力が拒否されることを確認する
#   ]
# }
class LoraCompositionTests(unittest.TestCase):
    # {
    #   責務: [test_empty_input_has_no_warnings: 空入力は合計0で警告なしになることを確認する]
    #   処理: [
    #     1: 空の入力で解析する
    #     2: 合計と警告が空であることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_input_has_no_warnings(self):
        report = assess_lora_composition([])

        self.assertEqual(report.total_abs_weight, 0.0)
        self.assertEqual(report.total_load, 0.0)
        self.assertEqual(report.warnings, ())
        self.assertFalse(report.has_warnings)

    # {
    #   責務: [test_total_weight_over_limit_warns: 適用強度の合計が上限を超えると警告することを確認する]
    #   処理: [
    #     1: 合計2.5（上限2.0）の入力で解析する
    #     2: total_weight_exceeded の警告が入力順の名前で1件出ることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_total_weight_over_limit_warns(self):
        report = assess_lora_composition(
            [LoraEntry("a", 1.0, 0.1), LoraEntry("b", -1.5, 0.1)],
        )

        self.assertAlmostEqual(report.total_abs_weight, 2.5)
        codes = [warning.code for warning in report.warnings]
        self.assertIn(WARNING_TOTAL_WEIGHT_EXCEEDED, codes)
        weight_warning = report.warnings[codes.index(WARNING_TOTAL_WEIGHT_EXCEEDED)]
        self.assertEqual(weight_warning.names, ("a", "b"))
        self.assertAlmostEqual(weight_warning.value, 2.5)
        self.assertEqual(weight_warning.limit, 2.0)

    # {
    #   責務: [test_total_weight_at_limit_does_not_warn: 合計が上限ちょうどなら警告しないことを確認する]
    #   処理: [
    #     1: 合計1.0+1.0（上限2.0）の入力で解析する
    #     2: total_weight_exceeded が出ないことを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_total_weight_at_limit_does_not_warn(self):
        report = assess_lora_composition(
            [LoraEntry("a", 1.0, 0.0), LoraEntry("b", 1.0, 0.0)],
        )

        self.assertEqual(report.total_abs_weight, 2.0)
        self.assertNotIn(
            WARNING_TOTAL_WEIGHT_EXCEEDED, [warning.code for warning in report.warnings]
        )

    # {
    #   責務: [test_total_load_over_limit_warns: 影響の合計が上限を超えると警告することを確認する]
    #   処理: [
    #     1: 影響の合計が1.5を超える入力で解析する
    #     2: total_load_exceeded の警告が出ることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_total_load_over_limit_warns(self):
        report = assess_lora_composition(
            [LoraEntry("a", 1.0, 0.9), LoraEntry("b", 1.0, 0.9)],
        )

        self.assertAlmostEqual(report.total_load, 1.8)
        codes = [warning.code for warning in report.warnings]
        self.assertIn(WARNING_TOTAL_LOAD_EXCEEDED, codes)

    # {
    #   責務: [test_pair_interference_warns_with_names: 重なりが閾値以上の組み合わせを名前付きで警告することを確認する]
    #   処理: [
    #     1: 影響の大きい2件を含む入力で解析する
    #     2: pair_interference の警告が対象の2名を持つことを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_pair_interference_warns_with_names(self):
        report = assess_lora_composition(
            [LoraEntry("face", 1.0, 0.8), LoraEntry("style", 1.0, 0.6)],
        )

        pair_warnings = [w for w in report.warnings if w.code == WARNING_PAIR_INTERFERENCE]
        self.assertEqual(len(pair_warnings), 1)
        self.assertEqual(pair_warnings[0].names, ("face", "style"))
        self.assertAlmostEqual(pair_warnings[0].value, 0.6)

    # {
    #   責務: [test_zero_weight_entry_is_excluded_from_interference: 適用強度0のLoRAが干渉判定から外れることを確認する]
    #   処理: [
    #     1: 影響が大きいが重み0のLoRAを含む入力で解析する
    #     2: pair_interference が出ないことを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_zero_weight_entry_is_excluded_from_interference(self):
        report = assess_lora_composition(
            [LoraEntry("a", 0.0, 1.0), LoraEntry("b", 1.0, 1.0)],
        )

        self.assertNotIn(WARNING_PAIR_INTERFERENCE, [warning.code for warning in report.warnings])

    # {
    #   責務: [test_same_input_gives_same_result: 同じ入力を2回解析すると同じ結果になることを確認する]
    #   処理: [
    #     1: 同じ入力で2回解析する
    #     2: 結果が等しいことを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_gives_same_result(self):
        entries = [LoraEntry("a", 1.2, 0.7), LoraEntry("b", -0.8, 0.6), LoraEntry("c", 0.4, 0.9)]

        first = assess_lora_composition(entries)
        second = assess_lora_composition(list(entries))

        self.assertEqual(first, second)

    # {
    #   責務: [test_out_of_range_weight_is_rejected: 適用強度が範囲外なら拒否することを確認する]
    #   処理: [
    #     1: 絶対値が2.0を超える適用強度で生成を試みる
    #     2: ValueError が出ることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_out_of_range_weight_is_rejected(self):
        with self.assertRaises(ValueError):
            LoraEntry("a", 2.5, 0.5)
        with self.assertRaises(ValueError):
            LoraEntry("a", -2.5, 0.5)

    # {
    #   責務: [test_out_of_range_influence_is_rejected: 影響の大きさが0から1の外なら拒否することを確認する]
    #   処理: [
    #     1: 負の影響と1を超える影響で生成を試みる
    #     2: ValueError が出ることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_out_of_range_influence_is_rejected(self):
        with self.assertRaises(ValueError):
            LoraEntry("a", 1.0, -0.1)
        with self.assertRaises(ValueError):
            LoraEntry("a", 1.0, 1.1)

    # {
    #   責務: [test_invalid_values_are_rejected: 非有限値・bool・空名などの不正な入力を拒否することを確認する]
    #   処理: [
    #     1: NaN・無限大・bool・空の名前で生成を試みる
    #     2: いずれも ValueError が出ることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_values_are_rejected(self):
        with self.assertRaises(ValueError):
            LoraEntry("a", float("nan"), 0.5)
        with self.assertRaises(ValueError):
            LoraEntry("a", 1.0, float("inf"))
        with self.assertRaises(ValueError):
            LoraEntry("a", True, 0.5)
        with self.assertRaises(ValueError):
            LoraEntry("  ", 1.0, 0.5)

    # {
    #   責務: [test_duplicate_names_are_rejected: 同じ合成内の重複したLoRA名を拒否することを確認する]
    #   処理: [
    #     1: 同じ名前の2件を含む入力で解析する
    #     2: ValueError が出ることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicate_names_are_rejected(self):
        with self.assertRaises(ValueError):
            assess_lora_composition([LoraEntry("a", 0.5, 0.5), LoraEntry("a", 0.5, 0.5)])

    # {
    #   責務: [test_invalid_threshold_is_rejected: 0以下や非有限のしきい値を拒否することを確認する]
    #   処理: [
    #     1: 0の上限と非有限の閾値で解析を試みる
    #     2: ValueError が出ることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_threshold_is_rejected(self):
        with self.assertRaises(ValueError):
            assess_lora_composition([], total_weight_limit=0.0)
        with self.assertRaises(ValueError):
            assess_lora_composition([], interference_threshold=float("nan"))

    # {
    #   責務: [test_non_entry_input_is_rejected: LoraEntry以外の入力を拒否することを確認する]
    #   処理: [
    #     1: 文字列を含む入力で解析を試みる
    #     2: ValueError が出ることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_entry_input_is_rejected(self):
        with self.assertRaises(ValueError):
            assess_lora_composition(["a"])  # type: ignore[list-item]


if __name__ == "__main__":
    unittest.main()
