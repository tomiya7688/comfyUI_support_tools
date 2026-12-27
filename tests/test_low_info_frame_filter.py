"""Tests for the pure low-information frame filter (luma stats and judgement)."""

import unittest

from src.comfyui_support_tools.shared.low_info_frame_filter import (
    BRIGHT_LEVEL,
    DARK_LEVEL,
    HISTOGRAM_BINS,
    REASON_BLOWN_OUT,
    REASON_DARK,
    REASON_FLAT,
    FrameStats,
    LowInfoThresholds,
    compute_frame_stats,
    judge_low_info,
)

_BLACK = (0, 0, 0)
_WHITE = (255, 255, 255)
_GRAY = (128, 128, 128)


# {
# 責務: [ _mixed: テスト用に、黒と白を指定の割合で混ぜた画素列を作る ]
# 処理: [ 1: 白画素の数を求める, 2: 黒画素と白画素を並べて返す ]
# 引数: [ total: 全画素数, white_count: 白画素の数 ]
# 戻り値: [ list[tuple[int, int, int]]: 画素列 ]
# }
def _mixed(total: int, white_count: int) -> list[tuple[int, int, int]]:
    return [_WHITE] * white_count + [_BLACK] * (total - white_count)


# {
# 責務: [ ComputeFrameStatsTest: compute_frame_statsの統計量を検証する ]
# フィールド: [ なし ]
# }
class ComputeFrameStatsTest(unittest.TestCase):
    # {
    # 責務: [ test_black_frame_has_full_dark_ratio: 全黒フレームの平均・分散・暗い割合を検証する ]
    # 処理: [ 1: 全黒の画素列から統計量を求める, 2: 平均0・分散0・暗い割合1を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_black_frame_has_full_dark_ratio(self) -> None:
        stats = compute_frame_stats([_BLACK] * 10)
        self.assertEqual(stats.pixel_count, 10)
        self.assertEqual(stats.mean_luma, 0.0)
        self.assertEqual(stats.luma_variance, 0.0)
        self.assertEqual(stats.dark_ratio, 1.0)
        self.assertEqual(stats.bright_ratio, 0.0)

    # {
    # 責務: [ test_white_frame_has_full_bright_ratio: 全白フレームの明るい割合を検証する ]
    # 処理: [ 1: 全白の画素列から統計量を求める, 2: 明るい割合1と平均255を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_white_frame_has_full_bright_ratio(self) -> None:
        stats = compute_frame_stats([_WHITE] * 4)
        self.assertAlmostEqual(stats.mean_luma, 255.0)
        self.assertEqual(stats.bright_ratio, 1.0)
        self.assertEqual(stats.dark_ratio, 0.0)

    # {
    # 責務: [ test_half_black_half_white_variance: 黒と白が半々のときの分散と割合を検証する ]
    # 処理: [ 1: 半々の画素列から統計量を求める, 2: 分散が255の二乗の1/4、割合が0.5であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_half_black_half_white_variance(self) -> None:
        stats = compute_frame_stats(_mixed(10, 5))
        self.assertAlmostEqual(stats.mean_luma, 127.5)
        self.assertAlmostEqual(stats.luma_variance, 127.5 * 127.5)
        self.assertEqual(stats.dark_ratio, 0.5)
        self.assertEqual(stats.bright_ratio, 0.5)

    # {
    # 責務: [ test_luma_uses_rec601_weights: 輝度がRec.601の係数で求まることを検証する ]
    # 処理: [ 1: 純色の単一画素の輝度を求める, 2: 係数どおりの値になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_luma_uses_rec601_weights(self) -> None:
        self.assertAlmostEqual(compute_frame_stats([(255, 0, 0)]).mean_luma, 0.299 * 255)
        self.assertAlmostEqual(compute_frame_stats([(0, 255, 0)]).mean_luma, 0.587 * 255)
        self.assertAlmostEqual(compute_frame_stats([(0, 0, 255)]).mean_luma, 0.114 * 255)

    # {
    # 責務: [ test_histogram_counts_every_pixel: ヒストグラムの合計が画素数と一致することを検証する ]
    # 処理: [ 1: 様々な輝度の画素列から統計量を求める, 2: 区間数と合計を確認する, 3: 中間輝度が中央付近の区間へ入ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_histogram_counts_every_pixel(self) -> None:
        pixels = [_BLACK, _GRAY, _WHITE, (10, 200, 30)]
        stats = compute_frame_stats(pixels)
        self.assertEqual(len(stats.histogram), HISTOGRAM_BINS)
        self.assertEqual(sum(stats.histogram), len(pixels))
        self.assertEqual(stats.histogram[0], 1)
        self.assertEqual(stats.histogram[-1], 1)
        self.assertEqual(stats.histogram[HISTOGRAM_BINS // 2], 1)

    # {
    # 責務: [ test_rejects_empty_input: 空の画素列を拒否することを検証する ]
    # 処理: [ 1: 空の入力で統計量を求めようとする, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_empty_input(self) -> None:
        with self.assertRaises(ValueError):
            compute_frame_stats([])

    # {
    # 責務: [ test_rejects_invalid_pixels: 不正なチャンネル値・次元の画素を拒否することを検証する ]
    # 処理: [ 1: 範囲外のチャンネル値を渡す, 2: 4要素の画素を渡す, 3: boolのチャンネル値を渡す, 4: いずれもValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_pixels(self) -> None:
        for bad in ([(256, 0, 0)], [(-1, 0, 0)], [(0, 0, 0, 255)], [(True, 0, 0)]):
            with self.subTest(pixels=bad):
                with self.assertRaises(ValueError):
                    compute_frame_stats(bad)

    # {
    # 責務: [ test_rejects_non_sequence_input: 非シーケンスの入力・画素をTypeErrorではなくValueErrorで拒否することを検証する ]
    # 処理: [ 1: 画素の代わりに整数やNoneを並べた列を渡す, 2: ジェネレータを渡す, 3: いずれもValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_non_sequence_input(self) -> None:
        bad_inputs = (
            [5],
            [None],
            (px for px in [_BLACK]),
        )
        for bad in bad_inputs:
            with self.subTest(pixels=bad):
                with self.assertRaises(ValueError):
                    compute_frame_stats(bad)

    # {
    # 責務: [ test_histogram_bin_index_for_mid_luma: 中間輝度の画素が期待するヒストグラム区間へ入ることを検証する ]
    # 処理: [ 1: 輝度約124（(10,200,30)）の画素1つで統計量を求める, 2: 区間3だけが1で他が0であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_histogram_bin_index_for_mid_luma(self) -> None:
        stats = compute_frame_stats([(10, 200, 30)])
        self.assertEqual(stats.histogram, (0, 0, 0, 1, 0, 0, 0, 0))


# {
# 責務: [ JudgeLowInfoTest: judge_low_infoの低情報判定を検証する ]
# フィールド: [ なし ]
# }
class JudgeLowInfoTest(unittest.TestCase):
    # {
    # 責務: [ test_dark_frame_is_low_info: 暗転フレームが暗転理由で低情報と判定されることを検証する ]
    # 処理: [ 1: 全黒フレームを判定する, 2: 低情報かつ暗転理由を含むことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_dark_frame_is_low_info(self) -> None:
        verdict = judge_low_info(compute_frame_stats([_BLACK] * 20), LowInfoThresholds())
        self.assertTrue(verdict.is_low_info)
        self.assertIn(REASON_DARK, verdict.reasons)

    # {
    # 責務: [ test_blown_out_frame_is_low_info: 白飛びフレームが白飛び理由で低情報と判定されることを検証する ]
    # 処理: [ 1: 全白フレームを判定する, 2: 低情報かつ白飛び理由を含むことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_blown_out_frame_is_low_info(self) -> None:
        verdict = judge_low_info(compute_frame_stats([_WHITE] * 20), LowInfoThresholds())
        self.assertTrue(verdict.is_low_info)
        self.assertIn(REASON_BLOWN_OUT, verdict.reasons)

    # {
    # 責務: [ test_flat_gray_frame_is_low_info: 単色の中間輝度フレームが単色理由で低情報と判定されることを検証する ]
    # 処理: [ 1: 一様なグレーのフレームを判定する, 2: 単色理由のみが付くことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_flat_gray_frame_is_low_info(self) -> None:
        verdict = judge_low_info(compute_frame_stats([_GRAY] * 20), LowInfoThresholds())
        self.assertTrue(verdict.is_low_info)
        self.assertEqual(verdict.reasons, (REASON_FLAT,))

    # {
    # 責務: [ test_varied_frame_is_kept: 明暗の散らばったフレームが低情報と判定されないことを検証する ]
    # 処理: [ 1: 黒と白が半々のフレームを判定する, 2: 低情報でなく理由が空であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_varied_frame_is_kept(self) -> None:
        verdict = judge_low_info(compute_frame_stats(_mixed(20, 10)), LowInfoThresholds())
        self.assertFalse(verdict.is_low_info)
        self.assertEqual(verdict.reasons, ())

    # {
    # 責務: [ test_boundary_at_dark_level: 暗い画素の判定境界（DARK_LEVEL）を検証する ]
    # 処理: [ 1: DARK_LEVELちょうどの画素だけで統計量を求める, 2: 暗い割合が1になることを確認する, 3: DARK_LEVEL+1の画素は暗くないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_boundary_at_dark_level(self) -> None:
        edge = (DARK_LEVEL, DARK_LEVEL, DARK_LEVEL)
        just_over = (DARK_LEVEL + 1, DARK_LEVEL + 1, DARK_LEVEL + 1)
        self.assertEqual(compute_frame_stats([edge]).dark_ratio, 1.0)
        self.assertEqual(compute_frame_stats([just_over]).dark_ratio, 0.0)
        self.assertEqual(
            compute_frame_stats([(BRIGHT_LEVEL, BRIGHT_LEVEL, BRIGHT_LEVEL)]).bright_ratio, 1.0
        )

    # {
    # 責務: [ test_thresholds_control_judgement: 閾値を変えると同じ統計量の判定が変わることを検証する ]
    # 処理: [ 1: 白画素が90%のフレームを既定閾値で判定する, 2: 閾値を0.8に下げて判定する, 3: 既定では低情報でなく、下げると白飛びになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_thresholds_control_judgement(self) -> None:
        stats = compute_frame_stats(_mixed(10, 9))
        default_verdict = judge_low_info(stats, LowInfoThresholds())
        strict_verdict = judge_low_info(stats, LowInfoThresholds(bright_ratio_min=0.8))
        self.assertNotIn(REASON_BLOWN_OUT, default_verdict.reasons)
        self.assertIn(REASON_BLOWN_OUT, strict_verdict.reasons)

    # {
    # 責務: [ test_verdict_keeps_stats: 判定結果が判定に用いた統計量を保持することを検証する ]
    # 処理: [ 1: 統計量を作って判定する, 2: 結果のstatsが同じオブジェクトであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_verdict_keeps_stats(self) -> None:
        stats = compute_frame_stats([_BLACK] * 3)
        verdict = judge_low_info(stats, LowInfoThresholds())
        self.assertIs(verdict.stats, stats)
        self.assertIsInstance(verdict.stats, FrameStats)


# {
# 責務: [ LowInfoThresholdsValidationTest: LowInfoThresholdsの範囲検証を確認する ]
# フィールド: [ なし ]
# }
class LowInfoThresholdsValidationTest(unittest.TestCase):
    # {
    # 責務: [ test_rejects_out_of_range_thresholds: 範囲外の閾値を拒否することを検証する ]
    # 処理: [ 1: 割合が1を超える値を渡す, 2: 割合が負の値を渡す, 3: 分散が負の値を渡す, 4: いずれもValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_out_of_range_thresholds(self) -> None:
        with self.assertRaises(ValueError):
            LowInfoThresholds(dark_ratio_min=1.5)
        with self.assertRaises(ValueError):
            LowInfoThresholds(bright_ratio_min=-0.1)
        with self.assertRaises(ValueError):
            LowInfoThresholds(luma_variance_min=-1.0)


if __name__ == "__main__":
    unittest.main()
