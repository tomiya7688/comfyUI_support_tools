"""Tests for the deterministic palette logic of Image to Pixel Art (stage 2)."""

import unittest

from src.comfyui_support_tools.shared.pixel_art_core import PixelGrid, limit_palette
from src.comfyui_support_tools.shared.pixel_art_palette import (
    count_opaque_colors,
    extract_palette,
    map_to_palette,
    normalize_palette,
    validate_color_count,
)

_R = (255, 0, 0, 255)
_G = (0, 255, 0, 255)
_B = (0, 0, 255, 255)
_W = (255, 255, 255, 255)
_T = (0, 0, 0, 0)


# {
# 責務: [ _grid: テスト用に幅・高さ・画素列からPixelGridを作る ]
# 処理: [ 1: 画素列をtupleにする, 2: PixelGridを作る ]
# 引数: [ width: 横幅, height: 縦幅, pixels: 行優先のRGBA画素列 ]
# 戻り値: [ PixelGrid: 作成したグリッド ]
# }
def _grid(width: int, height: int, pixels: list) -> PixelGrid:
    return PixelGrid(width=width, height=height, pixels=tuple(pixels))


# {
# 責務: [ NormalizePaletteTest: normalize_paletteの入力検証と重複除去を検証する ]
# フィールド: []
# }
class NormalizePaletteTest(unittest.TestCase):
    # {
    # 責務: [ test_removes_duplicates_and_keeps_order: 重複を除き初出順を保つことを確認する ]
    # 処理: [ 1: 重複を含むRGB一覧を正規化する, 2: 重複を除いた初出順の結果と一致することを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_removes_duplicates_and_keeps_order(self) -> None:
        self.assertEqual(
            normalize_palette([(1, 2, 3), (4, 5, 6), (1, 2, 3)]),
            ((1, 2, 3), (4, 5, 6)),
        )

    # {
    # 責務: [ test_rejects_empty_palette: 空のパレットをValueErrorで拒否することを確認する ]
    # 処理: [ 1: 空の一覧を正規化する, 2: ValueErrorが送出されることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_rejects_empty_palette(self) -> None:
        with self.assertRaises(ValueError):
            normalize_palette([])

    # {
    # 責務: [ test_rejects_invalid_colors: 不正な色をValueErrorで拒否することを確認する ]
    # 処理: [ 1: 不正な色を1つずつsubTestで渡す, 2: 各色でValueErrorが送出されることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_rejects_invalid_colors(self) -> None:
        for bad in ([(256, 0, 0)], [(-1, 0, 0)], [(True, 0, 0)], [(1, 2)], [(1.0, 2, 3)]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    normalize_palette(bad)

    # {
    # 責務: [ test_rejects_too_many_colors: 257色以上のパレットをValueErrorで拒否することを確認する ]
    # 処理: [ 1: 257色の一覧を作る, 2: ValueErrorが送出されることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_rejects_too_many_colors(self) -> None:
        too_many = [(i, 0, 0) for i in range(257)]
        with self.assertRaises(ValueError):
            normalize_palette(too_many)


# {
# 責務: [ CountOpaqueColorsTest: count_opaque_colorsが透明画素を除いた不透明RGBの色数を返すことを検証する ]
# フィールド: []
# }
class CountOpaqueColorsTest(unittest.TestCase):
    # {
    # 責務: [ test_counts_distinct_opaque_rgb_and_ignores_transparent: 同一RGBをアルファ違いでも1色と数え、透明を数えないことを確認する ]
    # 処理: [ 1: RGBが同じで不透明度が違う画素と透明画素を含むグリッドを作る, 2: 不透明の異なるRGBが1色として数えられることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_counts_distinct_opaque_rgb_and_ignores_transparent(self) -> None:
        grid = _grid(2, 2, [_R, _R, _T, (255, 0, 0, 128)])
        # 同じRGBはアルファが違っても1色として数える。透明は数えない
        self.assertEqual(count_opaque_colors(grid), 1)

    # {
    # 責務: [ test_all_transparent_is_zero: 全画素が透明のとき色数が0になることを確認する ]
    # 処理: [ 1: 全て透明な画素のグリッドを作る, 2: 色数が0になることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_all_transparent_is_zero(self) -> None:
        self.assertEqual(count_opaque_colors(_grid(1, 2, [_T, (9, 9, 9, 0)])), 0)


# {
# 責務: [ ExtractPaletteTest: extract_paletteの色抽出・上限・決定性を検証する ]
# フィールド: []
# }
class ExtractPaletteTest(unittest.TestCase):
    # {
    # 責務: [ test_within_limit_returns_colors_in_first_appearance_order: 上限内では初出順の色を返すことを確認する ]
    # 処理: [ 1: 上限より少ない色数のグリッドを作る, 2: 初出順の色一覧と一致することを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_within_limit_returns_colors_in_first_appearance_order(self) -> None:
        grid = _grid(2, 2, [_B, _R, _B, _G])
        self.assertEqual(extract_palette(grid, 8), ((0, 0, 255), (255, 0, 0), (0, 255, 0)))

    # {
    # 責務: [ test_quantized_palette_never_exceeds_limit: 量子化後の色数が上限を超えないことを確認する ]
    # 処理: [ 1: 16画素のグリッドから上限4で抽出する, 2: 色数が1以上4以下であることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_quantized_palette_never_exceeds_limit(self) -> None:
        pixels = [(i * 16, (i * 37) % 256, (i * 91) % 256, 255) for i in range(16)]
        grid = _grid(4, 4, pixels)
        palette = extract_palette(grid, 4)
        self.assertLessEqual(len(palette), 4)
        self.assertGreater(len(palette), 0)

    # {
    # 責務: [ test_matches_colors_of_existing_limit_palette: 既存のlimit_paletteと同じ色集合になることを確認する ]
    # 処理: [ 1: 既存のlimit_paletteで量子化する, 2: 抽出した色集合が量子化結果の色集合と一致することを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_matches_colors_of_existing_limit_palette(self) -> None:
        pixels = [(i * 20, 255 - i * 20, (i * 50) % 256, 255) for i in range(12)]
        grid = _grid(3, 4, pixels)
        quantized = limit_palette(grid, 3)
        expected = {(px[0], px[1], px[2]) for px in quantized.pixels}
        self.assertEqual(set(extract_palette(grid, 3)), expected)

    # {
    # 責務: [ test_is_deterministic: 同じ入力で同じ結果になることを確認する ]
    # 処理: [ 1: 同じグリッドから2回抽出する, 2: 2回の結果が一致することを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_is_deterministic(self) -> None:
        pixels = [(i * 13 % 256, i * 29 % 256, i * 47 % 256, 255) for i in range(20)]
        grid = _grid(4, 5, pixels)
        self.assertEqual(extract_palette(grid, 5), extract_palette(grid, 5))

    # {
    # 責務: [ test_rejects_none_and_out_of_range_limit: None・範囲外・boolの上限をValueErrorで拒否することを確認する ]
    # 処理: [ 1: 不正な上限を1つずつsubTestで渡す, 2: 各上限でValueErrorが送出されることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_rejects_none_and_out_of_range_limit(self) -> None:
        grid = _grid(1, 1, [_R])
        for bad in (None, 0, 257, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    extract_palette(grid, bad)


# {
# 責務: [ ValidateColorCountTest: validate_color_countの色数上限の判定を検証する ]
# フィールド: []
# }
class ValidateColorCountTest(unittest.TestCase):
    # {
    # 責務: [ test_passes_within_limit_and_none: 上限内とNoneでは例外にならないことを確認する ]
    # 処理: [ 1: 2色のグリッドを作る, 2: 上限2とNoneで検証し例外が出ないことを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_passes_within_limit_and_none(self) -> None:
        grid = _grid(2, 1, [_R, _G])
        validate_color_count(grid, 2)
        validate_color_count(grid, None)

    # {
    # 責務: [ test_raises_when_over_limit: 上限超過でValueErrorになることを確認する ]
    # 処理: [ 1: 3色のグリッドを作る, 2: 上限2で検証しValueErrorが送出されることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_raises_when_over_limit(self) -> None:
        grid = _grid(3, 1, [_R, _G, _B])
        with self.assertRaises(ValueError):
            validate_color_count(grid, 2)

    # {
    # 責務: [ test_transparent_pixels_do_not_count: 透明画素は色数に含めないことを確認する ]
    # 処理: [ 1: 不透明1色と透明画素を含むグリッドを作る, 2: 上限1で検証し例外が出ないことを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_transparent_pixels_do_not_count(self) -> None:
        grid = _grid(3, 1, [_R, _T, _T])
        validate_color_count(grid, 1)


# {
# 責務: [ MapToPaletteTest: map_to_paletteの最近色への写像を検証する ]
# フィールド: []
# }
class MapToPaletteTest(unittest.TestCase):
    # {
    # 責務: [ test_maps_each_pixel_to_nearest_palette_color: 各画素が最も近いパレット色に写ることを確認する ]
    # 処理: [ 1: 3画素のグリッドと原色のパレットを用意する, 2: 各画素の写像結果が期待値と一致することを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_maps_each_pixel_to_nearest_palette_color(self) -> None:
        grid = _grid(3, 1, [(250, 10, 5, 255), (5, 240, 10, 255), (10, 10, 250, 200)])
        out = map_to_palette(grid, [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
        self.assertEqual(out.pixels, ((255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 200)))

    # {
    # 責務: [ test_result_uses_only_palette_colors: 結果の色がパレットの色だけになることを確認する ]
    # 処理: [ 1: 16画素のグリッドを3色のパレットへ写像する, 2: 使われた色がパレットの部分集合であることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_result_uses_only_palette_colors(self) -> None:
        palette = [(20, 20, 20), (200, 180, 160), (90, 120, 200)]
        pixels = [(i * 17 % 256, i * 31 % 256, i * 59 % 256, 255) for i in range(16)]
        out = map_to_palette(_grid(4, 4, pixels), palette)
        used = {(px[0], px[1], px[2]) for px in out.pixels}
        self.assertTrue(used <= set(palette))

    # {
    # 責務: [ test_keeps_transparent_pixels_and_alpha: 透明画素とアルファ値が保持されることを確認する ]
    # 処理: [ 1: 透明画素と半透明画素を含むグリッドを用意する, 2: 透明画素はそのまま、半透明画素はRGBのみ写りアルファが保持されることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_keeps_transparent_pixels_and_alpha(self) -> None:
        grid = _grid(2, 1, [_T, (250, 0, 0, 77)])
        out = map_to_palette(grid, [(255, 0, 0)])
        self.assertEqual(out.pixels[0], _T)
        self.assertEqual(out.pixels[1], (255, 0, 0, 77))

    # {
    # 責務: [ test_tie_uses_first_palette_color: 距離が同じ場合は先頭のパレット色を使うことを確認する ]
    # 処理: [ 1: 同一色が2つあるパレットへ写像する, 2: 先頭の色が選ばれることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_tie_uses_first_palette_color(self) -> None:
        out = map_to_palette(_grid(1, 1, [_W]), [(255, 255, 255), (255, 255, 255)])
        self.assertEqual(out.pixels, ((255, 255, 255, 255),))

    # {
    # 責務: [ test_does_not_mutate_input: 入力グリッドが変更されないことを確認する ]
    # 処理: [ 1: グリッドを写像する, 2: 元のグリッドの画素が変わらないことを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_does_not_mutate_input(self) -> None:
        grid = _grid(1, 1, [(250, 0, 0, 255)])
        map_to_palette(grid, [(0, 0, 0)])
        self.assertEqual(grid.pixels, ((250, 0, 0, 255),))

    # {
    # 責務: [ test_rejects_invalid_palette: 空のパレットをValueErrorで拒否することを確認する ]
    # 処理: [ 1: 空のパレットで写像する, 2: ValueErrorが送出されることを確認する ]
    # 引数: []
    # 戻り値: [ None: 戻り値なし。検証の失敗はunittestが報告する ]
    # }
    def test_rejects_invalid_palette(self) -> None:
        with self.assertRaises(ValueError):
            map_to_palette(_grid(1, 1, [_R]), [])


if __name__ == "__main__":
    unittest.main()
