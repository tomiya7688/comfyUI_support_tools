"""Tests for the deterministic block reduction of Image to Pixel Art (stage 1)."""

import unittest

from src.comfyui_support_tools.shared.pixel_art_block_reduce import (
    REDUCTION_METHODS,
    ReductionSpec,
    reduce_grid,
)
from src.comfyui_support_tools.shared.pixel_art_core import PixelGrid, downsample_grid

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
# 責務: [ ReductionSpecTest: ReductionSpecの受け付けと拒否を検証する ]
# フィールド: [ なし ]
# }
class ReductionSpecTest(unittest.TestCase):
    # {
    # 責務: [ test_accepts_bounds_and_methods: 許容範囲の端と全方式が受け付けられることを検証する ]
    # 処理: [ 1: 最小と最大のサイズでspecを作る, 2: 各方式でspecを作る ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_accepts_bounds_and_methods(self) -> None:
        self.assertEqual(ReductionSpec(8, 8).method, "average")
        self.assertEqual(ReductionSpec(256, 256).width, 256)
        for method in REDUCTION_METHODS:
            self.assertEqual(ReductionSpec(16, 16, method).method, method)

    # {
    # 責務: [ test_rejects_out_of_range_size: 範囲外・型不正の目標サイズが拒否されることを検証する ]
    # 処理: [ 1: 範囲外の値と不正な型をそれぞれspecに渡す, 2: ValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_out_of_range_size(self) -> None:
        for width, height in ((7, 8), (8, 7), (257, 8), (8, 257), (True, 8), (8, 8.5)):
            with self.subTest(width=width, height=height):
                with self.assertRaises(ValueError):
                    ReductionSpec(width, height)

    # {
    # 責務: [ test_rejects_unknown_method: 許容外の縮約方式が拒否されることを検証する ]
    # 処理: [ 1: 未知の方式でspecを作る, 2: ValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_unknown_method(self) -> None:
        with self.assertRaises(ValueError):
            ReductionSpec(8, 8, "nearest")


# {
# 責務: [ ReduceGridTest: reduce_gridの縮約結果・透明の扱い・決定性を検証する ]
# フィールド: [ なし ]
# }
class ReduceGridTest(unittest.TestCase):
    # {
    # 責務: [ test_block_average_of_opaque_colors: 不透明画素のブロック平均が丸めて求まることを検証する ]
    # 処理: [ 1: 左上2x2ブロックがR,G,B,Wの16x16グリッドを作る, 2: 8x8へ縮約する, 3: 左上セルが平均色になり、他のセルは影響を受けないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_block_average_of_opaque_colors(self) -> None:
        pixels = [_R] * 256
        # 左上の2x2ブロック（元の (0,0),(1,0),(0,1),(1,1)）をR,G,B,Wにする
        pixels[0], pixels[1], pixels[16], pixels[17] = _R, _G, _B, _W
        grid = _grid(16, 16, pixels)
        out = reduce_grid(grid, ReductionSpec(8, 8))
        self.assertEqual((out.width, out.height, len(out.pixels)), (8, 8, 64))
        self.assertEqual(out.at(0, 0), (128, 128, 128, 255))
        self.assertEqual(out.at(1, 0), _R)

    # {
    # 責務: [ test_transparent_pixels_do_not_tint_color: 透明画素のRGB値が平均色に混ざらず、アルファだけが平均されることを検証する ]
    # 処理: [ 1: 左上2x2ブロックを不透明の赤1画素とRGBを持つ透明3画素にする, 2: 8x8へ縮約する, 3: 赤のままアルファが平均（64）になることを確認する, 4: 全透明ブロックが透明になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_transparent_pixels_do_not_tint_color(self) -> None:
        dirty = (10, 20, 30, 0)
        pixels = [_T] * 256
        pixels[0], pixels[1], pixels[16], pixels[17] = _R, dirty, dirty, dirty
        grid = _grid(16, 16, pixels)
        out = reduce_grid(grid, ReductionSpec(8, 8))
        # アルファ合計255を4画素で平均すると64、色はアルファ重みにより赤のまま
        self.assertEqual(out.at(0, 0), (255, 0, 0, 64))
        self.assertEqual(out.at(1, 1), (0, 0, 0, 0))

    # {
    # 責務: [ test_all_transparent_block_is_transparent: 全画素が透明のブロックが透明になることを検証する ]
    # 処理: [ 1: 全透明で色値の付いた16x16グリッドを作る, 2: 8x8へ縮約する, 3: 全画素が透明であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_all_transparent_block_is_transparent(self) -> None:
        grid = _grid(16, 16, [(9, 9, 9, 0)] * 256)
        out = reduce_grid(grid, ReductionSpec(8, 8))
        self.assertTrue(all(px == (0, 0, 0, 0) for px in out.pixels))

    # {
    # 責務: [ test_reduces_to_target_cells: 元の左右の色が目標の左右セルへ対応することを検証する ]
    # 処理: [ 1: 左8列が赤、右8列が青の16x16グリッドを作る, 2: 8x8へ縮約する, 3: 目標の左側が赤、右側が青になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_reduces_to_target_cells(self) -> None:
        rows = []
        for _ in range(16):
            rows.extend([_R] * 8 + [_B] * 8)
        grid = _grid(16, 16, rows)
        out = reduce_grid(grid, ReductionSpec(8, 8))
        self.assertEqual(out.at(0, 0), _R)
        self.assertEqual(out.at(3, 7), _R)
        self.assertEqual(out.at(4, 0), _B)
        self.assertEqual(out.at(7, 7), _B)

    # {
    # 責務: [ test_majority_delegates_to_downsample: majority指定が既存の代表色縮約と同じ結果になることを検証する ]
    # 処理: [ 1: 4x4の任意グリッドを作る, 2: majorityで縮約する, 3: downsample_gridの結果と一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_majority_delegates_to_downsample(self) -> None:
        pixels = [_R, _G, _B, _W] * 4
        grid = _grid(4, 4, pixels)
        out = reduce_grid(grid, ReductionSpec(8, 8, "majority"))
        self.assertEqual(out, downsample_grid(grid, 8, 8))

    # {
    # 責務: [ test_same_input_gives_same_result: 同じ入力と指定で毎回同じ結果になることを検証する ]
    # 処理: [ 1: 同じグリッドと指定で2回縮約する, 2: 結果が一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_result(self) -> None:
        grid = _grid(3, 5, [(i * 7 % 256, i * 13 % 256, i * 29 % 256, 255) for i in range(15)])
        spec = ReductionSpec(8, 8)
        self.assertEqual(reduce_grid(grid, spec), reduce_grid(grid, spec))

    # {
    # 責務: [ test_input_is_not_modified: 縮約によって入力グリッドが変化しないことを検証する ]
    # 処理: [ 1: 入力の画素列を保存する, 2: 縮約する, 3: 入力の画素列が変わっていないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_input_is_not_modified(self) -> None:
        grid = _grid(2, 2, [_R, _G, _B, _W])
        before = grid.pixels
        reduce_grid(grid, ReductionSpec(8, 8))
        self.assertEqual(grid.pixels, before)


if __name__ == "__main__":
    unittest.main()
