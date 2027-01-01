"""Tests for the pure conversion plan of the pixel art core (#377 stage 2)."""

import dataclasses
import unittest

from src.comfyui_support_tools.shared.pixel_art_core import SIZE_PRESETS, PixelGrid
from src.comfyui_support_tools.shared.pixel_art_plan import (
    PLAN_STEPS,
    ConversionPlan,
    apply_conversion_plan,
    build_conversion_plan,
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
# 責務: [ BuildConversionPlanTest: 変換計画の作成と検証を確認する ]
# フィールド: [ なし ]
# }
class BuildConversionPlanTest(unittest.TestCase):
    # {
    # 責務: [ test_presets_and_unlimited_palette_are_accepted: 全プリセットと色数無制限の計画が作れることを検証する ]
    # 処理: [ 1: 各プリセットで計画を作る, 2: 色数無制限の計画を作る, 3: 値を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_presets_and_unlimited_palette_are_accepted(self) -> None:
        for size in SIZE_PRESETS:
            plan = build_conversion_plan(size, size)
            self.assertEqual((plan.width, plan.height, plan.max_colors), (size, size, None))
        self.assertEqual(build_conversion_plan(16, 8, 4).max_colors, 4)

    # {
    # 責務: [ test_invalid_size_or_palette_is_rejected: 範囲外・不正型の値が拒否されることを検証する ]
    # 処理: [ 1: 範囲外の目標サイズを拒否する, 2: 範囲外の色数を拒否する, 3: boolの色数を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_size_or_palette_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_conversion_plan(7, 16)
        with self.assertRaises(ValueError):
            build_conversion_plan(16, 257)
        with self.assertRaises(ValueError):
            build_conversion_plan(16, 16, 0)
        with self.assertRaises(ValueError):
            build_conversion_plan(16, 16, 257)
        with self.assertRaises(ValueError):
            build_conversion_plan(16, 16, True)

    # {
    # 責務: [ test_direct_construction_is_validated: 直接生成した計画も検証されることを検証する ]
    # 処理: [ 1: 不正な計画を直接生成して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_direct_construction_is_validated(self) -> None:
        with self.assertRaises(ValueError):
            ConversionPlan(width=4, height=16)

    # {
    # 責務: [ test_plan_is_immutable_and_steps_are_fixed: 計画が不変で手順の順序が固定されることを検証する ]
    # 処理: [ 1: 計画の値の変更を試みて例外を確認する, 2: 手順の順序を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_plan_is_immutable_and_steps_are_fixed(self) -> None:
        plan = build_conversion_plan(8, 8, 2)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            plan.width = 16  # type: ignore[misc]
        self.assertEqual(PLAN_STEPS, ("downsample", "limit_palette"))


# {
# 責務: [ _blocks: 2x2の色配置を8x8のグリッドへ4画素ずつ拡大して作る ]
# 処理: [ 1: 各画素の位置から元の2x2の色を選ぶ, 2: 8x8の画素列を行優先で作る ]
# 引数: [ quad: 左上・右上・左下・右下の順の4色 ]
# 戻り値: [ PixelGrid: 8x8のグリッド ]
# }
def _blocks(quad: tuple) -> PixelGrid:
    pixels = [quad[(y // 4) * 2 + (x // 4)] for y in range(8) for x in range(8)]
    return _grid(8, 8, pixels)


# {
# 責務: [ ApplyConversionPlanTest: 計画の適用結果（大きさ・色数・透明・決定性）を検証する ]
# フィールド: [ なし ]
# }
class ApplyConversionPlanTest(unittest.TestCase):
    # {
    # 責務: [ test_output_has_target_size: 適用後のグリッドが目標サイズになることを検証する ]
    # 処理: [ 1: 16x16の単色画像を8x8の計画で適用する, 2: 大きさと画素を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_output_has_target_size(self) -> None:
        grid = _grid(16, 16, [_R] * 256)
        out = apply_conversion_plan(grid, build_conversion_plan(8, 8))
        self.assertEqual((out.width, out.height), (8, 8))
        self.assertEqual(set(out.pixels), {_R})

    # {
    # 責務: [ test_palette_limit_applies_to_reduced_cells: 色数制限が縮約後のセルに対して働くことを検証する ]
    # 処理: [ 1: 4色を含む8x8画像を作る, 2: 色数上限2で適用する, 3: 不透明色が2以下で大きさが保たれることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_palette_limit_applies_to_reduced_cells(self) -> None:
        grid = _grid(8, 8, [_R, _G, _B, _W] * 16)
        out = apply_conversion_plan(grid, build_conversion_plan(8, 8, 2))
        opaque = {px[:3] for px in out.pixels if px[3] != 0}
        self.assertLessEqual(len(opaque), 2)
        self.assertEqual((out.width, out.height), (8, 8))

    # {
    # 責務: [ test_none_limit_only_reduces: 色数無制限なら縮約のみが行われ色が保たれることを検証する ]
    # 処理: [ 1: 4色の2x2を8x8へ拡大した画像を作る, 2: 色数無制限の計画で8x8へ適用する, 3: 元の4色が残ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_none_limit_only_reduces(self) -> None:
        grid = _blocks((_R, _G, _B, _W))
        out = apply_conversion_plan(grid, build_conversion_plan(8, 8))
        self.assertEqual(out, grid)
        self.assertEqual(len(set(out.pixels)), 4)

    # {
    # 責務: [ test_transparent_pixels_are_kept: 透明画素が色数制限後も透明のまま残ることを検証する ]
    # 処理: [ 1: 透明を1つ含む2x2を8x8へ拡大する, 2: 色数上限1で適用する, 3: 透明の位置と不透明の位置を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_transparent_pixels_are_kept(self) -> None:
        grid = _blocks((_R, _T, _G, _B))
        out = apply_conversion_plan(grid, build_conversion_plan(8, 8, 1))
        self.assertEqual(out.at(7, 0)[3], 0)
        self.assertEqual(out.at(0, 0)[3], 255)

    # {
    # 責務: [ test_same_input_gives_same_output_and_input_is_unchanged: 同じ入力で同じ結果になり入力が変わらないことを検証する ]
    # 処理: [ 1: 同じ入力と計画で2回適用する, 2: 結果が一致することを確認する, 3: 入力が変わらないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_output_and_input_is_unchanged(self) -> None:
        grid = _blocks((_R, _G, _B, _W))
        before = grid.pixels
        plan = build_conversion_plan(8, 8, 2)
        first = apply_conversion_plan(grid, plan)
        second = apply_conversion_plan(grid, plan)
        self.assertEqual(first, second)
        self.assertEqual(grid.pixels, before)


if __name__ == "__main__":
    unittest.main()
