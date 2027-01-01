"""Tests for the deterministic pixel retouch core (pixel edit, palette snap, isolated pixel)."""

import unittest

from src.comfyui_support_tools.shared.pixel_art_core import PixelGrid
from src.comfyui_support_tools.shared.pixel_retouch_core import (
    apply_pixel_edits,
    find_isolated_pixels,
    snap_to_palette,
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
# 責務: [ ApplyPixelEditsTest: 1px単位の差し替えの結果と入力不変を検証する ]
# 処理: [ 1: 指定画素だけが変わること、入力が変わらないこと、不正な座標・重複を拒否すること ]
# フィールド: [ なし（unittest.TestCaseを継承するテストクラス） ]
# }
class ApplyPixelEditsTest(unittest.TestCase):
    # {
    # 責務: [ test_replaces_only_specified_pixels: 指定した画素だけが差し替わることを検証する ]
    # 処理: [ 1: 指定位置だけ変わり、入力が変わらないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_replaces_only_specified_pixels(self) -> None:
        grid = _grid(2, 2, [_R, _G, _B, _W])
        out = apply_pixel_edits(grid, [(1, 0, _T), (0, 1, _W)])
        self.assertEqual(out.pixels, (_R, _T, _W, _W))
        self.assertEqual(grid.pixels, (_R, _G, _B, _W))

    # {
    # 責務: [ test_empty_edits_return_same_content: 編集が空のとき内容が変わらないことを検証する ]
    # 処理: [ 1: 空の編集列で画素列が同じになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_edits_return_same_content(self) -> None:
        grid = _grid(1, 2, [_R, _G])
        self.assertEqual(apply_pixel_edits(grid, []).pixels, grid.pixels)

    # {
    # 責務: [ test_out_of_range_coordinate_raises: 範囲外の座標を拒否することを検証する ]
    # 処理: [ 1: 右端外と負の座標でValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_range_coordinate_raises(self) -> None:
        grid = _grid(2, 2, [_R, _G, _B, _W])
        with self.assertRaises(ValueError):
            apply_pixel_edits(grid, [(2, 0, _T)])
        with self.assertRaises(ValueError):
            apply_pixel_edits(grid, [(0, -1, _T)])

    # {
    # 責務: [ test_non_integer_coordinate_raises: boolの座標を拒否することを検証する ]
    # 処理: [ 1: True を横座標にするとValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_integer_coordinate_raises(self) -> None:
        grid = _grid(2, 2, [_R, _G, _B, _W])
        with self.assertRaises(ValueError):
            apply_pixel_edits(grid, [(True, 0, _T)])  # type: ignore[list-item]

    # {
    # 責務: [ test_duplicate_coordinate_raises: 同一座標の重複を拒否することを検証する ]
    # 処理: [ 1: 同じ座標を2回指定するとValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_coordinate_raises(self) -> None:
        grid = _grid(2, 2, [_R, _G, _B, _W])
        with self.assertRaises(ValueError):
            apply_pixel_edits(grid, [(0, 0, _T), (0, 0, _W)])

    # {
    # 責務: [ test_invalid_pixel_channel_raises: 範囲外のチャンネル値を拒否することを検証する ]
    # 処理: [ 1: 256のチャンネル値でValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_pixel_channel_raises(self) -> None:
        grid = _grid(2, 2, [_R, _G, _B, _W])
        with self.assertRaises(ValueError):
            apply_pixel_edits(grid, [(0, 0, (256, 0, 0, 255))])


# {
# 責務: [ SnapToPaletteTest: パレットへの寄せ方・透明・alpha保持・入力不変を検証する ]
# 処理: [ 1: 最も近い色へ寄せること、同距離は先頭の色になること、透明とalphaが保たれること、不正なパレットを拒否すること ]
# フィールド: [ なし（unittest.TestCaseを継承するテストクラス） ]
# }
class SnapToPaletteTest(unittest.TestCase):
    # {
    # 責務: [ test_snaps_to_nearest_palette_color: 最も近いパレット色へ寄ることを検証する ]
    # 処理: [ 1: 各不透明画素が距離最小の色へ置き換わることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_snaps_to_nearest_palette_color(self) -> None:
        grid = _grid(2, 1, [(250, 10, 0, 255), (10, 240, 20, 128)])
        out = snap_to_palette(grid, [(255, 0, 0), (0, 255, 0)])
        self.assertEqual(out.pixels, ((255, 0, 0, 255), (0, 255, 0, 128)))

    # {
    # 責務: [ test_tie_selects_first_palette_color: 同距離のとき先頭の色を選ぶことを検証する ]
    # 処理: [ 1: 等距離の画素が先頭の色になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_tie_selects_first_palette_color(self) -> None:
        # (128,0,128) は赤(255,0,0)と青(0,0,255)から二乗距離が等しいため、先頭の赤になる
        grid = _grid(1, 1, [(128, 0, 128, 255)])
        out = snap_to_palette(grid, [(255, 0, 0), (0, 0, 255)])
        self.assertEqual(out.pixels, ((255, 0, 0, 255),))

    # {
    # 責務: [ test_transparent_pixels_are_kept: 透明画素が寄せの対象外であることを検証する ]
    # 処理: [ 1: alpha 0の画素が元のまま残ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_transparent_pixels_are_kept(self) -> None:
        grid = _grid(2, 1, [_T, (250, 0, 0, 0)])
        out = snap_to_palette(grid, [(0, 255, 0)])
        self.assertEqual(out.pixels, (_T, (250, 0, 0, 0)))

    # {
    # 責務: [ test_same_input_gives_same_output: 同じ入力に同じ結果を返すことを検証する ]
    # 処理: [ 1: 2回の実行結果が一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_output(self) -> None:
        grid = _grid(3, 1, [(100, 100, 100, 255), (200, 50, 50, 255), (30, 30, 200, 255)])
        palette = [(0, 0, 0), (255, 255, 255), (200, 0, 0)]
        self.assertEqual(
            snap_to_palette(grid, palette).pixels, snap_to_palette(grid, palette).pixels
        )

    # {
    # 責務: [ test_input_is_not_modified: 入力グリッドが変更されないことを検証する ]
    # 処理: [ 1: 寄せ処理後も元の画素列が同じことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_input_is_not_modified(self) -> None:
        grid = _grid(1, 1, [(250, 10, 0, 255)])
        snap_to_palette(grid, [(0, 0, 0)])
        self.assertEqual(grid.pixels, ((250, 10, 0, 255),))

    # {
    # 責務: [ test_empty_palette_raises: 空のパレットを拒否することを検証する ]
    # 処理: [ 1: パレットが空のときValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_palette_raises(self) -> None:
        grid = _grid(1, 1, [_R])
        with self.assertRaises(ValueError):
            snap_to_palette(grid, [])

    # {
    # 責務: [ test_invalid_palette_color_raises: 不正なパレット色を拒否することを検証する ]
    # 処理: [ 1: 要素数不足と範囲外の値でValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_palette_color_raises(self) -> None:
        grid = _grid(1, 1, [_R])
        with self.assertRaises(ValueError):
            snap_to_palette(grid, [(0, 0)])
        with self.assertRaises(ValueError):
            snap_to_palette(grid, [(0, 0, 256)])


# {
# 責務: [ FindIsolatedPixelsTest: 孤立画素の検出・透明除外・順序・1x1の扱いを検証する ]
# 処理: [ 1: 4近傍に同色が無い画素を検出すること、同色隣接の画素は除外されること、透明画素は対象外になること、行優先で返ること ]
# フィールド: [ なし（unittest.TestCaseを継承するテストクラス） ]
# }
class FindIsolatedPixelsTest(unittest.TestCase):
    # {
    # 責務: [ test_detects_pixel_without_same_neighbor: 4近傍に同色が無い画素を孤立として検出することを検証する ]
    # 処理: [ 1: 中央の赤だけが孤立として返ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_detects_pixel_without_same_neighbor(self) -> None:
        # 中央の赤は4近傍に赤が無いので孤立
        grid = _grid(3, 3, [_W, _W, _W, _W, _R, _W, _W, _W, _W])
        self.assertEqual(find_isolated_pixels(grid), ((1, 1),))

    # {
    # 責務: [ test_same_color_neighbor_is_not_isolated: 同色の隣接がある画素が孤立しないことを検証する ]
    # 処理: [ 1: 横に並ぶ同色の画素が孤立に含まれないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_color_neighbor_is_not_isolated(self) -> None:
        grid = _grid(2, 1, [_R, _R])
        self.assertEqual(find_isolated_pixels(grid), ())

    # {
    # 責務: [ test_diagonal_only_is_isolated: 斜めの同色が4近傍に数えられないことを検証する ]
    # 処理: [ 1: 斜めだけ同色の画素が孤立として返ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_diagonal_only_is_isolated(self) -> None:
        # 斜めの同色は4近傍ではないため孤立とみなす（4画素とも4近傍に同色が無い）
        grid = _grid(2, 2, [_R, _W, _W, _R])
        self.assertEqual(find_isolated_pixels(grid), ((0, 0), (1, 0), (0, 1), (1, 1)))

    # {
    # 責務: [ test_transparent_pixels_are_excluded: 透明画素が孤立判定の対象外であることを検証する ]
    # 処理: [ 1: alpha 0の画素が結果に含まれないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_transparent_pixels_are_excluded(self) -> None:
        grid = _grid(2, 1, [_T, _R])
        self.assertEqual(find_isolated_pixels(grid), ((1, 0),))

    # {
    # 責務: [ test_single_opaque_pixel_is_isolated: 1x1の不透明画素を孤立とみなすことを検証する ]
    # 処理: [ 1: 隣接が無いため孤立として返ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_single_opaque_pixel_is_isolated(self) -> None:
        self.assertEqual(find_isolated_pixels(_grid(1, 1, [_R])), ((0, 0),))

    # {
    # 責務: [ test_result_is_row_major: 結果が行優先の順序で返ることを検証する ]
    # 処理: [ 1: 孤立画素の並びが行優先になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_result_is_row_major(self) -> None:
        # 上段の赤は横に同色があり孤立しない。下段の2画素だけが孤立する
        grid = _grid(2, 2, [_R, _R, _W, _B])
        self.assertEqual(find_isolated_pixels(grid), ((0, 1), (1, 1)))


if __name__ == "__main__":
    unittest.main()
