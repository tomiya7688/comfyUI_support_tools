"""Tests for the Style Analyzer stage-1 pure feature functions."""

import unittest

import numpy as np

from src.comfyui_support_tools.shared.style_features import (
    compute_style_features,
    select_style_features,
)


# {
# 責務: [ _flat_image: 単色のRGB画像を作る ]
# 処理: [ 1: 指定色で全画素を埋める ]
# 引数: [ size: 1辺の画素数, color: RGBの3値 ]
# 戻り値: [ np.ndarray: (size, size, 3)のuint8配列 ]
# }
def _flat_image(size: int, color: tuple[int, int, int]) -> np.ndarray:
    image = np.zeros((size, size, 3), dtype=np.uint8)
    image[:, :] = color
    return image


# {
# 責務: [ _checkerboard: 白黒の市松模様（強い線の塊）を作る ]
# 処理: [ 1: 画素の位置の偶奇で白か黒かを決める ]
# 引数: [ size: 1辺の画素数 ]
# 戻り値: [ np.ndarray: (size, size)のuint8配列 ]
# }
def _checkerboard(size: int) -> np.ndarray:
    ys, xs = np.indices((size, size))
    return np.where((ys + xs) % 2 == 0, 0, 255).astype(np.uint8)


# {
# 責務: [ _gradient: 横方向に緩やかに変化するグレースケール画像を作る ]
# 処理: [ 1: 横位置に比例した輝度を入れる ]
# 引数: [ size: 1辺の画素数 ]
# 戻り値: [ np.ndarray: (size, size)のuint8配列 ]
# }
def _gradient(size: int) -> np.ndarray:
    row = np.linspace(0, 255, size).astype(np.uint8)
    return np.tile(row, (size, 1))


# {
# 責務: [ compute_style_features の描画特徴量の計算結果を検証する ]
# 処理: [ 1: 単色・市松・グラデーション等の既知画像で期待値を確認する, 2: 入力の不正を検出することを確認する ]
# フィールド: [ なし ]
# }
class ComputeStyleFeaturesTest(unittest.TestCase):
    # {
    # 責務: [ 単色画像で線が無く平坦な陰影になることを検証する ]
    # 処理: [ 1: 単色画像の特徴量を計算する, 2: 線・平坦比率・色数・彩度を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_flat_color_image_has_flat_shading_and_no_lines(self):
        features = compute_style_features(_flat_image(16, (200, 120, 60)))
        self.assertEqual(features["line"]["edge_ratio"], 0.0)
        self.assertEqual(features["shading"]["flat_ratio"], 1.0)
        self.assertEqual(features["palette"]["unique_color_ratio"], 1 / (16 * 16))
        self.assertGreater(features["medium"]["saturation_mean"], 0.0)

    # {
    # 責務: [ 市松模様が線の多い画像として検出されることを検証する ]
    # 処理: [ 1: 市松画像の特徴量を計算する, 2: 線比率が高く平坦比率が低いことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_checkerboard_is_detected_as_line_heavy(self):
        features = compute_style_features(_checkerboard(16))
        self.assertGreater(features["line"]["edge_ratio"], 0.9)
        self.assertLess(features["shading"]["flat_ratio"], 0.1)

    # {
    # 責務: [ 滑らかなグラデーションが柔らかい陰影として検出されることを検証する ]
    # 処理: [ 1: グラデーション画像の特徴量を計算する, 2: 柔らかい勾配比率が高く線が無いことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_smooth_gradient_is_soft_shading(self):
        features = compute_style_features(_gradient(64))
        self.assertGreater(features["shading"]["soft_gradient_ratio"], 0.5)
        self.assertEqual(features["line"]["edge_ratio"], 0.0)

    # {
    # 責務: [ グレースケール画像の彩度が0になることを検証する ]
    # 処理: [ 1: グレースケール画像の特徴量を計算する, 2: 彩度が0であることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_grayscale_has_zero_saturation(self):
        features = compute_style_features(_checkerboard(8))
        self.assertEqual(features["medium"]["saturation_mean"], 0.0)

    # {
    # 責務: [ RGBAのアルファが結果に影響しないことを検証する ]
    # 処理: [ 1: 同じRGBのRGB版とRGBA版を比較する, 2: 結果が一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_rgba_alpha_is_ignored(self):
        rgb = _flat_image(8, (10, 200, 30))
        rgba = np.dstack([rgb, np.zeros((8, 8), dtype=np.uint8)])
        self.assertEqual(
            compute_style_features(rgb),
            compute_style_features(rgba),
        )

    # {
    # 責務: [ 全ての特徴量が0〜1に収まることを検証する ]
    # 処理: [ 1: ランダム画像の特徴量を計算する, 2: 全値が0以上1以下であることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_values_are_within_unit_range(self):
        rng = np.random.default_rng(0)
        image = rng.integers(0, 256, size=(24, 24, 3), dtype=np.uint8)
        features = compute_style_features(image)
        for items in features.values():
            for value in items.values():
                self.assertGreaterEqual(value, 0.0)
                self.assertLessEqual(value, 1.0)

    # {
    # 責務: [ 同じ入力に同じ結果を返し、入力を変更しないことを検証する ]
    # 処理: [ 1: 同じ画像で2回計算して比較する, 2: 入力画像が変わらないことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_output_and_input_is_not_modified(self):
        image = _checkerboard(12)
        original = image.copy()
        first = compute_style_features(image)
        second = compute_style_features(image)
        self.assertEqual(first, second)
        np.testing.assert_array_equal(image, original)

    # {
    # 責務: [ 不正な入力でValueErrorになることを検証する ]
    # 処理: [ 1: 型・dtype・次元・辺長が不正な入力を与える, 2: ValueErrorが出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_inputs_raise_value_error(self):
        with self.assertRaises(ValueError):
            compute_style_features([[0, 0, 0]])
        with self.assertRaises(ValueError):
            compute_style_features(np.zeros((8, 8), dtype=np.float32))
        with self.assertRaises(ValueError):
            compute_style_features(np.zeros((8, 8, 2), dtype=np.uint8))
        with self.assertRaises(ValueError):
            compute_style_features(np.zeros((2, 8), dtype=np.uint8))


