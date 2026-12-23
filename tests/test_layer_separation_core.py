from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.layer_separation import (  # noqa: E402
    LayerSplit,
    compose_additive,
    compose_alpha_blend,
    decompose_additive,
    decompose_alpha_blend,
    validate_layer_array,
)


# {
#   責務: [LayerSeparationCoreTests: 層分離の入力検証・alpha合成/分解・加算合成/分解を検証する]
#   フィールド: [なし: 各testで入力配列を作る]
# }
class LayerSeparationCoreTests(unittest.TestCase):
    # {
    #   責務: [_fixed_pair: テスト用に決定的な上層と下層の配列を作る]
    #   処理: [1: 固定の傾斜配列を作る, 2: 上層と下層を返す]
    #   引数: [self: テストcase, shape: 配列形状]
    #   戻り値: [pair: (上層, 下層) のタプル]
    # }
    def _fixed_pair(self, shape):
        size = int(np.prod(shape))
        top = np.linspace(0.1, 0.9, size, dtype=np.float64).reshape(shape)
        bottom = np.linspace(0.8, 0.2, size, dtype=np.float64).reshape(shape)
        return top, bottom

    # {
    #   責務: [test_validate_accepts_2d_and_3d_float_arrays: 2次元と3次元の有効な配列をfloat64で受け入れることを検証する]
    #   処理: [1: 2次元と3次元の配列を検証する, 2: float64と形状を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_validate_accepts_2d_and_3d_float_arrays(self):
        gray = validate_layer_array(np.full((4, 5), 0.5, dtype=np.float32), "gray")
        rgb = validate_layer_array(np.zeros((4, 5, 3)), "rgb")
        self.assertEqual(gray.dtype, np.float64)
        self.assertEqual(gray.shape, (4, 5))
        self.assertEqual(rgb.shape, (4, 5, 3))

    # {
    #   責務: [test_validate_rejects_wrong_type_and_dtype: ndarray以外と整数dtypeを例外にすることを検証する]
    #   処理: [1: リストを渡す, 2: 整数配列を渡す, 3: TypeErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_validate_rejects_wrong_type_and_dtype(self):
        with self.assertRaises(TypeError):
            validate_layer_array([[0.1, 0.2]], "x")
        with self.assertRaises(TypeError):
            validate_layer_array(np.zeros((2, 2), dtype=np.uint8), "x")

    # {
    #   責務: [test_validate_rejects_bad_shape: 次元・空配列・チャンネル数の不正を例外にすることを検証する]
    #   処理: [1: 1次元・4次元・空・C=2の配列を渡す, 2: ValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_validate_rejects_bad_shape(self):
        for bad in (np.zeros(4), np.zeros((2, 2, 2, 2)), np.zeros((0, 3)), np.zeros((2, 2, 2))):
            with self.subTest(shape=bad.shape):
                with self.assertRaises(ValueError):
                    validate_layer_array(bad, "x")

    # {
    #   責務: [test_validate_rejects_nonfinite_and_out_of_range: NaN・無限大・範囲外の値を例外にすることを検証する]
    #   処理: [1: NaN・inf・負値・1超過の配列を渡す, 2: ValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_validate_rejects_nonfinite_and_out_of_range(self):
        for bad_value in (np.nan, np.inf, -0.5, 1.5):
            with self.subTest(value=bad_value):
                arr = np.full((2, 2), 0.5)
                arr[0, 0] = bad_value
                with self.assertRaises(ValueError):
                    validate_layer_array(arr, "x")

    # {
    #   責務: [test_compose_alpha_blend_scalar_matches_formula: スカラーalphaの合成が加重和と一致することを検証する]
    #   処理: [1: 固定の上層・下層を作る, 2: alpha=0.25で合成する, 3: 加重和と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_compose_alpha_blend_scalar_matches_formula(self):
        top, bottom = self._fixed_pair((3, 4))
        observed = compose_alpha_blend(top, bottom, 0.25)
        np.testing.assert_allclose(observed, 0.25 * top + 0.75 * bottom)

    # {
    #   責務: [test_alpha_blend_roundtrip_per_pixel_and_rgb: 画素別alphaとRGBでalpha合成と分解が往復することを検証する]
    #   処理: [1: (H,W)のalphaで3次元配列を合成する, 2: 同じalphaと下層で分解する, 3: 上層との一致と残差0を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_alpha_blend_roundtrip_per_pixel_and_rgb(self):
        top, bottom = self._fixed_pair((4, 5, 3))
        alpha = np.linspace(0.2, 0.9, 20).reshape(4, 5)
        observed = compose_alpha_blend(top, bottom, alpha)
        split = decompose_alpha_blend(observed, bottom, alpha)
        self.assertIsInstance(split, LayerSplit)
        np.testing.assert_allclose(split.component, top, atol=1e-9)
        np.testing.assert_allclose(split.residual, 0.0, atol=1e-9)

    # {
    #   責務: [test_decompose_alpha_blend_reports_inconsistent_residual: 下層が実際と違う場合に残差が出ることを検証する]
    #   処理: [1: 正しい下層で観測を作る, 2: 別の下層で分解する, 3: 残差が0でないことと成分が範囲内であることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_decompose_alpha_blend_reports_inconsistent_residual(self):
        top, bottom = self._fixed_pair((2, 3))
        observed = compose_alpha_blend(top, bottom, 0.5)
        wrong_bottom = np.full_like(bottom, 0.0)
        split = decompose_alpha_blend(observed, wrong_bottom, 0.5)
        self.assertTrue(np.any(np.abs(split.residual) > 1e-6))
        self.assertTrue(np.all((split.component >= 0.0) & (split.component <= 1.0)))

    # {
    #   責務: [test_decompose_alpha_blend_rejects_zero_alpha: alphaが小さすぎる画素の逆算を例外にすることを検証する]
    #   処理: [1: alphaに0を含む配列を渡す, 2: ValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_decompose_alpha_blend_rejects_zero_alpha(self):
        top, bottom = self._fixed_pair((2, 2))
        observed = compose_alpha_blend(top, bottom, 0.5)
        alpha = np.array([[0.5, 0.0], [0.5, 0.5]])
        with self.assertRaises(ValueError):
            decompose_alpha_blend(observed, bottom, alpha)

    # {
    #   責務: [test_alpha_rejects_out_of_range_and_shape_mismatch: alphaの範囲外・形状不一致・型不正を例外にすることを検証する]
    #   処理: [1: 範囲外のスカラーを渡す, 2: 形状が合わない配列を渡す, 3: 整数配列を渡す, 4: 例外を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_alpha_rejects_out_of_range_and_shape_mismatch(self):
        top, bottom = self._fixed_pair((2, 3))
        with self.assertRaises(ValueError):
            compose_alpha_blend(top, bottom, 1.2)
        with self.assertRaises(ValueError):
            compose_alpha_blend(top, bottom, np.full((3, 2), 0.5))
        with self.assertRaises(TypeError):
            compose_alpha_blend(top, bottom, np.ones((2, 3), dtype=np.int64))

    # {
    #   責務: [test_compose_alpha_blend_rejects_shape_mismatch: 上層と下層の形状不一致を例外にすることを検証する]
    #   処理: [1: 形状の違う2配列を渡す, 2: ValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_compose_alpha_blend_rejects_shape_mismatch(self):
        with self.assertRaises(ValueError):
            compose_alpha_blend(np.zeros((2, 2)), np.zeros((2, 3)), 0.5)

    # {
    #   責務: [test_alpha_channel_axis_is_allowed_only_for_3d_layers: (H,W,1)のalphaを3次元の層だけで許容し、2次元の層では形状エラーにすることを検証する]
    #   処理: [1: 2次元の層に(H,W,1)のalphaを渡しValueErrorを確認する, 2: 分解側も同じalphaで例外になることを確認する, 3: 3次元の層に(H,W,1)のalphaを渡し従来どおり合成と分解ができることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_alpha_channel_axis_is_allowed_only_for_3d_layers(self):
        top, bottom = self._fixed_pair((2, 2))
        alpha_channel = np.full((2, 2, 1), 0.5)
        with self.assertRaises(ValueError):
            compose_alpha_blend(top, bottom, alpha_channel)
        observed = compose_alpha_blend(top, bottom, 0.5)
        with self.assertRaises(ValueError):
            decompose_alpha_blend(observed, bottom, alpha_channel)

        top_rgb, bottom_rgb = self._fixed_pair((2, 2, 3))
        composed = compose_alpha_blend(top_rgb, bottom_rgb, alpha_channel)
        self.assertEqual(composed.shape, (2, 2, 3))
        split = decompose_alpha_blend(composed, bottom_rgb, alpha_channel)
        np.testing.assert_allclose(split.component, top_rgb, atol=1e-9)
        np.testing.assert_allclose(split.residual, 0.0, atol=1e-9)

    # {
    #   責務: [test_additive_roundtrip: 加算合成と反射推定からの分解が往復することを検証する]
    #   処理: [1: 透過と反射を加算する, 2: 正しい反射推定で分解する, 3: 透過との一致と残差0を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_additive_roundtrip(self):
        transmission = np.full((3, 3), 0.4)
        reflection = np.full((3, 3), 0.3)
        observed = compose_additive(transmission, reflection)
        split = decompose_additive(observed, reflection)
        np.testing.assert_allclose(split.component, transmission, atol=1e-9)
        np.testing.assert_allclose(split.residual, 0.0, atol=1e-9)

    # {
    #   責務: [test_additive_compose_rejects_overflow: 加算結果が表示範囲を超える場合に例外にすることを検証する]
    #   処理: [1: 合計が1を超える成分を渡す, 2: ValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_additive_compose_rejects_overflow(self):
        with self.assertRaises(ValueError):
            compose_additive(np.full((2, 2), 0.7), np.full((2, 2), 0.6))

    # {
    #   責務: [test_additive_decompose_clips_and_reports_residual: 反射推定が強すぎる場合に透過を[0,1]へ丸め残差を残すことを検証する]
    #   処理: [1: 観測より大きい反射推定で分解する, 2: 透過が0になることを確認する, 3: 残差が負の値として残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_additive_decompose_clips_and_reports_residual(self):
        observed = np.full((2, 2), 0.2)
        reflection = np.full((2, 2), 0.5)
        split = decompose_additive(observed, reflection)
        np.testing.assert_allclose(split.component, 0.0)
        np.testing.assert_allclose(split.residual, -0.3)

    # {
    #   責務: [test_outputs_are_deterministic: 同じ入力から毎回同一の結果が得られることを検証する]
    #   処理: [1: 同じ入力で2回分解する, 2: 完全一致を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_outputs_are_deterministic(self):
        top, bottom = self._fixed_pair((5, 5, 3))
        observed = compose_alpha_blend(top, bottom, 0.6)
        first = decompose_alpha_blend(observed, bottom, 0.6)
        second = decompose_alpha_blend(observed, bottom, 0.6)
        np.testing.assert_array_equal(first.component, second.component)
        np.testing.assert_array_equal(first.residual, second.residual)


if __name__ == "__main__":
    unittest.main()
