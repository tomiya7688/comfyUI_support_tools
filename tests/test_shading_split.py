"""Tests for pure reflectance/shading split of luminance grids."""

import math
import unittest

from comfyui_support_tools.shared.shading_split import (
    estimate_shading,
    max_recomposition_error,
    recompose_luminance,
    split_reflectance_shading,
    verify_recomposition,
)

# テスト用の輝度グリッド（左右で明暗が変わる4x4）
_GRID = [
    [0.2, 0.2, 0.8, 0.8],
    [0.2, 0.5, 0.8, 0.8],
    [0.1, 0.4, 0.9, 0.3],
    [0.6, 0.6, 0.6, 0.6],
]


# {
#   責務: [ShadingSplitTest: 陰影分離の挙動の一項目を確認する]
#   処理: [テスト用の輝度グリッドを使う各テストをまとめる]
#   フィールド: [なし（各テストメソッドが独立して_GRIDを使う）]
# }
class ShadingSplitTest(unittest.TestCase):
    """陰影と反射率の分離、再合成、検証関数の挙動を確認する。"""

    # {
    #   責務: [test_split_recomposes_to_original_within_tolerance: 陰影分離の挙動の一項目を確認する]
    #   処理: [テスト用の輝度グリッドに対して関数を呼び、結果を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [None]
    # }
    def test_split_recomposes_to_original_within_tolerance(self) -> None:
        """反射率×陰影が元の輝度へ浮動小数の誤差内で戻ることを確認する。"""
        reflectance, shading = split_reflectance_shading(_GRID, radius=1)
        self.assertTrue(verify_recomposition(_GRID, reflectance, shading))
        self.assertLess(
            max_recomposition_error(_GRID, recompose_luminance(reflectance, shading)), 1e-9
        )

    # {
    #   責務: [test_uniform_grid_has_constant_shading_and_unit_reflectance: 陰影分離の挙動の一項目を確認する]
    #   処理: [テスト用の輝度グリッドに対して関数を呼び、結果を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [None]
    # }
    def test_uniform_grid_has_constant_shading_and_unit_reflectance(self) -> None:
        """一様な輝度では陰影が一定、反射率が1になることを確認する。"""
        flat = [[0.5] * 3 for _ in range(3)]
        reflectance, shading = split_reflectance_shading(flat, radius=1)
        for row in shading:
            for value in row:
                self.assertAlmostEqual(value, 0.5, places=9)
        for row in reflectance:
            for value in row:
                self.assertAlmostEqual(value, 1.0, places=9)

    # {
    #   責務: [test_shading_is_geometric_mean_of_window: 陰影分離の挙動の一項目を確認する]
    #   処理: [テスト用の輝度グリッドに対して関数を呼び、結果を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [None]
    # }
    def test_shading_is_geometric_mean_of_window(self) -> None:
        """陰影が対数輝度の窓平均の指数（幾何平均）と一致することを式で確認する。"""
        shading = estimate_shading([[1.0, 4.0]], radius=0)
        self.assertAlmostEqual(shading[0][0], 1.0, places=9)
        self.assertAlmostEqual(shading[0][1], 4.0, places=9)
        shading_window = estimate_shading([[1.0, 4.0]], radius=1)
        expected = math.exp((math.log(1.0) + math.log(4.0)) / 2)
        self.assertAlmostEqual(shading_window[0][0], expected, places=9)
        self.assertAlmostEqual(shading_window[0][1], expected, places=9)

    # {
    #   責務: [test_zero_luminance_is_kept_through_recomposition: 陰影分離の挙動の一項目を確認する]
    #   処理: [テスト用の輝度グリッドに対して関数を呼び、結果を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [None]
    # }
    def test_zero_luminance_is_kept_through_recomposition(self) -> None:
        """輝度0の画素が陰影経由でも0へ戻ることを確認する。"""
        grid = [[0.0, 0.5], [0.5, 0.5]]
        reflectance, shading = split_reflectance_shading(grid, radius=1)
        self.assertEqual(reflectance[0][0], 0.0)
        self.assertTrue(verify_recomposition(grid, reflectance, shading))

    # {
    #   責務: [test_verify_detects_mismatch: 陰影分離の挙動の一項目を確認する]
    #   処理: [テスト用の輝度グリッドに対して関数を呼び、結果を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [None]
    # }
    def test_verify_detects_mismatch(self) -> None:
        """反射率と陰影を改変すると、許容誤差を超えて検証が失敗することを確認する。"""
        reflectance, shading = split_reflectance_shading(_GRID, radius=1)
        broken = [row[:] for row in reflectance]
        broken[0][0] *= 1.5
        self.assertFalse(verify_recomposition(_GRID, broken, shading))

    # {
    #   責務: [test_recompose_rejects_shape_mismatch: 陰影分離の挙動の一項目を確認する]
    #   処理: [テスト用の輝度グリッドに対して関数を呼び、結果を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [None]
    # }
    def test_recompose_rejects_shape_mismatch(self) -> None:
        """反射率と陰影の形が違う場合にValueErrorになることを確認する。"""
        with self.assertRaises(ValueError):
            recompose_luminance([[1.0, 1.0]], [[1.0]])

    # {
    #   責務: [test_rejects_invalid_luminance: 陰影分離の挙動の一項目を確認する]
    #   処理: [テスト用の輝度グリッドに対して関数を呼び、結果を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [None]
    # }
    def test_rejects_invalid_luminance(self) -> None:
        """空、非長方形、負値、NaN、bool要素を拒否することを確認する。"""
        invalid_grids = [[], [[]], [[0.1, 0.2], [0.3]], [[-0.1]], [[float("nan")]], [[True]]]
        for grid in invalid_grids:
            with self.subTest(grid=grid):
                with self.assertRaises(ValueError):
                    estimate_shading(grid)

    # {
    #   責務: [test_rejects_invalid_radius_and_epsilon: 陰影分離の挙動の一項目を確認する]
    #   処理: [テスト用の輝度グリッドに対して関数を呼び、結果を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [None]
    # }
    def test_rejects_invalid_radius_and_epsilon(self) -> None:
        """radiusとepsilonの不正値を拒否することを確認する。"""
        with self.assertRaises(ValueError):
            estimate_shading(_GRID, radius=-1)
        with self.assertRaises(ValueError):
            estimate_shading(_GRID, radius=True)
        with self.assertRaises(ValueError):
            estimate_shading(_GRID, epsilon=0.0)

    # {
    #   責務: [test_rejects_invalid_tolerance: 陰影分離の挙動の一項目を確認する]
    #   処理: [テスト用の輝度グリッドに対して関数を呼び、結果を検査する]
    #   引数: [self: テストケース]
    #   戻り値: [None]
    # }
    def test_rejects_invalid_tolerance(self) -> None:
        """許容誤差が負値の場合にValueErrorになることを確認する。"""
        reflectance, shading = split_reflectance_shading(_GRID, radius=1)
        with self.assertRaises(ValueError):
            verify_recomposition(_GRID, reflectance, shading, tolerance=-1.0)


if __name__ == "__main__":
    unittest.main()
