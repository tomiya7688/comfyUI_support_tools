"""Tests for the deterministic LoRA Quality Guard (weight cap suggestion)."""

import dataclasses
import unittest

from src.comfyui_support_tools.shared.lora_quality_guard import (
    QualityGuardSuggestion,
    compute_weight_cap,
    suggest_lora_weight,
    validate_quality_score,
    validate_weight,
)


# {
# 責務: [ ComputeWeightCapTest: compute_weight_capの上限算出を検証する ]
# フィールド: [ なし ]
# }
class ComputeWeightCapTest(unittest.TestCase):
    # {
    # 責務: [ test_high_quality_uses_safe_cap: 画質がしきい値以上なら標準上限になることを検証する ]
    # 処理: [ 1: しきい値ちょうどの画質を検証する, 2: 最高画質を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_high_quality_uses_safe_cap(self) -> None:
        self.assertEqual(compute_weight_cap(0.7), 1.0)
        self.assertEqual(compute_weight_cap(1.0), 1.0)

    # {
    # 責務: [ test_low_quality_lowers_cap_proportionally: 画質がしきい値未満なら比例して上限が下がることを検証する ]
    # 処理: [ 1: 画質0.35の上限を確認する, 2: 画質0.35より低い値で上限が下がることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_low_quality_lowers_cap_proportionally(self) -> None:
        self.assertEqual(compute_weight_cap(0.35), 0.5)
        self.assertLess(compute_weight_cap(0.5), compute_weight_cap(0.6))

    # {
    # 責務: [ test_cap_never_goes_below_floor: 画質が最低でも上限が下限を下回らないことを検証する ]
    # 処理: [ 1: 画質0.0の上限を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_cap_never_goes_below_floor(self) -> None:
        self.assertEqual(compute_weight_cap(0.0), 0.2)


# {
# 責務: [ SuggestLoraWeightTest: suggest_lora_weightの抑制・拒否・決定性を検証する ]
# フィールド: [ なし ]
# }
class SuggestLoraWeightTest(unittest.TestCase):
    # {
    # 責務: [ test_over_cap_is_suppressed: 上限を超える強度が上限まで抑えられることを検証する ]
    # 処理: [ 1: 強度1.8・画質0.35で提案を作る, 2: 提案強度が上限0.5であることを確認する, 3: 減少フラグを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_over_cap_is_suppressed(self) -> None:
        result = suggest_lora_weight(1.8, 0.35)
        self.assertEqual(result.cap, 0.5)
        self.assertEqual(result.suggested_weight, 0.5)
        self.assertTrue(result.reduced)

    # {
    # 責務: [ test_high_quality_caps_at_safe_limit: 高画質でも標準上限1.0を超えないことを検証する ]
    # 処理: [ 1: 強度1.5・画質0.9で提案を作る, 2: 提案強度が1.0であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_high_quality_caps_at_safe_limit(self) -> None:
        result = suggest_lora_weight(1.5, 0.9)
        self.assertEqual(result.suggested_weight, 1.0)
        self.assertTrue(result.reduced)

    # {
    # 責務: [ test_weight_within_cap_is_kept: 上限以内の強度が変えられないことを検証する ]
    # 処理: [ 1: 強度0.8・画質0.9で提案を作る, 2: 提案強度が入力と同じであることを確認する, 3: 減少フラグがFalseであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_weight_within_cap_is_kept(self) -> None:
        result = suggest_lora_weight(0.8, 0.9)
        self.assertEqual(result.suggested_weight, 0.8)
        self.assertFalse(result.reduced)

    # {
    # 責務: [ test_boundary_weights_are_accepted: 適用強度の許容範囲の両端が受け付けられることを検証する ]
    # 処理: [ 1: 強度0.0を検証する, 2: 強度2.0を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_boundary_weights_are_accepted(self) -> None:
        self.assertEqual(suggest_lora_weight(0.0, 0.5).suggested_weight, 0.0)
        self.assertEqual(suggest_lora_weight(2.0, 0.5).original_weight, 2.0)

    # {
    # 責務: [ test_out_of_range_weight_is_rejected: 適用強度の範囲外と非有限値がValueErrorになることを検証する ]
    # 処理: [ 1: 負値・上限超過・NaN・無限大を順に渡す, 2: 各ケースでValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_range_weight_is_rejected(self) -> None:
        for weight in (-0.1, 2.1, float("nan"), float("inf"), float("-inf")):
            with self.subTest(weight=weight):
                with self.assertRaises(ValueError):
                    suggest_lora_weight(weight, 0.5)

    # {
    # 責務: [ test_out_of_range_quality_is_rejected: 画質指標の範囲外と非有限値がValueErrorになることを検証する ]
    # 処理: [ 1: 負値・1超過・NaNを順に渡す, 2: 各ケースでValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_range_quality_is_rejected(self) -> None:
        for quality in (-0.01, 1.01, float("nan")):
            with self.subTest(quality=quality):
                with self.assertRaises(ValueError):
                    suggest_lora_weight(1.0, quality)

    # {
    # 責務: [ test_non_number_is_rejected: bool・文字列・Noneの入力がValueErrorになることを検証する ]
    # 処理: [ 1: bool・文字列・Noneの適用強度を渡す, 2: bool・文字列・Noneの画質指標を渡す, 3: 各ケースでValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_number_is_rejected(self) -> None:
        for weight in (True, "1.0", None):
            with self.subTest(weight=weight):
                with self.assertRaises(ValueError):
                    validate_weight(weight)
        for quality in (True, "0.5", None):
            with self.subTest(quality=quality):
                with self.assertRaises(ValueError):
                    validate_quality_score(quality)

    # {
    # 責務: [ test_same_input_gives_same_result: 同じ入力に対して同じ結果が返ることを検証する ]
    # 処理: [ 1: 同じ入力で2回提案を作る, 2: 両結果が等しいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_result(self) -> None:
        first = suggest_lora_weight(1.37, 0.42)
        second = suggest_lora_weight(1.37, 0.42)
        self.assertEqual(first, second)
        self.assertIsInstance(first, QualityGuardSuggestion)

    # {
    # 責務: [ test_suggestion_is_immutable: 提案結果が生成後に変更できないことを検証する ]
    # 処理: [ 1: 提案を作る, 2: 提案強度の代入がFrozenInstanceErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_suggestion_is_immutable(self) -> None:
        result = suggest_lora_weight(1.5, 0.9)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            result.suggested_weight = 2.0  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
