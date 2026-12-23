"""Tests for the Text to Pixel Art stage-1 plan (size preset, strategy, palette limit)."""

import unittest

from src.comfyui_support_tools.shared.pixel_art_core import SIZE_PRESETS, PixelGrid
from src.comfyui_support_tools.shared.pixel_art_plan import (
    PALETTE_LIMITS,
    PixelArtPlan,
    apply_plan,
    build_plan,
    resolve_palette_limit,
    select_size_preset,
    strategy_for_size,
)

_R = (255, 0, 0, 255)
_G = (0, 255, 0, 255)
_B = (0, 0, 255, 255)
_W = (255, 255, 255, 255)


# {
# 責務: [ SizePresetTest: 標準サイズプリセットの受理・拒否と戦略名の対応を確認するテストクラス ]
# フィールド: [ なし ]
# 処理: [ 1: 各テストメソッドをunittestが実行する ]
# 引数: [ なし ]
# 戻り値: [ なし ]
# }
class SizePresetTest(unittest.TestCase):
    # {
    # 責務: [ test_all_presets_are_accepted: 標準の8サイズがすべて受け付けられ、戦略名が決まることを確認する ]
    # 処理: [ 1: 各サイズをselect_size_presetへ渡す, 2: strategy_for_sizeが空でない文字列を返すことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_all_presets_are_accepted(self) -> None:
        for size in SIZE_PRESETS:
            self.assertEqual(select_size_preset(size), size)
            self.assertTrue(strategy_for_size(size))

    # {
    # 責務: [ test_strategy_changes_with_size: サイズ帯ごとに戦略が変わることを確認する ]
    # 処理: [ 1: 大・中・小の代表サイズの戦略名を比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_strategy_changes_with_size(self) -> None:
        self.assertEqual(strategy_for_size(256), "illustration")
        self.assertEqual(strategy_for_size(64), "character")
        self.assertEqual(strategy_for_size(32), "rpg_sprite")
        self.assertEqual(strategy_for_size(16), "tiny_icon")
        self.assertEqual(strategy_for_size(8), "symbol")

    # {
    # 責務: [ test_rejects_non_preset_and_bad_types: プリセット外の値・bool・非整数を拒否することを確認する ]
    # 処理: [ 1: 範囲内でもプリセット外の値を拒否する, 2: boolと浮動小数点を拒否する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_non_preset_and_bad_types(self) -> None:
        for bad in (100, 7, 257, 0):
            with self.assertRaises(ValueError):
                select_size_preset(bad)
        with self.assertRaises(ValueError):
            select_size_preset(True)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            select_size_preset(32.0)  # type: ignore[arg-type]


# {
# 責務: [ PaletteLimitTest: パレット指定名から色数上限への変換と未対応名の拒否を確認するテストクラス ]
# フィールド: [ なし ]
# 処理: [ 1: 各テストメソッドをunittestが実行する ]
# 引数: [ なし ]
# 戻り値: [ なし ]
# }
class PaletteLimitTest(unittest.TestCase):
    # {
    # 責務: [ test_palette_names_map_to_limits: パレット指定名が期待する色数上限へ変換されることを確認する ]
    # 処理: [ 1: autoがNone、残りが数値になることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_palette_names_map_to_limits(self) -> None:
        self.assertIsNone(resolve_palette_limit("auto"))
        self.assertEqual(resolve_palette_limit("16"), 16)
        self.assertEqual(resolve_palette_limit("4"), 4)
        self.assertEqual(set(PALETTE_LIMITS), {"auto", "32", "16", "8", "4"})

    # {
    # 責務: [ test_unsupported_palette_is_rejected: 段階1の範囲外のパレット指定を拒否することを確認する ]
    # 処理: [ 1: monochromeやcustomなど未対応の名前をresolve_palette_limitへ渡す ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_unsupported_palette_is_rejected(self) -> None:
        for bad in ("monochrome", "custom", "", "16 "):
            with self.assertRaises(ValueError):
                resolve_palette_limit(bad)


