from __future__ import annotations

import unittest

from comfyui_support_tools.shared.body_retouch_region_normalizer import (
    MAX_EDIT_MARGIN_PX,
    RetouchRegionError,
    normalize_retouch_region,
)
from comfyui_support_tools.shared.contracts.body_retouch_region import (
    PixelPoint,
    PixelRect,
    RegionShape,
    RetouchEditMode,
    RetouchRegionSpec,
)

_W = 100
_H = 200


# {
#   責務: [BodyRetouchRegionNormalizerTests: 編集範囲の検証と正規化の決定的な計算を検証する]
#   フィールド: [なし: 各testで範囲の入力を作る]
# }
class BodyRetouchRegionNormalizerTests(unittest.TestCase):
    # {
    #   責務: [rect_spec: 矩形の編集範囲の入力を作る]
    #   処理: [1: 矩形の範囲を指定したRetouchRegionSpecを作る]
    #   引数: [self: テストcase, rect: 矩形範囲, margin: 余白（画素）]
    #   戻り値: [RetouchRegionSpec: 矩形の入力]
    # }
    def rect_spec(self, rect, margin=0, character_id="char-1"):
        return RetouchRegionSpec(
            mode=RetouchEditMode.FREE_INSTRUCTION,
            shape=RegionShape.RECTANGLE,
            character_id=character_id,
            rect=rect,
            edit_margin_px=margin,
        )

    # {
    #   責務: [test_reversed_rect_is_ordered: 逆向きの矩形の座標を大小順に揃えることを確認する]
    #   処理: [1: 逆向きの矩形を正規化する, 2: 左上と右下の座標が揃うことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_reversed_rect_is_ordered(self):
        region = normalize_retouch_region(
            self.rect_spec(PixelRect(left=60, top=80, right=10, bottom=20)), _W, _H
        )
        self.assertEqual(region.target_rect, PixelRect(left=10, top=20, right=60, bottom=80))
        self.assertEqual(region.target_points, ())

    # {
    #   責務: [test_rect_is_clipped_to_image: 画像の外へはみ出す矩形が画像内へ切り詰められることを確認する]
    #   処理: [1: 画像をはみ出す矩形を正規化する, 2: 画像の範囲に切り詰められることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_rect_is_clipped_to_image(self):
        region = normalize_retouch_region(
            self.rect_spec(PixelRect(left=-30, top=150, right=500, bottom=900)), _W, _H
        )
        self.assertEqual(region.target_rect, PixelRect(left=0, top=150, right=100, bottom=200))

    # {
    #   責務: [test_rect_outside_image_is_rejected: 画像の外にあって面積が残らない矩形を拒否することを確認する]
    #   処理: [1: 画像の外の矩形を正規化し、例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_rect_outside_image_is_rejected(self):
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(
                self.rect_spec(PixelRect(left=200, top=0, right=300, bottom=10)), _W, _H
            )

    # {
    #   責務: [test_zero_area_rect_is_rejected: 面積が0の矩形を拒否することを確認する]
    #   処理: [1: 幅が0の矩形を正規化し、例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_zero_area_rect_is_rejected(self):
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(
                self.rect_spec(PixelRect(left=5, top=5, right=5, bottom=50)), _W, _H
            )

    # {
    #   責務: [test_margin_expands_allowed_area_only: 余白が編集許可範囲だけを広げ、対象範囲は変えないことを確認する]
    #   処理: [1: 余白付きで正規化する, 2: 対象範囲が変わらないことを確認する, 3: 編集許可範囲が余白分広がり画像内に収まることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_margin_expands_allowed_area_only(self):
        region = normalize_retouch_region(
            self.rect_spec(PixelRect(left=10, top=10, right=20, bottom=20), margin=15), _W, _H
        )
        self.assertEqual(region.target_rect, PixelRect(left=10, top=10, right=20, bottom=20))
        self.assertEqual(region.edit_allowed_rect, PixelRect(left=0, top=0, right=35, bottom=35))

    # {
    #   責務: [test_invalid_margin_is_rejected: 負数と上限超過の余白を拒否することを確認する]
    #   処理: [1: 負の余白で例外になることを確認する, 2: 上限超過の余白で例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_invalid_margin_is_rejected(self):
        rect = PixelRect(left=10, top=10, right=20, bottom=20)
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(self.rect_spec(rect, margin=-1), _W, _H)
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(self.rect_spec(rect, margin=MAX_EDIT_MARGIN_PX + 1), _W, _H)

    # {
    #   責務: [test_polygon_removes_duplicates_and_uses_bounding_box: 多角形の閉じ点と重複を除き、外接矩形を対象範囲にすることを確認する]
    #   処理: [1: 閉じ点と連続重複を含む多角形を正規化する, 2: 重複が除かれた頂点列を確認する, 3: 外接矩形が対象範囲になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_polygon_removes_duplicates_and_uses_bounding_box(self):
        points = (
            PixelPoint(10, 10),
            PixelPoint(10, 10),
            PixelPoint(40, 10),
            PixelPoint(40, 30),
            PixelPoint(10, 30),
            PixelPoint(10, 10),
        )
        spec = RetouchRegionSpec(
            mode=RetouchEditMode.STRUCTURED,
            shape=RegionShape.POLYGON,
            character_id="char-1",
            polygon=points,
        )
        region = normalize_retouch_region(spec, _W, _H)
        self.assertEqual(
            region.target_points,
            (PixelPoint(10, 10), PixelPoint(40, 10), PixelPoint(40, 30), PixelPoint(10, 30)),
        )
        self.assertEqual(region.target_rect, PixelRect(left=10, top=10, right=40, bottom=30))
        self.assertEqual(region.mode, RetouchEditMode.STRUCTURED)

    # {
    #   責務: [test_polygon_points_are_clipped: 画像外の頂点が画像内へ切り詰められることを確認する]
    #   処理: [1: 画像外の頂点を含む多角形を正規化する, 2: 頂点が画像内へ切り詰められることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_polygon_points_are_clipped(self):
        spec = RetouchRegionSpec(
            mode=RetouchEditMode.FREE_INSTRUCTION,
            shape=RegionShape.POLYGON,
            character_id="char-1",
            polygon=(PixelPoint(-5, 0), PixelPoint(50, -9), PixelPoint(120, 60)),
        )
        region = normalize_retouch_region(spec, _W, _H)
        self.assertEqual(
            region.target_points,
            (PixelPoint(0, 0), PixelPoint(50, 0), PixelPoint(100, 60)),
        )

    # {
    #   責務: [test_polygon_entirely_outside_image_is_rejected: 画像と重ならない多角形を頂点の切り詰めより前に拒否することを確認する]
    #   処理: [1: 画像の外にある三角形を正規化し、例外になることを確認する, 2: 画像の左上の外側にある三角形でも例外になることを確認する, 3: 頂点が1点だけ画像内にある三角形は重なりがあるため受理されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_polygon_entirely_outside_image_is_rejected(self):
        outside = RetouchRegionSpec(
            mode=RetouchEditMode.FREE_INSTRUCTION,
            shape=RegionShape.POLYGON,
            character_id="char-1",
            polygon=(PixelPoint(-10, 1), PixelPoint(1, -10), PixelPoint(-10, -10)),
        )
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(outside, _W, _H)
        far_outside = RetouchRegionSpec(
            mode=RetouchEditMode.FREE_INSTRUCTION,
            shape=RegionShape.POLYGON,
            character_id="char-1",
            polygon=(PixelPoint(150, 10), PixelPoint(160, 10), PixelPoint(160, 20)),
        )
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(far_outside, _W, _H)
        # 頂点のうち1点だけが画像の内側にあり、画像と重なる面積がある場合は従来どおり受理する
        partly_inside = RetouchRegionSpec(
            mode=RetouchEditMode.FREE_INSTRUCTION,
            shape=RegionShape.POLYGON,
            character_id="char-1",
            polygon=(PixelPoint(-10, 5), PixelPoint(20, 5), PixelPoint(-10, 60)),
        )
        region = normalize_retouch_region(partly_inside, _W, _H)
        self.assertEqual(region.target_rect.left, 0)

    # {
    #   責務: [test_polygon_too_few_or_collinear_is_rejected: 3点未満と一直線の多角形を拒否することを確認する]
    #   処理: [1: 2点の多角形で例外になることを確認する, 2: 一直線上の3点で例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_polygon_too_few_or_collinear_is_rejected(self):
        two_points = RetouchRegionSpec(
            mode=RetouchEditMode.STRUCTURED,
            shape=RegionShape.POLYGON,
            character_id="char-1",
            polygon=(PixelPoint(1, 1), PixelPoint(5, 5)),
        )
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(two_points, _W, _H)
        collinear = RetouchRegionSpec(
            mode=RetouchEditMode.STRUCTURED,
            shape=RegionShape.POLYGON,
            character_id="char-1",
            polygon=(PixelPoint(1, 1), PixelPoint(5, 5), PixelPoint(9, 9)),
        )
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(collinear, _W, _H)

    # {
    #   責務: [test_shape_and_field_mismatch_is_rejected: 形状と入力欄の組み合わせの誤りを拒否することを確認する]
    #   処理: [1: 矩形の形状で矩形が無い場合に例外になることを確認する, 2: 多角形の形状で矩形が指定された場合に例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_shape_and_field_mismatch_is_rejected(self):
        missing_rect = RetouchRegionSpec(
            mode=RetouchEditMode.FREE_INSTRUCTION,
            shape=RegionShape.RECTANGLE,
            character_id="char-1",
        )
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(missing_rect, _W, _H)
        mixed = RetouchRegionSpec(
            mode=RetouchEditMode.FREE_INSTRUCTION,
            shape=RegionShape.POLYGON,
            character_id="char-1",
            rect=PixelRect(left=0, top=0, right=5, bottom=5),
            polygon=(PixelPoint(1, 1), PixelPoint(5, 5), PixelPoint(9, 1)),
        )
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(mixed, _W, _H)

    # {
    #   責務: [test_character_id_and_image_size_are_validated: 空の対象キャラクターと不正な画像サイズを拒否することを確認する]
    #   処理: [1: 空白だけのキャラクターIDで例外になることを確認する, 2: 0の画像幅で例外になることを確認する, 3: 整数でない座標で例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_character_id_and_image_size_are_validated(self):
        rect = PixelRect(left=0, top=0, right=5, bottom=5)
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(self.rect_spec(rect, character_id="   "), _W, _H)
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(self.rect_spec(rect), 0, _H)
        with self.assertRaises(RetouchRegionError):
            normalize_retouch_region(
                self.rect_spec(PixelRect(left=0.5, top=0, right=5, bottom=5)), _W, _H
            )

    # {
    #   責務: [test_normalization_is_deterministic: 同じ入力から毎回同じ結果が得られることを確認する]
    #   処理: [1: 同じ入力を2回正規化する, 2: 結果が等しいことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: [None: 検証のみ]
    # }
    def test_normalization_is_deterministic(self):
        spec = self.rect_spec(PixelRect(left=60, top=80, right=10, bottom=20), margin=4)
        self.assertEqual(
            normalize_retouch_region(spec, _W, _H),
            normalize_retouch_region(spec, _W, _H),
        )


if __name__ == "__main__":
    unittest.main()
