"""Tests for the Semantic Erase Retouch stage 2 pure mask and bounds computations."""

import unittest

from src.comfyui_support_tools.shared.semantic_erase_core import MaskSpec, RectRange
from src.comfyui_support_tools.shared.semantic_erase_mask import (
    MAX_DILATION_RADIUS,
    clip_rect_to_image,
    compute_dilation_radius,
    dilate_mask,
    exclude_protected_pixels,
    mask_from_rows,
)


# {
# 責務: [ _single_pixel_mask: テスト用に指定座標だけ前景の二値マスクを作る ]
# 処理: [ 1: 全画素を偽で埋める, 2: 指定座標だけを真にする ]
# 引数: [ width: 横幅, height: 縦幅, points: 前景にする (x, y) の列 ]
# 戻り値: [ MaskSpec: 作成したマスク ]
# }
def _mask_with(width: int, height: int, points: list[tuple[int, int]]) -> MaskSpec:
    bits = [False] * (width * height)
    for x, y in points:
        bits[y * width + x] = True
    return MaskSpec(width=width, height=height, bits=tuple(bits))


# {
# 責務: [ ClipRectTest: clip_rect_to_image の画像内への切り詰めを検証する ]
# フィールド: [ なし ]
# }
class ClipRectTest(unittest.TestCase):
    # {
    # 責務: [ test_inside_rect_is_unchanged: 画像内に収まる矩形が変わらないことを検証する ]
    # 処理: [ 1: 画像内の矩形を切り詰める, 2: 同じ矩形が返ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_inside_rect_is_unchanged(self) -> None:
        rect = RectRange(2, 3, 10, 12)
        self.assertEqual(clip_rect_to_image(rect, 20, 20), rect)

    # {
    # 責務: [ test_partly_outside_is_clipped: 画像からはみ出した部分が切り落とされることを検証する ]
    # 処理: [ 1: 右下がはみ出す矩形を切り詰める, 2: 画像の右下端で止まることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_partly_outside_is_clipped(self) -> None:
        self.assertEqual(
            clip_rect_to_image(RectRange(5, 5, 40, 30), 20, 10),
            RectRange(5, 5, 20, 10),
        )

    # {
    # 責務: [ test_negative_origin_is_clipped_to_zero: 負の座標を含む矩形が0で切り詰められることを検証する ]
    # 処理: [ 1: 左上が負の矩形を作る, 2: 切り詰め後に左上が0になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_negative_origin_is_clipped_to_zero(self) -> None:
        self.assertEqual(
            clip_rect_to_image(RectRange(0, 0, 4, 4), 10, 10),
            RectRange(0, 0, 4, 4),
        )

    # {
    # 責務: [ test_fully_outside_returns_none: 画像外の矩形が None になることを検証する ]
    # 処理: [ 1: 画像の右側に完全に外れた矩形を切り詰める, 2: None が返ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_fully_outside_returns_none(self) -> None:
        self.assertIsNone(clip_rect_to_image(RectRange(30, 0, 40, 5), 20, 20))

    # {
    # 責務: [ test_rejects_invalid_input: 不正な矩形と画像寸法が拒否されることを検証する ]
    # 処理: [ 1: 矩形でない値を渡す, 2: 画像寸法が0の場合を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_input(self) -> None:
        with self.assertRaises(ValueError):
            clip_rect_to_image((0, 0, 1, 1), 10, 10)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            clip_rect_to_image(RectRange(0, 0, 1, 1), 0, 10)