# {
# 責務: [ BuildPlanTest: build_planが全フィールドを決め、不正入力を拒否することを確認するテストクラス ]
# フィールド: [ なし ]
# 処理: [ 1: 各テストメソッドをunittestが実行する ]
# 引数: [ なし ]
# 戻り値: [ なし ]
# }
class BuildPlanTest(unittest.TestCase):
    # {
    # 責務: [ test_build_plan_fills_all_fields: 標準サイズとパレットから計画の全フィールドが決まることを確認する ]
    # 処理: [ 1: build_planで計画を作る, 2: 各フィールドを期待値と比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_build_plan_fills_all_fields(self) -> None:
        plan = build_plan(32, "8")
        self.assertEqual(
            plan,
            PixelArtPlan(width=32, height=32, strategy="rpg_sprite", palette="8", max_colors=8),
        )

    # {
    # 責務: [ test_build_plan_defaults_to_auto: パレットを省略するとautoで色数制限なしになることを確認する ]
    # 処理: [ 1: 引数にサイズだけを渡す, 2: max_colorsがNoneであることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_build_plan_defaults_to_auto(self) -> None:
        plan = build_plan(8)
        self.assertEqual(plan.palette, "auto")
        self.assertIsNone(plan.max_colors)
        self.assertEqual((plan.width, plan.height), (8, 8))

    # {
    # 責務: [ test_build_plan_rejects_invalid_inputs: 不正なサイズ・パレットでは計画を作らないことを確認する ]
    # 処理: [ 1: プリセット外のサイズを渡す, 2: 未対応のパレットを渡す ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_build_plan_rejects_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            build_plan(48)
        with self.assertRaises(ValueError):
            build_plan(16, "monochrome")


# {
# 責務: [ ApplyPlanTest: 計画の適用（縮約・色数制限・決定性）を確認するテストクラス ]
# フィールド: [ なし ]
# 処理: [ 1: 各テストメソッドをunittestが実行する ]
# 引数: [ なし ]
# 戻り値: [ なし ]
# }
class ApplyPlanTest(unittest.TestCase):
    # {
    # 責務: [ test_apply_plan_downsamples_and_limits_palette: 計画どおりにサイズと色数が揃うことを確認する ]
    # 処理: [ 1: 16×16の4象限グリッドを作る, 2: 8×8・色数制限なしの計画で象限の色が保たれることを確認する, 3: 色数上限2の計画で色数が2以下になりサイズが揃うことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_apply_plan_downsamples_and_limits_palette(self) -> None:
        quadrant = 8
        pixels = []
        for y in range(16):
            for x in range(16):
                if y < quadrant:
                    pixels.append(_R if x < quadrant else _G)
                else:
                    pixels.append(_B if x < quadrant else _W)
        source = PixelGrid(width=16, height=16, pixels=tuple(pixels))

        # 色数制限なし: 8×8へ縮約しても象限の色が保たれる
        result = apply_plan(build_plan(8, "auto"), source)
        self.assertEqual((result.width, result.height), (8, 8))
        self.assertEqual(result.at(0, 0), _R)
        self.assertEqual(result.at(7, 0), _G)
        self.assertEqual(result.at(0, 7), _B)
        self.assertEqual(result.at(7, 7), _W)

        # 色数上限2: 4色の縮約結果が2色以内に制限される
        plan = PixelArtPlan(width=8, height=8, strategy="symbol", palette="2", max_colors=2)
        limited = apply_plan(plan, source)
        self.assertEqual((limited.width, limited.height), (8, 8))
        self.assertLessEqual(len(set(limited.pixels)), 2)

    # {
    # 責務: [ test_apply_plan_is_deterministic: 同じ入力と計画から同じ結果が得られることを確認する ]
    # 処理: [ 1: 同じ計画で2回適用する, 2: 結果が一致することを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_apply_plan_is_deterministic(self) -> None:
        source = PixelGrid(width=2, height=2, pixels=(_R, _G, _B, _W))
        plan = build_plan(8, "4")
        first = apply_plan(plan, source)
        second = apply_plan(plan, source)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
