"""Tests for the pure translucent composite core (Porter-Duff over, result validation, opacity monotonicity)."""

import unittest

import numpy as np

from src.comfyui_support_tools.shared.translucent_composite import (
    composite_over,
    is_opacity_monotonic,
    validate_composite_result,
)


# {
# 責務: [ _layers: 決定的な前景・背景・不透明度のテスト入力を作る ]
# 処理: [ 1: 固定シードの乱数生成器を作る, 2: 前景・背景・不透明度を乱数で生成する ]
# 引数: [ h: 高さ, w: 幅, seed: 乱数シード ]
# 戻り値: [ tuple: (前景, 背景, 不透明度) ]
# }
def _layers(h: int = 4, w: int = 5, seed: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    # 決定的な乱数で前景・背景・不透明度を作る（テスト用のシードは固定）
    rng = np.random.default_rng(seed)
    fg = rng.random((h, w, 3))
    bg = rng.random((h, w, 3))
    opacity = rng.random((h, w))
    return fg, bg, opacity


# {
# 責務: [ CompositeOverTest: composite_over の合成規則と入力検証を確認する ]
# 処理: [ 各テストメソッドで合成結果と例外を検証する ]
# フィールド: [ なし: unittestのcase状態は各テストメソッドで作る ]
# }
class CompositeOverTest(unittest.TestCase):
    # {
    # 責務: [ test_opacity_one_returns_foreground: 不透明度1で前景がそのまま返ることを確認する ]
    # 処理: [ 1: 不透明度1で合成する, 2: 前景と一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_opacity_one_returns_foreground(self) -> None:
        fg, bg, _ = _layers()
        out = composite_over(fg, bg, np.ones(fg.shape[:2]))
        np.testing.assert_allclose(out, fg)

    # {
    # 責務: [ test_opacity_zero_returns_background: 不透明度0で背景がそのまま返ることを確認する ]
    # 処理: [ 1: 不透明度0で合成する, 2: 背景と一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_opacity_zero_returns_background(self) -> None:
        fg, bg, _ = _layers()
        out = composite_over(fg, bg, np.zeros(fg.shape[:2]))
        np.testing.assert_allclose(out, bg)

    # {
    # 責務: [ test_half_opacity_is_mean: 不透明度0.5で前景と背景の平均になることを確認する ]
    # 処理: [ 1: 前景1・背景0の画像を不透明度0.5で合成する, 2: 結果が0.5になることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_half_opacity_is_mean(self) -> None:
        fg = np.full((2, 2, 3), 1.0)
        bg = np.full((2, 2, 3), 0.0)
        out = composite_over(fg, bg, np.full((2, 2), 0.5))
        np.testing.assert_allclose(out, np.full((2, 2, 3), 0.5))

    # {
    # 責務: [ test_spatially_varying_opacity_is_applied_per_pixel: 空間変化する不透明度が画素ごとに適用されることを確認する ]
    # 処理: [ 1: 画素ごとに異なる不透明度で合成する, 2: 各画素の結果が不透明度と一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_spatially_varying_opacity_is_applied_per_pixel(self) -> None:
        fg = np.ones((1, 3, 1))
        bg = np.zeros((1, 3, 1))
        opacity = np.array([[0.0, 0.25, 1.0]])
        out = composite_over(fg, bg, opacity)
        np.testing.assert_allclose(out[0, :, 0], [0.0, 0.25, 1.0])

    # {
    # 責務: [ test_same_input_gives_same_output: 同じ入力から同じ結果が得られることを確認する ]
    # 処理: [ 1: 同じ入力で2回合成する, 2: 2回の結果が完全に一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_output(self) -> None:
        fg, bg, opacity = _layers(seed=3)
        first = composite_over(fg, bg, opacity)
        second = composite_over(fg, bg, opacity)
        np.testing.assert_array_equal(first, second)

    # {
    # 責務: [ test_output_stays_in_unit_range: 合成結果が0〜1の値域に収まることを確認する ]
    # 処理: [ 1: 乱数入力で合成する, 2: 最小値と最大値が0〜1に収まることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_output_stays_in_unit_range(self) -> None:
        fg, bg, opacity = _layers(seed=5)
        out = composite_over(fg, bg, opacity)
        self.assertGreaterEqual(out.min(), 0.0)
        self.assertLessEqual(out.max(), 1.0)

    # {
    # 責務: [ test_shape_mismatch_between_layers_raises: 前景と背景の形状不一致で例外になることを確認する ]
    # 処理: [ 1: 幅の異なる背景を渡す, 2: ValueErrorが発生することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_shape_mismatch_between_layers_raises(self) -> None:
        fg = np.zeros((2, 2, 3))
        bg = np.zeros((2, 3, 3))
        with self.assertRaises(ValueError):
            composite_over(fg, bg, np.zeros((2, 2)))

    # {
    # 責務: [ test_opacity_shape_mismatch_raises: 不透明度の形状不一致で例外になることを確認する ]
    # 処理: [ 1: 幅の異なる不透明度を渡す, 2: ValueErrorが発生することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_opacity_shape_mismatch_raises(self) -> None:
        fg, bg, _ = _layers()
        with self.assertRaises(ValueError):
            composite_over(fg, bg, np.zeros((fg.shape[0], fg.shape[1] + 1)))

    # {
    # 責務: [ test_out_of_range_values_raise: 値域外の前景・不透明度で例外になることを確認する ]
    # 処理: [ 1: 前景を2倍にして渡す, 2: 不透明度を1超にして渡す, 3: いずれもValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_range_values_raise(self) -> None:
        fg, bg, opacity = _layers()
        with self.assertRaises(ValueError):
            composite_over(fg * 2.0, bg, opacity)
        with self.assertRaises(ValueError):
            composite_over(fg, bg, opacity + 1.0)

    # {
    # 責務: [ test_non_finite_values_raise: 非有限値を含む不透明度で例外になることを確認する ]
    # 処理: [ 1: 不透明度にNaNを入れる, 2: ValueErrorが発生することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_non_finite_values_raise(self) -> None:
        fg, bg, opacity = _layers()
        opacity[0, 0] = np.nan
        with self.assertRaises(ValueError):
            composite_over(fg, bg, opacity)

    # {
    # 責務: [ test_non_three_dimensional_image_raises: 3次元でない画像で例外になることを確認する ]
    # 処理: [ 1: 2次元配列を前景・背景に渡す, 2: ValueErrorが発生することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_non_three_dimensional_image_raises(self) -> None:
        with self.assertRaises(ValueError):
            composite_over(np.zeros((2, 2)), np.zeros((2, 2)), np.zeros((2, 2)))


# {
# 責務: [ ValidateCompositeResultTest: validate_composite_result の判定項目を確認する ]
# 処理: [ 各テストメソッドで正常な合成結果と異常な結果の判定を検証する ]
# フィールド: [ なし: unittestのcase状態は各テストメソッドで作る ]
# }
class ValidateCompositeResultTest(unittest.TestCase):
    # {
    # 責務: [ test_composite_output_passes_all_checks: composite_over の出力が全検証に合格することを確認する ]
    # 処理: [ 1: 合成結果を検証する, 2: 値域・層の間・被覆率の各項目と総合判定を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_composite_output_passes_all_checks(self) -> None:
        fg, bg, opacity = _layers(seed=7)
        out = composite_over(fg, bg, opacity)
        result = validate_composite_result(out, fg, bg, opacity)
        self.assertTrue(result.value_range_ok)
        self.assertTrue(result.between_layers_ok)
        self.assertTrue(result.opacity_consistent_ok)
        self.assertLess(result.max_coverage_error, 1e-9)
        self.assertTrue(result.ok)

    # {
    # 責務: [ test_out_of_range_result_is_detected: 値域外の結果を検出することを確認する ]
    # 処理: [ 1: 合成結果に0.5を加える, 2: value_range_okがFalseになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_range_result_is_detected(self) -> None:
        fg, bg, opacity = _layers(seed=8)
        out = composite_over(fg, bg, opacity) + 0.5
        result = validate_composite_result(out, fg, bg, opacity)
        self.assertFalse(result.value_range_ok)
        self.assertFalse(result.ok)

    # {
    # 責務: [ test_result_outside_layers_is_detected: 前景と背景の間に無い結果を検出することを確認する ]
    # 処理: [ 1: 前景0.4・背景0.6に対し結果0.9を渡す, 2: between_layers_okがFalseになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_result_outside_layers_is_detected(self) -> None:
        fg = np.full((2, 2, 3), 0.4)
        bg = np.full((2, 2, 3), 0.6)
        opacity = np.full((2, 2), 0.5)
        out = np.full((2, 2, 3), 0.9)
        result = validate_composite_result(out, fg, bg, opacity)
        self.assertTrue(result.value_range_ok)
        self.assertFalse(result.between_layers_ok)
        self.assertFalse(result.ok)

    # {
    # 責務: [ test_inconsistent_opacity_is_detected: 不透明度と結果の被覆率が食い違うことを検出する ]
    # 処理: [ 1: 不透明度0.5に対し結果0.8を渡す, 2: 被覆率の誤差が0.3になりopacity_consistent_okがFalseになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_inconsistent_opacity_is_detected(self) -> None:
        fg = np.ones((2, 2, 3))
        bg = np.zeros((2, 2, 3))
        opacity = np.full((2, 2), 0.5)
        out = np.full((2, 2, 3), 0.8)
        result = validate_composite_result(out, fg, bg, opacity)
        self.assertTrue(result.between_layers_ok)
        self.assertFalse(result.opacity_consistent_ok)
        self.assertAlmostEqual(result.max_coverage_error, 0.3, places=6)
        self.assertFalse(result.ok)

    # {
    # 責務: [ test_identical_layers_pass_without_coverage_check: 前景と背景が同一の場合に被覆率の比較を省いて合格することを確認する ]
    # 処理: [ 1: 同一の前景と背景で合成して検証する, 2: 総合判定がTrueで誤差が0になることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_identical_layers_pass_without_coverage_check(self) -> None:
        fg = np.full((2, 2, 3), 0.3)
        bg = np.full((2, 2, 3), 0.3)
        opacity = np.full((2, 2), 0.7)
        out = composite_over(fg, bg, opacity)
        result = validate_composite_result(out, fg, bg, opacity)
        self.assertTrue(result.ok)
        self.assertEqual(result.max_coverage_error, 0.0)

    # {
    # 責務: [ test_result_shape_mismatch_raises: 結果の形状が前景と異なる場合に例外になることを確認する ]
    # 処理: [ 1: 形状の異なる結果を渡す, 2: ValueErrorが発生することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_result_shape_mismatch_raises(self) -> None:
        fg, bg, opacity = _layers()
        with self.assertRaises(ValueError):
            validate_composite_result(np.zeros((1, 1, 3)), fg, bg, opacity)


# {
# 責務: [ OpacityMonotonicTest: is_opacity_monotonic の単調性判定と入力検証を確認する ]
# 処理: [ 各テストメソッドで昇順列の判定と例外を検証する ]
# フィールド: [ なし: unittestのcase状態は各テストメソッドで作る ]
# }
class OpacityMonotonicTest(unittest.TestCase):
    # {
    # 責務: [ test_ascending_stack_is_monotonic: 昇順の不透明度列が単調と判定されることを確認する ]
    # 処理: [ 1: 0から1までの昇順の一様マップ列を作る, 2: Trueになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_ascending_stack_is_monotonic(self) -> None:
        fg, bg, _ = _layers(seed=11)
        stack = [np.full(fg.shape[:2], t) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
        self.assertTrue(is_opacity_monotonic(fg, bg, stack))

    # {
    # 責務: [ test_single_map_is_monotonic: 1枚の不透明度マップが単調と判定されることを確認する ]
    # 処理: [ 1: 1枚のマップで判定する, 2: Trueになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_single_map_is_monotonic(self) -> None:
        fg, bg, opacity = _layers(seed=12)
        self.assertTrue(is_opacity_monotonic(fg, bg, [opacity]))

    # {
    # 責務: [ test_descending_stack_raises: 降順の不透明度列で例外になることを確認する ]
    # 処理: [ 1: 0.8の後に0.2を並べた列を渡す, 2: ValueErrorが発生することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_descending_stack_raises(self) -> None:
        fg, bg, _ = _layers(seed=13)
        stack = [np.full(fg.shape[:2], 0.8), np.full(fg.shape[:2], 0.2)]
        with self.assertRaises(ValueError):
            is_opacity_monotonic(fg, bg, stack)

    # {
    # 責務: [ test_empty_stack_raises: 空の不透明度列で例外になることを確認する ]
    # 処理: [ 1: 空のリストを渡す, 2: ValueErrorが発生することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_stack_raises(self) -> None:
        fg, bg, _ = _layers()
        with self.assertRaises(ValueError):
            is_opacity_monotonic(fg, bg, [])


if __name__ == "__main__":
    unittest.main()
