"""Tests for the pure low-information verdict summary and threshold sweep."""

import unittest

from src.comfyui_support_tools.shared.low_info_frame_filter import (
    REASON_BLOWN_OUT,
    REASON_DARK,
    REASON_FLAT,
    LowInfoThresholds,
    LowInfoVerdict,
    compute_frame_stats,
    judge_low_info,
)
from src.comfyui_support_tools.shared.low_info_frame_summary import (
    REASON_ORDER,
    summarize_verdicts,
    sweep_thresholds,
)

_BLACK = (0, 0, 0)
_WHITE = (255, 255, 255)
_GRAY = (128, 128, 128)


# {
# 責務: [ _frame: テスト用に、黒画素と白画素を指定の数だけ並べた画素列を作る ]
# 処理: [ 1: 白画素を先頭に並べる, 2: 残りを黒画素で埋めて返す ]
# 引数: [ total: 全画素数, white_count: 白画素の数 ]
# 戻り値: [ list[tuple[int, int, int]]: 画素列 ]
# }
def _frame(total: int, white_count: int) -> list[tuple[int, int, int]]:
    return [_WHITE] * white_count + [_BLACK] * (total - white_count)


# {
# 責務: [ _verdict: テスト用に、画素列から判定結果を作る ]
# 処理: [ 1: 画素列から統計量を求める, 2: 既定の閾値で判定する ]
# 引数: [ pixels: 画素列 ]
# 戻り値: [ LowInfoVerdict: 判定結果 ]
# }
def _verdict(pixels: list[tuple[int, int, int]]) -> LowInfoVerdict:
    return judge_low_info(compute_frame_stats(pixels), LowInfoThresholds())


# {
# 責務: [ SummarizeVerdictsTest: summarize_verdictsの件数・理由別件数・入力検証を確認する ]
# フィールド: [ なし ]
# }
class SummarizeVerdictsTest(unittest.TestCase):
    # {
    # 責務: [ test_counts_low_info_and_keep_frames: 低情報と残すフレームの件数と割合を検証する ]
    # 処理: [ 1: 全黒・全白・半々の判定結果を集計する, 2: 低情報2件・残す1件・割合2/3を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_counts_low_info_and_keep_frames(self) -> None:
        verdicts = [
            _verdict([_BLACK] * 8),
            _verdict([_WHITE] * 8),
            _verdict(_frame(8, 4)),
        ]
        summary = summarize_verdicts(verdicts)
        self.assertEqual(summary.total, 3)
        self.assertEqual(summary.low_info_count, 2)
        self.assertEqual(summary.keep_count, 1)
        self.assertAlmostEqual(summary.low_info_ratio, 2 / 3)

    # {
    # 責務: [ test_reason_counts_follow_reason_order: 理由別件数がREASON_ORDER順に、複数理由も数えて並ぶことを検証する ]
    # 処理: [ 1: 全黒（暗転と単色）と全白（白飛びと単色）を集計する, 2: REASON_ORDER順の件数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_reason_counts_follow_reason_order(self) -> None:
        summary = summarize_verdicts([_verdict([_BLACK] * 4), _verdict([_WHITE] * 4)])
        self.assertEqual(
            summary.reason_counts,
            ((REASON_DARK, 1), (REASON_BLOWN_OUT, 1), (REASON_FLAT, 2)),
        )
        self.assertEqual(tuple(reason for reason, _ in summary.reason_counts), REASON_ORDER)

    # {
    # 責務: [ test_keep_only_frames_have_no_reasons: 残すフレームだけの集計で理由別件数が0になることを検証する ]
    # 処理: [ 1: 白黒が半々のフレームだけを集計する, 2: 低情報0件と理由別件数0を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_keep_only_frames_have_no_reasons(self) -> None:
        summary = summarize_verdicts([_verdict(_frame(8, 4))])
        self.assertEqual(summary.low_info_count, 0)
        self.assertEqual(summary.low_info_ratio, 0.0)
        self.assertEqual(sum(count for _, count in summary.reason_counts), 0)

    # {
    # 責務: [ test_rejects_empty_verdicts: 判定結果が空のときにValueErrorになることを検証する ]
    # 処理: [ 1: 空の列で集計する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_empty_verdicts(self) -> None:
        with self.assertRaises(ValueError):
            summarize_verdicts([])

    # {
    # 責務: [ test_rejects_inconsistent_verdict: is_low_infoとreasonsが食い違う判定結果をValueErrorにすることを検証する ]
    # 処理: [ 1: 低情報なのに理由が空の判定結果を作る, 2: 集計でValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_inconsistent_verdict(self) -> None:
        stats = compute_frame_stats([_GRAY] * 4)
        with self.assertRaises(ValueError):
            summarize_verdicts([LowInfoVerdict(is_low_info=True, reasons=(), stats=stats)])


