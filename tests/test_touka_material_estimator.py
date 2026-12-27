"""Tests for the deterministic Touka material estimator (stage 1, pure logic)."""

import unittest

from src.comfyui_support_tools.shared.touka_material_estimator import (
    CONSERVATIVE_UNCERTAINTY_THRESHOLD,
    LocalStatsCell,
    LocalStatsGrid,
    estimate_material,
)

_WHITE = (255.0, 255.0, 255.0)


# {
# 責務: [ _cell: テスト用に平均色・標準偏差・エッジ強度からLocalStatsCellを作る ]
# 処理: [ 1: 引数をLocalStatsCellへ詰める ]
# 引数: [ mean_rgb: 平均RGB, luma_std: 輝度の標準偏差, edge_strength: エッジ強度 ]
# 戻り値: [ LocalStatsCell: 作成した統計量 ]
# }
def _cell(mean_rgb=_WHITE, luma_std=0.0, edge_strength=0.0) -> LocalStatsCell:
    return LocalStatsCell(mean_rgb=mean_rgb, luma_std=luma_std, edge_strength=edge_strength)


# {
# 責務: [ _uniform_grid: 全セルが同じ統計量の格子を作る ]
# 処理: [ 1: 同一セルを幅×高さ個並べる, 2: LocalStatsGridを作る ]
# 引数: [ width: 横の領域数, height: 縦の領域数, cell: 全領域に使う統計量 ]
# 戻り値: [ LocalStatsGrid: 作成した格子 ]
# }
def _uniform_grid(width: int, height: int, cell: LocalStatsCell) -> LocalStatsGrid:
    return LocalStatsGrid(width=width, height=height, cells=(cell,) * (width * height))


# {
# 責務: [ LocalStatsCellTest: LocalStatsCellの範囲外入力の拒否を検証する ]
# フィールド: [ なし ]
# }
class LocalStatsCellTest(unittest.TestCase):
    # {
    # 責務: [ test_rejects_channel_out_of_range: 平均色のチャンネルが0〜255の外なら拒否することを検証する ]
    # 処理: [ 1: 負の値を拒否することを確認する, 2: 255超の値を拒否することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_channel_out_of_range(self) -> None:
        with self.assertRaises(ValueError):
            _cell(mean_rgb=(-1.0, 0.0, 0.0))
        with self.assertRaises(ValueError):
            _cell(mean_rgb=(0.0, 256.0, 0.0))

    # {
    # 責務: [ test_rejects_wrong_channel_count: 平均色が3要素でない場合に拒否することを検証する ]
    # 処理: [ 1: 2要素を拒否することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_wrong_channel_count(self) -> None:
        with self.assertRaises(ValueError):
            _cell(mean_rgb=(0.0, 0.0))

    # {
    # 責務: [ test_rejects_non_finite_and_out_of_range_stats: 非有限値と範囲外の統計量を拒否することを検証する ]
    # 処理: [ 1: NaNの標準偏差を拒否する, 2: 負のエッジ強度を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_non_finite_and_out_of_range_stats(self) -> None:
        with self.assertRaises(ValueError):
            _cell(luma_std=float("nan"))
        with self.assertRaises(ValueError):
            _cell(edge_strength=-0.5)


# {
# 責務: [ LocalStatsGridTest: LocalStatsGridの寸法・セル数の検証を確認する ]
# フィールド: [ なし ]
# }
class LocalStatsGridTest(unittest.TestCase):
    # {
    # 責務: [ test_rejects_cell_count_mismatch: セル数が幅×高さと一致しない場合に拒否することを検証する ]
    # 処理: [ 1: セル数が不足する格子を拒否することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_cell_count_mismatch(self) -> None:
        with self.assertRaises(ValueError):
            LocalStatsGrid(width=2, height=2, cells=(_cell(),) * 3)

    # {
    # 責務: [ test_rejects_non_positive_size: 幅や高さが1未満の格子を拒否することを検証する ]
    # 処理: [ 1: 幅0を拒否することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_non_positive_size(self) -> None:
        with self.assertRaises(ValueError):
            LocalStatsGrid(width=0, height=1, cells=())


