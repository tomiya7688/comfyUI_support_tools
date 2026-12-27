"""Tests for the pixel retouch pure logic (1px edits, palette list, palette reduction)."""

import unittest

from src.comfyui_support_tools.shared.pixel_art_core import PixelGrid
from src.comfyui_support_tools.shared.pixel_retouch_core import (
    PixelEdit,
    apply_palette,
    apply_pixel_edits,
    list_palette,
    reduce_palette,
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
# 責務: [ PixelEditTest: PixelEditの生成と検証（座標・色）を検証する ]
# フィールド: [ なし ]
# }
class PixelEditTest(unittest.TestCase):
    # {
    # 責務: [ test_valid_edit_is_frozen_with_tuple_color: 正しい置換指示が不変で色がtupleになることを確認する ]
    # 処理: [ 1: 色をlistで指定して生成する, 2: 色がtupleになることを確認する, 3: 再代入が拒否されることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_valid_edit_is_frozen_with_tuple_color(self) -> None:
        edit = PixelEdit(x=1, y=2, color=[10, 20, 30, 255])  # type: ignore[arg-type]
        self.assertEqual(edit.color, (10, 20, 30, 255))
        with self.assertRaises(AttributeError):
            edit.x = 5  # type: ignore[misc]

    # {
    # 責務: [ test_invalid_coordinates_are_rejected: 負値・bool・非整数の座標が拒否されることを確認する ]
    # 処理: [ 1: 各不正座標でPixelEditを生成する, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_coordinates_are_rejected(self) -> None:
        for x, y in ((-1, 0), (0, -1), (True, 0), (0, 1.5)):
            with self.subTest(x=x, y=y):
                with self.assertRaises(ValueError):
                    PixelEdit(x=x, y=y, color=_R)  # type: ignore[arg-type]

    # {
    # 責務: [ test_invalid_color_is_rejected: 不正なチャンネル数・範囲の色が拒否されることを確認する ]
    # 処理: [ 1: 3要素、256、負値の色でPixelEditを生成する, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_color_is_rejected(self) -> None:
        for color in ((1, 2, 3), (256, 0, 0, 255), (-1, 0, 0, 255)):
            with self.subTest(color=color):
                with self.assertRaises(ValueError):
                    PixelEdit(x=0, y=0, color=color)  # type: ignore[arg-type]


# {
# 責務: [ ApplyPixelEditsTest: apply_pixel_editsの1px置換・拒否条件を検証する ]
# フィールド: [ なし ]
# }
class ApplyPixelEditsTest(unittest.TestCase):
    # {
    # 責務: [ test_single_pixel_is_replaced_and_others_kept: 指定1画素だけが置換され他は変わらないことを確認する ]
    # 処理: [ 1: 2x2グリッドの(1,0)を置換する, 2: 行優先の位置だけ変わることを確認する, 3: 元のグリッドが変わらないことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_single_pixel_is_replaced_and_others_kept(self) -> None:
        original = _grid(2, 2, [_R, _G, _B, _W])
        result = apply_pixel_edits(original, [PixelEdit(x=1, y=0, color=_T)])
        self.assertEqual(result.pixels, (_R, _T, _B, _W))
        self.assertEqual(original.pixels, (_R, _G, _B, _W))

    # {
    # 責務: [ test_multiple_edits_apply_in_any_order: 複数の異なる座標の置換が順序によらず適用されることを確認する ]
    # 処理: [ 1: 逆順の2件の編集を適用する, 2: 両方の画素が置き換わることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_multiple_edits_apply_in_any_order(self) -> None:
        original = _grid(2, 2, [_R, _G, _B, _W])
        edits = [PixelEdit(x=1, y=1, color=_R), PixelEdit(x=0, y=0, color=_W)]
        result = apply_pixel_edits(original, edits)
        self.assertEqual(result.pixels, (_W, _G, _B, _R))

    # {
    # 責務: [ test_empty_edits_return_equal_grid: 編集が空なら同じ内容のグリッドを返すことを確認する ]
    # 処理: [ 1: 空の編集列を適用する, 2: 寸法と画素が元と一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_edits_return_equal_grid(self) -> None:
        original = _grid(2, 1, [_R, _G])
        result = apply_pixel_edits(original, [])
        self.assertEqual(result, original)

    # {
    # 責務: [ test_out_of_grid_is_rejected: グリッド外の座標が拒否されることを確認する ]
    # 処理: [ 1: 幅を超える座標、高さを超える座標で適用する, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_grid_is_rejected(self) -> None:
        original = _grid(2, 2, [_R, _G, _B, _W])
        with self.assertRaises(ValueError):
            apply_pixel_edits(original, [PixelEdit(x=2, y=0, color=_T)])
        with self.assertRaises(ValueError):
            apply_pixel_edits(original, [PixelEdit(x=0, y=2, color=_T)])

    # {
    # 責務: [ test_duplicate_coordinates_are_rejected: 同一座標への重複指定が拒否されることを確認する ]
    # 処理: [ 1: 同じ座標を2回含む編集列を適用する, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_coordinates_are_rejected(self) -> None:
        original = _grid(2, 2, [_R, _G, _B, _W])
        edits = [PixelEdit(x=0, y=0, color=_G), PixelEdit(x=0, y=0, color=_B)]
        with self.assertRaises(ValueError):
            apply_pixel_edits(original, edits)

    # {
    # 責務: [ test_non_edit_item_is_rejected: PixelEdit以外の要素が拒否されることを確認する ]
    # 処理: [ 1: タプルを含む編集列を適用する, 2: TypeErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_non_edit_item_is_rejected(self) -> None:
        original = _grid(1, 1, [_R])
        with self.assertRaises(TypeError):
            apply_pixel_edits(original, [(0, 0, _G)])  # type: ignore[list-item]


# {
# 責務: [ ListPaletteTest: list_paletteの順序と透明・alphaの扱いを検証する ]
# フィールド: [ なし ]
# }
class ListPaletteTest(unittest.TestCase):
    # {
    # 責務: [ test_sorted_by_count_then_rgb: 色が出現数の降順、同数はRGBの昇順で並ぶことを確認する ]
    # 処理: [ 1: 出現数の異なる色を含むグリッドから一覧を作る, 2: 期待順と一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_sorted_by_count_then_rgb(self) -> None:
        grid = _grid(2, 3, [_B, _R, _B, _G, _R, _W])
        self.assertEqual(
            list_palette(grid), ((0, 0, 255), (255, 0, 0), (0, 255, 0), (255, 255, 255))
        )

    # {
    # 責務: [ test_transparent_and_alpha_handling: 透明画素を除外し、alphaが違う同RGBは別色として数えないことを確認する ]
    # 処理: [ 1: 透明画素と半透明の画素を含むグリッドを作る, 2: 不透明画素のRGBだけが一覧に出ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_transparent_and_alpha_handling(self) -> None:
        grid = _grid(3, 1, [_T, (255, 0, 0, 128), _R])
        self.assertEqual(list_palette(grid), ((255, 0, 0),))

    # {
    # 責務: [ test_no_opaque_returns_empty: 不透明画素が無い場合に空の一覧になることを確認する ]
    # 処理: [ 1: 全透明のグリッドで一覧を作る, 2: 空tupleになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_no_opaque_returns_empty(self) -> None:
        self.assertEqual(list_palette(_grid(1, 2, [_T, _T])), ())


# {
# 責務: [ ReducePaletteTest: reduce_paletteの上限・alpha保持・拒否を検証する ]
# フィールド: [ なし ]
# }
class ReducePaletteTest(unittest.TestCase):
    # {
    # 責務: [ test_none_keeps_colors: 上限None（制限なし）で色が変わらないことを確認する ]
    # 処理: [ 1: 3色のグリッドを上限Noneで縮減する, 2: 画素が変わらないことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_none_keeps_colors(self) -> None:
        grid = _grid(3, 1, [_R, _G, _B])
        self.assertEqual(reduce_palette(grid, None), grid)

    # {
    # 責務: [ test_reduces_to_limit_and_keeps_alpha: 上限以内に縮減され、alphaと透明画素が保たれることを確認する ]
    # 処理: [ 1: 不透明4色と透明画素を含むグリッドを上限2で縮減する, 2: 不透明色が2色以内になることを確認する, 3: 透明画素と寸法が保たれることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_reduces_to_limit_and_keeps_alpha(self) -> None:
        grid = _grid(5, 1, [_R, _G, _B, _W, _T])
        result = reduce_palette(grid, 2)
        opaque = {px[:3] for px in result.pixels if px[3] != 0}
        self.assertLessEqual(len(opaque), 2)
        self.assertEqual(result.pixels[4], _T)
        self.assertEqual((result.width, result.height), (5, 1))
        self.assertTrue(all(px[3] == 255 for px in result.pixels[:4]))

    # {
    # 責務: [ test_invalid_limit_is_rejected: 範囲外の上限が拒否されることを確認する ]
    # 処理: [ 1: 上限0で縮減する, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_limit_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            reduce_palette(_grid(1, 1, [_R]), 0)


# {
# 責務: [ ApplyPaletteTest: apply_paletteの最近色・同距離・透明・拒否を検証する ]
# フィールド: [ なし ]
# }
class ApplyPaletteTest(unittest.TestCase):
    # {
    # 責務: [ test_maps_to_nearest_color_and_keeps_alpha: 各不透明画素が最も近いパレット色に置き換わりalphaが保たれることを確認する ]
    # 処理: [ 1: 赤寄りの色と青寄りの色を含むグリッドを赤と青のパレットで置換する, 2: 最近色とalphaの保持を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_maps_to_nearest_color_and_keeps_alpha(self) -> None:
        grid = _grid(2, 1, [(250, 10, 0, 128), (10, 0, 240, 255)])
        result = apply_palette(grid, [(255, 0, 0), (0, 0, 255)])
        self.assertEqual(result.pixels, ((255, 0, 0, 128), (0, 0, 255, 255)))

    # {
    # 責務: [ test_transparent_pixels_are_kept: 透明画素がパレット適用で変わらないことを確認する ]
    # 処理: [ 1: 透明画素を含むグリッドにパレットを適用する, 2: 透明画素がそのまま残ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_transparent_pixels_are_kept(self) -> None:
        grid = _grid(2, 1, [(7, 8, 9, 0), _G])
        result = apply_palette(grid, [(0, 0, 0)])
        self.assertEqual(result.pixels, ((7, 8, 9, 0), (0, 0, 0, 255)))

    # {
    # 責務: [ test_tie_uses_first_palette_color: 同距離のときパレットの先頭の色が選ばれることを確認する ]
    # 処理: [ 1: 中央の色から等距離の2色で置換する, 2: 先頭の色が選ばれることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_tie_uses_first_palette_color(self) -> None:
        grid = _grid(1, 1, [(100, 0, 0, 255)])
        result = apply_palette(grid, [(0, 0, 0), (200, 0, 0)])
        self.assertEqual(result.pixels, ((0, 0, 0, 255),))

    # {
    # 責務: [ test_empty_or_invalid_palette_is_rejected: 空・不正なパレットが拒否されることを確認する ]
    # 処理: [ 1: 空のパレット、範囲外の色を含むパレットで適用する, 2: ValueErrorになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_or_invalid_palette_is_rejected(self) -> None:
        grid = _grid(1, 1, [_R])
        with self.assertRaises(ValueError):
            apply_palette(grid, [])
        with self.assertRaises(ValueError):
            apply_palette(grid, [(256, 0, 0)])

    # {
    # 責務: [ test_input_grid_is_not_changed: 適用前後で入力グリッドが変わらないことを確認する ]
    # 処理: [ 1: 元のグリッドにパレットを適用する, 2: 元の画素列が変わらないことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_input_grid_is_not_changed(self) -> None:
        grid = _grid(2, 1, [_R, _G])
        apply_palette(grid, [(0, 0, 0)])
        self.assertEqual(grid.pixels, (_R, _G))


if __name__ == "__main__":
    unittest.main()