# {
# 責務: [ SweepThresholdsTest: sweep_thresholdsが閾値候補ごとに集計を返すことを検証する ]
# フィールド: [ なし ]
# }
class SweepThresholdsTest(unittest.TestCase):
    # {
    # 責務: [ test_stricter_threshold_drops_fewer_frames: 暗転の閾値を上げると低情報の件数が減ることを検証する ]
    # 処理: [ 1: 暗い割合0.95の統計量を作る, 2: 既定値と暗転閾値0.96の候補で集計する, 3: 既定値は1件、厳しい候補は0件になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_stricter_threshold_drops_fewer_frames(self) -> None:
        stats = compute_frame_stats(_frame(20, 1))
        default = LowInfoThresholds()
        strict = LowInfoThresholds(dark_ratio_min=0.96)
        results = sweep_thresholds([stats], [default, strict])
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].low_info_count, 1)
        self.assertEqual(results[1].low_info_count, 0)

    # {
    # 責務: [ test_results_keep_candidate_order: 集計結果が閾値候補と同じ順序で並ぶことを検証する ]
    # 処理: [ 1: 候補を2つ並べて集計する, 2: 1件目と2件目の閾値が入れ替わらないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_results_keep_candidate_order(self) -> None:
        stats = [compute_frame_stats([_BLACK] * 4), compute_frame_stats(_frame(4, 2))]
        loose = LowInfoThresholds(luma_variance_min=0.0)
        tight = LowInfoThresholds(luma_variance_min=20_000.0)
        loose_result, tight_result = sweep_thresholds(stats, [loose, tight])
        self.assertEqual(loose_result.low_info_count, 1)
        self.assertEqual(tight_result.low_info_count, 2)

    # {
    # 責務: [ test_rejects_empty_candidates: 閾値候補が空のときにValueErrorになることを検証する ]
    # 処理: [ 1: 候補の空の列で掃引する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_empty_candidates(self) -> None:
        with self.assertRaises(ValueError):
            sweep_thresholds([compute_frame_stats([_GRAY] * 4)], [])

    # {
    # 責務: [ test_rejects_empty_stats: 統計量の列が空のときにValueErrorになることを検証する ]
    # 処理: [ 1: 統計量の空の列で掃引する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_empty_stats(self) -> None:
        with self.assertRaises(ValueError):
            sweep_thresholds([], [LowInfoThresholds()])

    # {
    # 責務: [ test_sweep_is_deterministic: 同じ入力に対して同じ結果が返ることを検証する ]
    # 処理: [ 1: 同じ統計量と候補で2回掃引する, 2: 2回の結果が等しいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_sweep_is_deterministic(self) -> None:
        stats = [compute_frame_stats(_frame(10, 3)), compute_frame_stats([_BLACK] * 10)]
        candidates = [LowInfoThresholds(), LowInfoThresholds(dark_ratio_min=0.5)]
        self.assertEqual(sweep_thresholds(stats, candidates), sweep_thresholds(stats, candidates))


if __name__ == "__main__":
    unittest.main()