# {
# 責務: [ EstimateMaterialTest: estimate_materialの一様入力・範囲外拒否・決定性を検証する ]
# フィールド: [ なし ]
# }
class EstimateMaterialTest(unittest.TestCase):
    # {
    # 責務: [ test_uniform_input_gives_uniform_output: 全セルが同じ入力なら全セルが同じ結果になることを検証する ]
    # 処理: [ 1: 一様な格子を推定する, 2: 透過率・散乱・不確かさが全セルで等しいことを確認する, 3: 不確かさが0で保守的印が立たないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_uniform_input_gives_uniform_output(self) -> None:
        grid = _uniform_grid(3, 2, _cell(mean_rgb=(127.5, 127.5, 127.5), edge_strength=255.0))
        result = estimate_material(grid)
        self.assertEqual((result.width, result.height), (3, 2))
        self.assertEqual(len(result.transmittance), 6)
        self.assertEqual(len(set(result.transmittance)), 1)
        self.assertAlmostEqual(result.transmittance[0], 0.5, places=6)
        self.assertEqual(len(set(result.scattering)), 1)
        self.assertAlmostEqual(result.scattering[0], 0.0, places=6)
        self.assertEqual(set(result.uncertainty), {0.0})
        self.assertFalse(result.conservative)

    # {
    # 責務: [ test_region_difference_is_represented: 領域ごとの輝度差が透過率の差として表現されることを検証する ]
    # 処理: [ 1: 明るい領域と暗い領域を並べて推定する, 2: 透過率が領域ごとに異なることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_region_difference_is_represented(self) -> None:
        grid = LocalStatsGrid(
            width=2,
            height=1,
            cells=(_cell(mean_rgb=_WHITE), _cell(mean_rgb=(51.0, 51.0, 51.0))),
        )
        result = estimate_material(grid)
        self.assertGreater(result.transmittance[0], result.transmittance[1])
        self.assertAlmostEqual(result.transmittance[0], 1.0, places=6)
        self.assertAlmostEqual(result.transmittance[1], 0.2, places=6)

    # {
    # 責務: [ test_reference_luma_scales_transmittance: 基準輝度を下げると透過率の指標が上がり、範囲外の基準は拒否されることを検証する ]
    # 処理: [ 1: 基準輝度を128にして透過率を確認する, 2: 0と範囲外の基準輝度を拒否することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_reference_luma_scales_transmittance(self) -> None:
        grid = _uniform_grid(1, 1, _cell(mean_rgb=(128.0, 128.0, 128.0)))
        self.assertAlmostEqual(estimate_material(grid, reference_luma=128.0).transmittance[0], 1.0)
        with self.assertRaises(ValueError):
            estimate_material(grid, reference_luma=0.0)
        with self.assertRaises(ValueError):
            estimate_material(grid, reference_luma=256.0)

    # {
    # 責務: [ test_high_uncertainty_sets_conservative_flag: 平均不確かさが閾値以上なら保守的印が立つことを検証する ]
    # 処理: [ 1: 標準偏差の大きい一様格子を推定する, 2: 保守的印が立つことを確認する, 3: 閾値の定数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_high_uncertainty_sets_conservative_flag(self) -> None:
        grid = _uniform_grid(2, 2, _cell(luma_std=200.0))
        result = estimate_material(grid)
        self.assertTrue(result.conservative)
        self.assertEqual(CONSERVATIVE_UNCERTAINTY_THRESHOLD, 0.5)
        self.assertEqual(result.uncertainty[0], 1.0)

    # {
    # 責務: [ test_same_input_gives_same_result: 同じ入力を2回推定すると同じ結果になることを検証する ]
    # 処理: [ 1: 同じ格子を2回推定する, 2: 結果が等しいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_result(self) -> None:
        grid = LocalStatsGrid(
            width=2,
            height=2,
            cells=(
                _cell(mean_rgb=(10.0, 20.0, 30.0), luma_std=40.0, edge_strength=12.5),
                _cell(mean_rgb=(200.0, 180.0, 160.0), luma_std=5.0, edge_strength=90.0),
                _cell(mean_rgb=(0.0, 0.0, 0.0), luma_std=0.0, edge_strength=0.0),
                _cell(mean_rgb=_WHITE, luma_std=255.0, edge_strength=255.0),
            ),
        )
        self.assertEqual(estimate_material(grid), estimate_material(grid))

    # {
    # 責務: [ test_scattering_is_weak_edge_proxy: エッジが弱い領域ほど散乱の指標が大きいことを検証する ]
    # 処理: [ 1: エッジが強い領域と弱い領域を推定する, 2: 弱い領域の散乱が大きいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_scattering_is_weak_edge_proxy(self) -> None:
        grid = LocalStatsGrid(
            width=2,
            height=1,
            cells=(_cell(edge_strength=255.0), _cell(edge_strength=0.0)),
        )
        result = estimate_material(grid)
        self.assertAlmostEqual(result.scattering[0], 0.0, places=6)
        self.assertAlmostEqual(result.scattering[1], 1.0, places=6)


if __name__ == "__main__":
    unittest.main()