# {
# 責務: [ select_style_features の閾値による絞り込みを検証する ]
# 処理: [ 1: 閾値の境界と単調性を確認する, 2: 不正な閾値の拒否を確認する ]
# フィールド: [ なし ]
# }
class SelectStyleFeaturesTest(unittest.TestCase):
    # {
    # 責務: [ 閾値以上の項目だけが残ることを検証する ]
    # 処理: [ 1: 境界値を含む特徴量を与える, 2: 閾値以上の項目だけが残ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_threshold_keeps_only_values_at_or_above(self):
        features = {
            "line": {"edge_ratio": 0.5},
            "shading": {"flat_ratio": 0.2},
        }
        self.assertEqual(
            select_style_features(features, 0.5),
            {"line": {"edge_ratio": 0.5}},
        )

    # {
    # 責務: [ 閾値を上げると残る項目が減らないことを検証する ]
    # 処理: [ 1: 低い閾値と高い閾値で絞り込む, 2: 項目数が減らないことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_higher_threshold_keeps_fewer_items(self):
        features = compute_style_features(_checkerboard(16))
        loose = select_style_features(features, 0.0)
        strict = select_style_features(features, 0.95)
        loose_count = sum(len(items) for items in loose.values())
        strict_count = sum(len(items) for items in strict.values())
        self.assertLessEqual(strict_count, loose_count)

    # {
    # 責務: [ 絞り込みが入力辞書を変更しないことを検証する ]
    # 処理: [ 1: 入力辞書を絞り込む, 2: 入力辞書が元のままであることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_input_is_not_modified(self):
        features = {"line": {"edge_ratio": 0.1}}
        select_style_features(features, 0.5)
        self.assertEqual(features, {"line": {"edge_ratio": 0.1}})

    # {
    # 責務: [ 不正な閾値でValueErrorになることを検証する ]
    # 処理: [ 1: 範囲外・bool・負の閾値を与える, 2: ValueErrorが出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_threshold_raises_value_error(self):
        with self.assertRaises(ValueError):
            select_style_features({}, 1.5)
        with self.assertRaises(ValueError):
            select_style_features({}, -0.1)
        with self.assertRaises(ValueError):
            select_style_features({}, True)


if __name__ == "__main__":
    unittest.main()
