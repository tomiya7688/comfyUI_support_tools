"""Tests for deterministic dataset classification labels."""

import unittest

from src.comfyui_support_tools.shared.dataset_classification_labels import (
    BACKGROUND_BRIGHT,
    BACKGROUND_DARK,
    BACKGROUND_MID,
    BRIGHTNESS_BRIGHT_MIN,
    BRIGHTNESS_DARK_MAX,
    SATURATION_HIGH_MIN,
    SATURATION_LOW_MAX,
    STYLE_MONOCHROME,
    STYLE_STANDARD,
    STYLE_VIVID,
    DatasetClassificationLabels,
    classify_dataset_labels,
)

# 有彩色の代表色（彩度の高い画像を想定）
_VIVID_COLORS = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
# 無彩色の代表色（グレースケール画像を想定）
_GRAY_COLORS = [(0, 0, 0), (128, 128, 128), (255, 255, 255)]


# {
#   責務: [DatasetClassificationLabelsTest: 軸ラベル決定の決定性・検証・閾値境界を確認する]
#   フィールド: [なし: テストクラスは状態を持たない]
#   処理: [同一入力の再現性、範囲外と空の拒否、明暗と彩度の想定ラベル、閾値境界を検証する]
# }
class DatasetClassificationLabelsTest(unittest.TestCase):
    # {
    #   責務: [test_same_input_returns_same_output: 同一入力で同一の結果が返ることを確認する]
    #   処理: [1: 同じ入力で2回呼ぶ 2: 結果が等しいことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_returns_same_output(self) -> None:
        first = classify_dataset_labels(_VIVID_COLORS, 0.5, 0.8)
        second = classify_dataset_labels(_VIVID_COLORS, 0.5, 0.8)
        self.assertEqual(first, second)
        self.assertIsInstance(first, DatasetClassificationLabels)

    # {
    #   責務: [test_empty_colors_are_rejected: 空の代表色リストを拒否することを確認する]
    #   処理: [空リストを渡し、ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_colors_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            classify_dataset_labels([], 0.5, 0.5)

    # {
    #   責務: [test_out_of_range_colors_are_rejected: RGB値が0〜255の範囲外なら拒否することを確認する]
    #   処理: [負の値と256を含む色をそれぞれ渡し、ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_out_of_range_colors_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            classify_dataset_labels([(-1, 0, 0)], 0.5, 0.5)
        with self.assertRaises(ValueError):
            classify_dataset_labels([(0, 256, 0)], 0.5, 0.5)

    # {
    #   責務: [test_malformed_colors_are_rejected: RGBの形式が不正な色を拒否することを確認する]
    #   処理: [3要素でない色、小数の値、bool値を渡し、ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_malformed_colors_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            classify_dataset_labels([(0, 0)], 0.5, 0.5)  # type: ignore[list-item]
        with self.assertRaises(ValueError):
            classify_dataset_labels([(0.5, 0, 0)], 0.5, 0.5)  # type: ignore[list-item]
        with self.assertRaises(ValueError):
            classify_dataset_labels([(True, 0, 0)], 0.5, 0.5)  # type: ignore[list-item]

    # {
    #   責務: [test_out_of_range_summary_is_rejected: 要約値が0.0〜1.0の範囲外または非数なら拒否することを確認する]
    #   処理: [明暗と彩度にそれぞれ範囲外、NaN、bool、文字列を渡し、ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_out_of_range_summary_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            classify_dataset_labels(_VIVID_COLORS, -0.01, 0.5)
        with self.assertRaises(ValueError):
            classify_dataset_labels(_VIVID_COLORS, 0.5, 1.01)
        with self.assertRaises(ValueError):
            classify_dataset_labels(_VIVID_COLORS, float("nan"), 0.5)
        with self.assertRaises(ValueError):
            classify_dataset_labels(_VIVID_COLORS, 0.5, True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            classify_dataset_labels(_VIVID_COLORS, "0.5", 0.5)  # type: ignore[arg-type]

    # {
    #   責務: [test_dark_and_bright_background_labels: 明暗の高低で background 軸が想定ラベルになることを確認する]
    #   処理: [暗い要約値と明るい要約値で dark と bright が返ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_dark_and_bright_background_labels(self) -> None:
        dark = classify_dataset_labels(_VIVID_COLORS, 0.1, 0.5)
        bright = classify_dataset_labels(_VIVID_COLORS, 0.9, 0.5)
        self.assertEqual(dark.background, BACKGROUND_DARK)
        self.assertEqual(bright.background, BACKGROUND_BRIGHT)

    # {
    #   責務: [test_saturation_style_labels: 彩度の高低で style 軸が想定ラベルになることを確認する]
    #   処理: [彩度の高い要約値で vivid、低い要約値で monochrome、中間で standard が返ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_saturation_style_labels(self) -> None:
        self.assertEqual(classify_dataset_labels(_VIVID_COLORS, 0.5, 0.9).style, STYLE_VIVID)
        self.assertEqual(classify_dataset_labels(_VIVID_COLORS, 0.5, 0.05).style, STYLE_MONOCHROME)
        self.assertEqual(classify_dataset_labels(_VIVID_COLORS, 0.5, 0.4).style, STYLE_STANDARD)

    # {
    #   責務: [test_gray_palette_is_monochrome: 全て無彩色の代表色は彩度に関係なく monochrome になることを確認する]
    #   処理: [無彩色の代表色と高い彩度要約値を渡し、style が monochrome になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_gray_palette_is_monochrome(self) -> None:
        labels = classify_dataset_labels(_GRAY_COLORS, 0.5, 0.9)
        self.assertEqual(labels.style, STYLE_MONOCHROME)

    # {
    #   責務: [test_brightness_boundary_values: 明暗の閾値ちょうどの値が正しい側に入ることを確認する]
    #   処理: [暗い閾値の直下と直上、明るい閾値の直下と直上で background を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_brightness_boundary_values(self) -> None:
        below_dark = classify_dataset_labels(_VIVID_COLORS, BRIGHTNESS_DARK_MAX - 1e-9, 0.5)
        at_dark = classify_dataset_labels(_VIVID_COLORS, BRIGHTNESS_DARK_MAX, 0.5)
        below_bright = classify_dataset_labels(_VIVID_COLORS, BRIGHTNESS_BRIGHT_MIN - 1e-9, 0.5)
        at_bright = classify_dataset_labels(_VIVID_COLORS, BRIGHTNESS_BRIGHT_MIN, 0.5)
        self.assertEqual(below_dark.background, BACKGROUND_DARK)
        self.assertEqual(at_dark.background, BACKGROUND_MID)
        self.assertEqual(below_bright.background, BACKGROUND_MID)
        self.assertEqual(at_bright.background, BACKGROUND_BRIGHT)

    # {
    #   責務: [test_saturation_boundary_values: 彩度の閾値ちょうどの値が正しい側に入ることを確認する]
    #   処理: [低い閾値の直下と直上、高い閾値の直下と直上で style を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_saturation_boundary_values(self) -> None:
        below_low = classify_dataset_labels(_VIVID_COLORS, 0.5, SATURATION_LOW_MAX - 1e-9)
        at_low = classify_dataset_labels(_VIVID_COLORS, 0.5, SATURATION_LOW_MAX)
        below_high = classify_dataset_labels(_VIVID_COLORS, 0.5, SATURATION_HIGH_MIN - 1e-9)
        at_high = classify_dataset_labels(_VIVID_COLORS, 0.5, SATURATION_HIGH_MIN)
        self.assertEqual(below_low.style, STYLE_MONOCHROME)
        self.assertEqual(at_low.style, STYLE_STANDARD)
        self.assertEqual(below_high.style, STYLE_STANDARD)
        self.assertEqual(at_high.style, STYLE_VIVID)

    # {
    #   責務: [test_range_endpoints_are_accepted: 要約値の0.0と1.0が有効な入力として受け付けられることを確認する]
    #   処理: [0.0と1.0の要約値で例外が出ないことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_range_endpoints_are_accepted(self) -> None:
        low = classify_dataset_labels(_VIVID_COLORS, 0.0, 0.0)
        high = classify_dataset_labels(_VIVID_COLORS, 1.0, 1.0)
        self.assertEqual(low.background, BACKGROUND_DARK)
        self.assertEqual(high.background, BACKGROUND_BRIGHT)


if __name__ == "__main__":
    unittest.main()
