"""Tests for the dataset-aware LoRA strategy resolver (pure logic)."""

import unittest

from src.comfyui_support_tools.shared.lora_strategy_resolver import (
    DUPLICATE_RATIO_THRESHOLD,
    LOW_DIVERSITY_THRESHOLD,
    STRATEGY_LARGE,
    STRATEGY_SMALL,
    STRATEGY_STANDARD,
    STRATEGY_TINY,
    DatasetProfile,
    LoraStrategy,
    resolve_lora_strategy,
)


# {
# 責務: [ _profile: テスト用に枚数・重複率・多様性からDatasetProfileを作る ]
# 処理: [ 1: 引数をそのままDatasetProfileに渡す ]
# 引数: [ image_count: 画像枚数, duplicate_ratio: 重複率, diversity: 多様性 ]
# 戻り値: [ DatasetProfile: 作成した入力 ]
# }
def _profile(
    image_count: int = 20, duplicate_ratio: float = 0.0, diversity: float = 0.8
) -> DatasetProfile:
    return DatasetProfile(
        image_count=image_count, duplicate_ratio=duplicate_ratio, diversity=diversity
    )


# {
# 責務: [ CountBoundaryTest: 枚数の帯の境界で戦略IDが切り替わることを確認するテスト群 ]
# フィールド: [ なし ]
# }
class CountBoundaryTest(unittest.TestCase):
    # {
    # 責務: [ test_count_boundaries: 枚数の帯の境界（10/11、30/31、200/201）で戦略が切り替わることを確認する ]
    # 処理: [ 1: 各境界の前後の枚数で戦略IDを比較する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_count_boundaries(self) -> None:
        cases = [
            (1, STRATEGY_TINY),
            (10, STRATEGY_TINY),
            (11, STRATEGY_SMALL),
            (30, STRATEGY_SMALL),
            (31, STRATEGY_STANDARD),
            (200, STRATEGY_STANDARD),
            (201, STRATEGY_LARGE),
            (5000, STRATEGY_LARGE),
        ]
        for count, expected in cases:
            with self.subTest(count=count):
                result = resolve_lora_strategy(_profile(image_count=count))
                self.assertEqual(result.strategy, expected)

    # {
    # 責務: [ test_count_reason_mentions_strategy: 枚数由来の理由が理由列の先頭に記録されることを確認する ]
    # 処理: [ 1: 枚数を指定して判定する, 2: 先頭の理由に枚数と戦略IDが含まれるかを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_count_reason_mentions_strategy(self) -> None:
        result = resolve_lora_strategy(_profile(image_count=31))
        self.assertIn("31", result.reasons[0])
        self.assertIn(STRATEGY_STANDARD, result.reasons[0])


# {
# 責務: [ ThresholdTest: 重複率と多様性の閾値の境界で推奨・警告が切り替わることを確認するテスト群 ]
# フィールド: [ なし ]
# }
class ThresholdTest(unittest.TestCase):
    # {
    # 責務: [ test_duplicate_threshold: 重複率の閾値ちょうどで重複除去が推奨されることを確認する ]
    # 処理: [ 1: 閾値未満と閾値ちょうどで判定する, 2: needs_dedupと理由数を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_threshold(self) -> None:
        below = resolve_lora_strategy(_profile(duplicate_ratio=DUPLICATE_RATIO_THRESHOLD - 0.01))
        at = resolve_lora_strategy(_profile(duplicate_ratio=DUPLICATE_RATIO_THRESHOLD))
        self.assertFalse(below.needs_dedup)
        self.assertTrue(at.needs_dedup)
        self.assertEqual(len(at.reasons), 2)

    # {
    # 責務: [ test_low_diversity_threshold: 多様性の閾値未満でのみ警告が立つことを確認する ]
    # 処理: [ 1: 閾値ちょうどと閾値未満で判定する, 2: low_diversityを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_low_diversity_threshold(self) -> None:
        at = resolve_lora_strategy(_profile(diversity=LOW_DIVERSITY_THRESHOLD))
        below = resolve_lora_strategy(_profile(diversity=LOW_DIVERSITY_THRESHOLD - 0.01))
        self.assertFalse(at.low_diversity)
        self.assertTrue(below.low_diversity)
        self.assertIn("多様性", below.reasons[-1])

    # {
    # 責務: [ test_clean_dataset_has_no_flags: 重複が少なく多様なデータでは警告が無いことを確認する ]
    # 処理: [ 1: 既定値の入力で判定する, 2: フラグと理由が枚数の理由のみであることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_clean_dataset_has_no_flags(self) -> None:
        result = resolve_lora_strategy(_profile())
        self.assertFalse(result.needs_dedup)
        self.assertFalse(result.low_diversity)
        self.assertEqual(len(result.reasons), 1)


# {
# 責務: [ DeterminismTest: 同じ入力から同じ結果が得られ、結果型が不変であることを確認するテスト群 ]
# フィールド: [ なし ]
# }
class DeterminismTest(unittest.TestCase):
    # {
    # 責務: [ test_same_input_same_result: 同じ入力からは同じ結果が得られることを確認する ]
    # 処理: [ 1: 同じ値のDatasetProfileを2つ作る, 2: 両方の判定結果が等しいことを確認する, 3: 繰り返し判定しても結果が変わらないことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_same_result(self) -> None:
        first = resolve_lora_strategy(_profile(image_count=45, duplicate_ratio=0.5, diversity=0.1))
        second = resolve_lora_strategy(_profile(image_count=45, duplicate_ratio=0.5, diversity=0.1))
        self.assertEqual(first, second)
        for _ in range(3):
            self.assertEqual(
                resolve_lora_strategy(_profile(image_count=45, duplicate_ratio=0.5, diversity=0.1)),
                first,
            )

    # {
    # 責務: [ test_result_is_immutable_value: 結果型が理由を不変のtupleで保持することを確認する ]
    # 処理: [ 1: 判定結果を作る, 2: reasonsがtupleでLoraStrategyであることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_result_is_immutable_value(self) -> None:
        result = resolve_lora_strategy(_profile())
        self.assertIsInstance(result, LoraStrategy)
        self.assertIsInstance(result.reasons, tuple)


# {
# 責務: [ ValidationTest: 不正な入力を ValueError で拒否することを確認するテスト群 ]
# フィールド: [ なし ]
# }
class ValidationTest(unittest.TestCase):
    # {
    # 責務: [ test_invalid_image_count_rejected: 枚数が0以下・bool・非整数の入力を拒否することを確認する ]
    # 処理: [ 1: 不正な枚数を順に渡す, 2: ValueErrorが出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_image_count_rejected(self) -> None:
        for value in (0, -1, True, 1.5, "10"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    _profile(image_count=value)  # type: ignore[arg-type]

    # {
    # 責務: [ test_out_of_range_ratio_rejected: 重複率と多様性が0.0〜1.0の外側・bool・非数値を拒否することを確認する ]
    # 処理: [ 1: 不正な値を重複率と多様性にそれぞれ渡す, 2: ValueErrorが出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_range_ratio_rejected(self) -> None:
        for value in (-0.1, 1.1, True, "0.5"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    _profile(duplicate_ratio=value)  # type: ignore[arg-type]
                with self.assertRaises(ValueError):
                    _profile(diversity=value)  # type: ignore[arg-type]

    # {
    # 責務: [ test_non_profile_rejected: DatasetProfile以外の入力を拒否することを確認する ]
    # 処理: [ 1: dictを渡す, 2: ValueErrorが出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_non_profile_rejected(self) -> None:
        with self.assertRaises(ValueError):
            resolve_lora_strategy({"image_count": 10})  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