# {
# 責務: [ MaskFromRowsTest: mask_from_rows の変換と拒否を検証する ]
# フィールド: [ なし ]
# }
class MaskFromRowsTest(unittest.TestCase):
    # {
    # 責務: [ test_converts_rows_to_row_major_mask: 行列の値が行優先の二値マスクになることを検証する ]
    # 処理: [ 1: 0と1と真偽値の行を変換する, 2: 寸法と前景の外接矩形を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_converts_rows_to_row_major_mask(self) -> None:
        mask = mask_from_rows([[0, 1, 0], [False, True, True]])
        self.assertEqual((mask.width, mask.height), (3, 2))
        self.assertEqual(mask.bounding_box(), RectRange(1, 0, 3, 2))

    # {
    # 責務: [ test_rejects_ragged_and_bad_values: 行の長さの不揃いと仕様外の画素が拒否されることを検証する ]
    # 処理: [ 1: 行の長さが違う入力を拒否する, 2: 値が2の画素を拒否する, 3: 小数の画素を拒否する, 4: 空の入力を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_ragged_and_bad_values(self) -> None:
        with self.assertRaises(ValueError):
            mask_from_rows([[1, 0], [1]])
        with self.assertRaises(ValueError):
            mask_from_rows([[1, 2]])
        with self.assertRaises(ValueError):
            mask_from_rows([[1.0, 0.0]])  # type: ignore[list-item]
        with self.assertRaises(ValueError):
            mask_from_rows([])


# {
# 責務: [ DilationRadiusTest: compute_dilation_radius の膨張量の計算を検証する ]
# フィールド: [ なし ]
# }
class DilationRadiusTest(unittest.TestCase):
    # {
    # 責務: [ test_tight_is_zero: tight 段階では膨張しないことを検証する ]
    # 処理: [ 1: 大きな矩形で tight の膨張量を求める, 2: 0が返ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_tight_is_zero(self) -> None:
        self.assertEqual(compute_dilation_radius(RectRange(0, 0, 100, 100), "tight"), 0)

    # {
    # 責務: [ test_scales_with_short_side: 膨張量が対象の短辺に比例することを検証する ]
    # 処理: [ 1: 短辺100の矩形で normal と expanded を求める, 2: 10 と 25 になることを確認する, 3: 長辺だけが違う矩形で同じ値になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_scales_with_short_side(self) -> None:
        self.assertEqual(compute_dilation_radius(RectRange(0, 0, 100, 100), "normal"), 10)
        self.assertEqual(compute_dilation_radius(RectRange(0, 0, 100, 100), "expanded"), 25)
        self.assertEqual(compute_dilation_radius(RectRange(0, 0, 400, 100), "normal"), 10)

    # {
    # 責務: [ test_minimum_and_cap: 小さい対象の最小値と大きい対象の上限が効くことを検証する ]
    # 処理: [ 1: 短辺3の矩形で normal を求め1になることを確認する, 2: 非常に大きい矩形で上限に収まることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_minimum_and_cap(self) -> None:
        self.assertEqual(compute_dilation_radius(RectRange(0, 0, 3, 3), "normal"), 1)
        self.assertEqual(
            compute_dilation_radius(RectRange(0, 0, 2000, 2000), "expanded"),
            MAX_DILATION_RADIUS,
        )

    # {
    # 責務: [ test_rejects_unknown_level: 仕様外の段階と矩形以外の値が拒否されることを検証する ]
    # 処理: [ 1: 未知の段階を渡す, 2: 矩形でない値を渡す ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_unknown_level(self) -> None:
        with self.assertRaises(ValueError):
            compute_dilation_radius(RectRange(0, 0, 10, 10), "huge")
        with self.assertRaises(ValueError):
            compute_dilation_radius((0, 0, 10, 10), "normal")  # type: ignore[arg-type]


