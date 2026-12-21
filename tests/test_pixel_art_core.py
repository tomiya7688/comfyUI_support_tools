"""Tests for the deterministic pixel art core (grid, downsample, palette limit)."""

import unittest

from src.comfyui_support_tools.shared.pixel_art_core import (
    SIZE_PRESETS,
    PixelGrid,
    compute_cell_bounds,
    downsample_grid,
    limit_palette,
    validate_grid_size,
    validate_palette_limit,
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
# 責務: [ ValidateGridSizeTest: validate_grid_sizeの受け付け・拒否を検証する ]
# フィールド: [ なし ]
# }
class ValidateGridSizeTest(unittest.TestCase):
    # {
    # 責務: [ test_presets_are_accepted: 標準プリセットが全て受け付けられることを検証する ]
    # 処理: [ 1: 各プリセットを検証する, 2: プリセット一覧を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_presets_are_accepted(self) -> None:
        for side in SIZE_PRESETS:
            validate_grid_size(side, side)
        self.assertEqual(SIZE_PRESETS, (256, 192, 128, 96, 64, 32, 16, 8))

    # {
    # 責務: [ test_custom_size_inside_range_is_accepted: 許容範囲内の任意サイズを受け付けることを検証する ]
    # 処理: [ 1: 24x40を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_custom_size_inside_range_is_accepted(self) -> None:
        validate_grid_size(24, 40)

    # {
    # 責務: [ test_out_of_range_is_rejected: 範囲外のサイズがValueErrorになることを検証する ]
    # 処理: [ 1: 範囲外の組を順に検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_range_is_rejected(self) -> None:
        for width, height in ((7, 8), (8, 7), (257, 8), (8, 300), (0, 0)):
            with self.assertRaises(ValueError):
                validate_grid_size(width, height)

    # {
    # 責務: [ test_non_int_is_rejected: bool・小数がValueErrorになることを検証する ]
    # 処理: [ 1: bool値を検証する, 2: 小数を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_int_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            validate_grid_size(True, 8)
        with self.assertRaises(ValueError):
            validate_grid_size(8.0, 8)


# {
# 責務: [ ValidatePaletteLimitTest: validate_palette_limitの受け付け・拒否を検証する ]
# フィールド: [ なし ]
# }
class ValidatePaletteLimitTest(unittest.TestCase):
    # {
    # 責務: [ test_none_and_range_are_accepted: NoneとLimitの範囲内の整数を受け付けることを検証する ]
    # 処理: [ 1: Noneを検証する, 2: 範囲内の整数を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_none_and_range_are_accepted(self) -> None:
        validate_palette_limit(None)
        validate_palette_limit(1)
        validate_palette_limit(32)

    # {
    # 責務: [ test_invalid_values_are_rejected: 範囲外・型不正の色数がValueErrorになることを検証する ]
    # 処理: [ 1: 不正な値を順に検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_values_are_rejected(self) -> None:
        for value in (0, 257, True, "16"):
            with self.assertRaises(ValueError):
                validate_palette_limit(value)  # type: ignore[arg-type]


# {
# 責務: [ PixelGridTest: PixelGridの整合性検査と読み出しを検証する ]
# フィールド: [ なし ]
# }
class PixelGridTest(unittest.TestCase):
    # {
    # 責務: [ test_pixel_count_must_match_size: 画素数が幅×高さと違うとValueErrorになることを検証する ]
    # 処理: [ 1: 画素数の不一致を作る, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_pixel_count_must_match_size(self) -> None:
        with self.assertRaises(ValueError):
            _grid(2, 2, [_R, _G, _B])

    # {
    # 責務: [ test_channel_out_of_range_is_rejected: チャンネル値256がValueErrorになることを検証する ]
    # 処理: [ 1: 256を含む画素を作る, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_channel_out_of_range_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _grid(1, 1, [(256, 0, 0, 255)])

    # {
    # 責務: [ test_list_input_is_stored_as_tuple_and_at_reads_row_major: リスト入力がtupleになり、atが行優先で読むことを検証する ]
    # 処理: [ 1: リストでPixelGridを作る, 2: pixelsの型を確認する, 3: atの読出し位置を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_list_input_is_stored_as_tuple_and_at_reads_row_major(self) -> None:
        grid = PixelGrid(width=2, height=1, pixels=[_R, _G])  # type: ignore[arg-type]
        self.assertIsInstance(grid.pixels, tuple)
        self.assertEqual(grid.at(1, 0), _G)


# {
# 責務: [ ComputeCellBoundsTest: compute_cell_boundsの区間割当を検証する ]
# フィールド: [ なし ]
# }
class ComputeCellBoundsTest(unittest.TestCase):
    # {
    # 責務: [ test_even_downscale: 256から8への等分割で各セルが32画素になることを検証する ]
    # 処理: [ 1: 区間を求める, 2: 先頭と末尾の区間を確認する, 3: セル数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_even_downscale(self) -> None:
        bounds = compute_cell_bounds(256, 8)
        self.assertEqual(bounds[0], (0, 32))
        self.assertEqual(bounds[-1], (224, 256))
        self.assertEqual(len(bounds), 8)

    # {
    # 責務: [ test_uneven_downscale_covers_every_source_pixel_once: 割り切れない分割でも全画素が1回ずつ覆われることを検証する ]
    # 処理: [ 1: 10から4への区間を求める, 2: 覆われた画素の並びを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_uneven_downscale_covers_every_source_pixel_once(self) -> None:
        bounds = compute_cell_bounds(10, 4)
        covered = [i for start, end in bounds for i in range(start, end)]
        self.assertEqual(covered, list(range(10)))

    # {
    # 責務: [ test_upscale_repeats_source_pixels: 拡大時に各セルが1画素の区間になることを検証する ]
    # 処理: [ 1: 4から8への区間を求める, 2: 各区間の幅を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_upscale_repeats_source_pixels(self) -> None:
        bounds = compute_cell_bounds(4, 8)
        self.assertEqual(len(bounds), 8)
        self.assertTrue(all(end - start == 1 for start, end in bounds))

    # {
    # 責務: [ test_non_positive_length_is_rejected: 長さ0でValueErrorになることを検証する ]
    # 処理: [ 1: 長さ0を指定する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_positive_length_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            compute_cell_bounds(0, 8)


# {
# 責務: [ DownsampleGridTest: downsample_gridの代表色決定を検証する ]
# フィールド: [ なし ]
# }
class DownsampleGridTest(unittest.TestCase):
    # 16x16の元画像を8x8へ縮約すると、各セルは2x2の画素ブロックになる

    # {
    # 責務: [ test_uniform_block_keeps_color: 同色のブロックが同色で縮約されることを検証する ]
    # 処理: [ 1: 16x16の同色グリッドを作る, 2: 8x8へ縮約する, 3: 全画素の色を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_uniform_block_keeps_color(self) -> None:
        out = downsample_grid(_grid(16, 16, [_R] * 256), 8, 8)
        self.assertEqual((out.width, out.height), (8, 8))
        self.assertEqual(set(out.pixels), {_R})

    # {
    # 責務: [ test_majority_within_block: ブロック内の多数色が代表色になることを検証する ]
    # 処理: [ 1: 多数色を含むブロックを作る, 2: 縮約する, 3: 代表色を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_majority_within_block(self) -> None:
        # 左上ブロックは赤3、緑1 → 赤。他のブロックは緑のまま
        pixels = [_G] * 256
        pixels[0], pixels[1], pixels[16] = _R, _R, _R
        out = downsample_grid(_grid(16, 16, pixels), 8, 8)
        self.assertEqual(out.at(0, 0), _R)
        self.assertEqual(out.at(1, 0), _G)

    # {
    # 責務: [ test_tie_prefers_first_occurring_color: 同数のとき先に出現した色が選ばれることを検証する ]
    # 処理: [ 1: 同数のブロックを作る, 2: 縮約する, 3: 先頭色を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_tie_prefers_first_occurring_color(self) -> None:
        # 左上ブロックは緑2、赤2の同数。走査順で先に出現する緑を選ぶ
        pixels = [_R] * 256
        pixels[0], pixels[1], pixels[16], pixels[17] = _G, _R, _G, _R
        out = downsample_grid(_grid(16, 16, pixels), 8, 8)
        self.assertEqual(out.at(0, 0), _G)

    # {
    # 責務: [ test_transparent_pixels_with_different_rgb_are_one_color: RGBが異なる透明画素が1色として数えられることを検証する ]
    # 処理: [ 1: 透明画素を含むブロックを作る, 2: 縮約する, 3: 透明が代表色になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_transparent_pixels_with_different_rgb_are_one_color(self) -> None:
        # 左上ブロックは透明3（RGBは異なる）、赤1 → 透明が勝つ
        pixels = [_R] * 256
        pixels[0], pixels[1], pixels[16] = (1, 2, 3, 0), (9, 9, 9, 0), (1, 1, 1, 0)
        out = downsample_grid(_grid(16, 16, pixels), 8, 8)
        self.assertEqual(out.at(0, 0), _T)

    # {
    # 責務: [ test_output_is_deterministic: 同じ入力から同じ縮約結果が得られることを検証する ]
    # 処理: [ 1: 同じ入力を2回縮約する, 2: 結果が一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_output_is_deterministic(self) -> None:
        pixels = [
            ((x * 37 + y * 11) % 256, (x * 5) % 256, (y * 7) % 256, 255)
            for y in range(16)
            for x in range(16)
        ]
        grid = _grid(16, 16, pixels)
        self.assertEqual(downsample_grid(grid, 8, 8), downsample_grid(grid, 8, 8))


# {
# 責務: [ LimitPaletteTest: limit_paletteの色数制限を検証する ]
# フィールド: [ なし ]
# }
class LimitPaletteTest(unittest.TestCase):
    # {
    # 責務: [ test_none_returns_input_unchanged: 上限Noneで入力がそのまま返ることを検証する ]
    # 処理: [ 1: 上限Noneで量子化する, 2: 同一オブジェクトか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_none_returns_input_unchanged(self) -> None:
        grid = _grid(2, 1, [_R, _G])
        self.assertIs(limit_palette(grid, None), grid)

    # {
    # 責務: [ test_already_within_limit_is_unchanged: 色数が上限以内なら変更されないことを検証する ]
    # 処理: [ 1: 3色を上限3で量子化する, 2: 同一オブジェクトか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_already_within_limit_is_unchanged(self) -> None:
        grid = _grid(3, 1, [_R, _G, _B])
        self.assertIs(limit_palette(grid, 3), grid)

    # {
    # 責務: [ test_reduces_to_limit_and_keeps_alpha: 上限まで減色されalphaが保持されることを検証する ]
    # 処理: [ 1: 4色を上限2で量子化する, 2: 不透明色数を確認する, 3: alphaを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_reduces_to_limit_and_keeps_alpha(self) -> None:
        pixels = [(10, 10, 10, 128), (200, 10, 10, 255), (10, 200, 10, 255), (10, 10, 200, 255)]
        grid = _grid(4, 1, pixels)
        out = limit_palette(grid, 2)
        # 不透明色は上限以内、alphaは元の値のまま
        self.assertLessEqual(len({px[:3] for px in out.pixels if px[3] != 0}), 2)
        self.assertEqual([px[3] for px in out.pixels], [128, 255, 255, 255])

    # {
    # 責務: [ test_transparent_pixels_are_kept_and_not_counted: 透明画素が色数に数えられず残ることを検証する ]
    # 処理: [ 1: 透明画素を含む入力を量子化する, 2: 透明画素が残ることを確認する, 3: 不透明色数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_transparent_pixels_are_kept_and_not_counted(self) -> None:
        pixels = [_T, _R, _G, _B, _W]
        out = limit_palette(_grid(5, 1, pixels), 2)
        self.assertEqual(out.pixels[0], _T)
        self.assertEqual(len({px[:3] for px in out.pixels if px[3] != 0}), 2)

    # {
    # 責務: [ test_single_color_limit: 上限1で1色に減色されることを検証する ]
    # 処理: [ 1: 上限1で量子化する, 2: 色数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_single_color_limit(self) -> None:
        out = limit_palette(_grid(3, 1, [_R, _G, _B]), 1)
        self.assertEqual(len({px[:3] for px in out.pixels}), 1)

    # {
    # 責務: [ test_same_input_gives_same_output: 同じ入力と上限で同じ結果になることを検証する ]
    # 処理: [ 1: 同じ入力を2回量子化する, 2: 結果が一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_output(self) -> None:
        pixels = [((x * 53) % 256, (x * 91) % 256, (x * 17) % 256, 255) for x in range(64)]
        grid = _grid(8, 8, pixels)
        self.assertEqual(limit_palette(grid, 4), limit_palette(grid, 4))

    # {
    # 責務: [ test_input_grid_is_not_modified: 入力グリッドが変更されないことを検証する ]
    # 処理: [ 1: 入力グリッドを量子化する, 2: 入力の画素列が変わらないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_input_grid_is_not_modified(self) -> None:
        pixels = [_R, _G, _B, _W]
        grid = _grid(4, 1, pixels)
        limit_palette(grid, 2)
        self.assertEqual(grid.pixels, tuple(pixels))


if __name__ == "__main__":
    unittest.main()
