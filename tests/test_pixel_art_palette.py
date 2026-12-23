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


class NormalizePaletteTest(unittest.TestCase):
    def test_removes_duplicates_and_keeps_order(self) -> None:
        self.assertEqual(
            normalize_palette([(1, 2, 3), (4, 5, 6), (1, 2, 3)]),
            ((1, 2, 3), (4, 5, 6)),
        )

    def test_rejects_empty_palette(self) -> None:
        with self.assertRaises(ValueError):
            normalize_palette([])

    def test_rejects_invalid_colors(self) -> None:
        for bad in ([(256, 0, 0)], [(-1, 0, 0)], [(True, 0, 0)], [(1, 2)], [(1.0, 2, 3)]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    normalize_palette(bad)

    def test_rejects_too_many_colors(self) -> None:
        too_many = [(i, 0, 0) for i in range(257)]
        with self.assertRaises(ValueError):
            normalize_palette(too_many)


class CountOpaqueColorsTest(unittest.TestCase):
    def test_counts_distinct_opaque_rgb_and_ignores_transparent(self) -> None:
        grid = _grid(2, 2, [_R, _R, _T, (255, 0, 0, 128)])
        # 同じRGBはアルファが違っても1色として数える。透明は数えない
        self.assertEqual(count_opaque_colors(grid), 1)

    def test_all_transparent_is_zero(self) -> None:
        self.assertEqual(count_opaque_colors(_grid(1, 2, [_T, (9, 9, 9, 0)])), 0)


class ExtractPaletteTest(unittest.TestCase):
    def test_within_limit_returns_colors_in_first_appearance_order(self) -> None:
        grid = _grid(2, 2, [_B, _R, _B, _G])
        self.assertEqual(extract_palette(grid, 8), ((0, 0, 255), (255, 0, 0), (0, 255, 0)))

    def test_quantized_palette_never_exceeds_limit(self) -> None:
        pixels = [(i * 16, (i * 37) % 256, (i * 91) % 256, 255) for i in range(16)]
        grid = _grid(4, 4, pixels)
        palette = extract_palette(grid, 4)
        self.assertLessEqual(len(palette), 4)
        self.assertGreater(len(palette), 0)

    def test_matches_colors_of_existing_limit_palette(self) -> None:
        pixels = [(i * 20, 255 - i * 20, (i * 50) % 256, 255) for i in range(12)]
        grid = _grid(3, 4, pixels)
        quantized = limit_palette(grid, 3)
        expected = {(px[0], px[1], px[2]) for px in quantized.pixels}
        self.assertEqual(set(extract_palette(grid, 3)), expected)

    def test_is_deterministic(self) -> None:
        pixels = [(i * 13 % 256, i * 29 % 256, i * 47 % 256, 255) for i in range(20)]
        grid = _grid(4, 5, pixels)
        self.assertEqual(extract_palette(grid, 5), extract_palette(grid, 5))

    def test_rejects_none_and_out_of_range_limit(self) -> None:
        grid = _grid(1, 1, [_R])
        for bad in (None, 0, 257, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    extract_palette(grid, bad)


class ValidateColorCountTest(unittest.TestCase):
    def test_passes_within_limit_and_none(self) -> None:
        grid = _grid(2, 1, [_R, _G])
        validate_color_count(grid, 2)
        validate_color_count(grid, None)

    def test_raises_when_over_limit(self) -> None:
        grid = _grid(3, 1, [_R, _G, _B])
        with self.assertRaises(ValueError):
            validate_color_count(grid, 2)

    def test_transparent_pixels_do_not_count(self) -> None:
        grid = _grid(3, 1, [_R, _T, _T])
        validate_color_count(grid, 1)


class MapToPaletteTest(unittest.TestCase):
    def test_maps_each_pixel_to_nearest_palette_color(self) -> None:
        grid = _grid(3, 1, [(250, 10, 5, 255), (5, 240, 10, 255), (10, 10, 250, 200)])
        out = map_to_palette(grid, [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
        self.assertEqual(out.pixels, ((255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 200)))

    def test_result_uses_only_palette_colors(self) -> None:
        palette = [(20, 20, 20), (200, 180, 160), (90, 120, 200)]
        pixels = [(i * 17 % 256, i * 31 % 256, i * 59 % 256, 255) for i in range(16)]
        out = map_to_palette(_grid(4, 4, pixels), palette)
        used = {(px[0], px[1], px[2]) for px in out.pixels}
        self.assertTrue(used <= set(palette))

    def test_keeps_transparent_pixels_and_alpha(self) -> None:
        grid = _grid(2, 1, [_T, (250, 0, 0, 77)])
        out = map_to_palette(grid, [(255, 0, 0)])
        self.assertEqual(out.pixels[0], _T)
        self.assertEqual(out.pixels[1], (255, 0, 0, 77))

    def test_tie_uses_first_palette_color(self) -> None:
        out = map_to_palette(_grid(1, 1, [_W]), [(255, 255, 255), (255, 255, 255)])
        self.assertEqual(out.pixels, ((255, 255, 255, 255),))

    def test_does_not_mutate_input(self) -> None:
        grid = _grid(1, 1, [(250, 0, 0, 255)])
        map_to_palette(grid, [(0, 0, 0)])
        self.assertEqual(grid.pixels, ((250, 0, 0, 255),))

    def test_rejects_invalid_palette(self) -> None:
        with self.assertRaises(ValueError):
            map_to_palette(_grid(1, 1, [_R]), [])


if __name__ == "__main__":
    unittest.main()