# {
# 責務: [ DilateMaskTest: dilate_mask の正方形膨張と境界の扱いを検証する ]
# フィールド: [ なし ]
# }
class DilateMaskTest(unittest.TestCase):
    # {
    # 責務: [ test_radius_zero_is_identity: 半径0で同じマスクが返ることを検証する ]
    # 処理: [ 1: 半径0で膨張させる, 2: 元と同じ画素列であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_radius_zero_is_identity(self) -> None:
        mask = _mask_with(5, 5, [(2, 2)])
        self.assertEqual(dilate_mask(mask, 0).bits, mask.bits)

    # {
    # 責務: [ test_single_pixel_becomes_square: 1画素が半径1で3x3の正方形になることを検証する ]
    # 処理: [ 1: 中央の1画素を半径1で膨張させる, 2: 前景が3x3の外接矩形になり画素数が9であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_single_pixel_becomes_square(self) -> None:
        dilated = dilate_mask(_mask_with(5, 5, [(2, 2)]), 1)
        self.assertEqual(dilated.bounding_box(), RectRange(1, 1, 4, 4))
        self.assertEqual(sum(dilated.bits), 9)

    # {
    # 責務: [ test_clipped_at_image_border: 画像の端では画像外へ広がらず寸法が保たれることを検証する ]
    # 処理: [ 1: 左上隅の1画素を半径2で膨張させる, 2: 寸法が変わらず前景が左上の角に収まることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_clipped_at_image_border(self) -> None:
        dilated = dilate_mask(_mask_with(4, 3, [(0, 0)]), 2)
        self.assertEqual((dilated.width, dilated.height), (4, 3))
        self.assertEqual(dilated.bounding_box(), RectRange(0, 0, 3, 3))

    # {
    # 責務: [ test_expands_non_square_mask_row_major: 非正方形の画像で行優先の並びが正しいことを検証する ]
    # 処理: [ 1: 横長の画像の右端1画素を半径1で膨張させる, 2: 前景の外接矩形と画素数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_expands_non_square_mask_row_major(self) -> None:
        dilated = dilate_mask(_mask_with(6, 2, [(5, 1)]), 1)
        self.assertEqual(dilated.bounding_box(), RectRange(4, 0, 6, 2))
        self.assertEqual(sum(dilated.bits), 4)

    # {
    # 責務: [ test_rejects_invalid_radius: 範囲外・整数でない半径が拒否されることを検証する ]
    # 処理: [ 1: 負の半径を拒否する, 2: 上限超えを拒否する, 3: boolを拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_radius(self) -> None:
        mask = _mask_with(3, 3, [(1, 1)])
        with self.assertRaises(ValueError):
            dilate_mask(mask, -1)
        with self.assertRaises(ValueError):
            dilate_mask(mask, MAX_DILATION_RADIUS + 1)
        with self.assertRaises(ValueError):
            dilate_mask(mask, True)  # type: ignore[arg-type]


# {
# 責務: [ ExcludeProtectedTest: exclude_protected_pixels の画素単位の除外を検証する ]
# フィールド: [ なし ]
# }
class ExcludeProtectedTest(unittest.TestCase):
    # {
    # 責務: [ test_removes_only_overlapping_pixels: 保護された画素だけが消去マスクから外れることを検証する ]
    # 処理: [ 1: 2画素の消去マスクと1画素の保護マスクを作る, 2: 重なった画素だけ外れることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_removes_only_overlapping_pixels(self) -> None:
        erase = _mask_with(3, 1, [(0, 0), (1, 0)])
        keep = _mask_with(3, 1, [(1, 0)])
        result = exclude_protected_pixels(erase, keep)
        self.assertEqual(result.bits, (True, False, False))

    # {
    # 責務: [ test_rejects_size_mismatch: 寸法の違う保護マスクが拒否されることを検証する ]
    # 処理: [ 1: 寸法が異なる2つのマスクを渡す, 2: 例外になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_size_mismatch(self) -> None:
        with self.assertRaises(ValueError):
            exclude_protected_pixels(_mask_with(2, 2, [(0, 0)]), _mask_with(3, 2, [(0, 0)]))


# {
# 責務: [ DilateThenProtectTest: 膨張させたマスクから保護画素を除く一連の流れを検証する ]
# フィールド: [ なし ]
# }
class DilateThenProtectTest(unittest.TestCase):
    # {
    # 責務: [ test_dilated_halo_stops_at_protected_pixels: 膨張で広がった縁が保護画素の手前で止まることを検証する ]
    # 処理: [ 1: 中央の消去画素を膨張させる, 2: 右隣の保護画素を除く, 3: 保護側が残らず、他の方向は広がったままであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_dilated_halo_stops_at_protected_pixels(self) -> None:
        erase = _mask_with(5, 3, [(2, 1)])
        keep = _mask_with(5, 3, [(3, 1)])
        result = exclude_protected_pixels(dilate_mask(erase, 1), keep)
        self.assertFalse(result.bits[1 * 5 + 3])
        self.assertTrue(result.bits[0 * 5 + 1])
        self.assertEqual(sum(result.bits), 8)


if __name__ == "__main__":
    unittest.main()
