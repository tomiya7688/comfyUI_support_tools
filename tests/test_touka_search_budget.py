from __future__ import annotations

import unittest

from scripts.backend.touka_search_budget import (
    BUDGET_TABLE,
    budget_for_level,
    decide_search_budget,
    is_worth_more_compute,
    quality_gain_per_second,
    resolve_auto_level,
    should_stop_early,
)


# {
#   責務: [ToukaSearchBudgetTests: 精度レベル・Auto選択・early stop・計算量の増分判定を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ToukaSearchBudgetTests(unittest.TestCase):
    # {
    #   責務: [test_levels_increase_search_amount: Fast・Balanced・Qualityの探索量が段階的に増えることを検証する]
    #   処理: [1: 3段階の予算を取り出す, 2: 候補数と反復回数が増えることを確認する, 3: Qualityだけ追加backendが有効なことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_levels_increase_search_amount(self):
        fast, balanced, quality = (
            budget_for_level(name) for name in ("fast", "balanced", "quality")
        )
        self.assertLess(fast.candidate_count, balanced.candidate_count)
        self.assertLess(balanced.candidate_count, quality.candidate_count)
        self.assertLess(fast.refinement_iterations, quality.refinement_iterations)
        self.assertFalse(fast.extra_backends)
        self.assertTrue(quality.extra_backends)
        self.assertGreater(quality.temporal_window_scale, balanced.temporal_window_scale)

    # {
    #   責務: [test_budget_for_level_rejects_auto: 固定段階以外（autoを含む）を予算として取り出せないことを検証する]
    #   処理: [1: autoを指定して予算を取り出す, 2: ValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_budget_for_level_rejects_auto(self):
        with self.assertRaises(ValueError):
            budget_for_level("auto")

    # {
    #   責務: [test_auto_follows_confidence_and_difficulty: Autoが入力の確からしさと難易度で予算を変えることを検証する]
    #   処理: [1: 確からしさが高く易しい入力を解決する, 2: 中程度の入力を解決する, 3: 不確かな入力を解決する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_auto_follows_confidence_and_difficulty(self):
        self.assertEqual(resolve_auto_level(0.9, 0.1), "fast")
        self.assertEqual(resolve_auto_level(0.6, 0.5), "balanced")
        self.assertEqual(resolve_auto_level(0.1, 0.9), "quality")

    # {
    #   責務: [test_auto_downgrades_on_low_history_gain: 履歴の改善量が小さい時Autoが1段階軽くなることを検証する]
    #   処理: [1: 不確かな入力で履歴なしのAutoを解決する, 2: 改善量が小さい履歴ありで解決する, 3: 1段階軽いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_auto_downgrades_on_low_history_gain(self):
        self.assertEqual(resolve_auto_level(0.1, 0.9), "quality")
        self.assertEqual(resolve_auto_level(0.1, 0.9, historical_gain_per_second=0.0), "balanced")

    # {
    #   責務: [test_non_finite_historical_gain_is_rejected: NaNや無限大の履歴改善量を「改善不足」と誤判定せず拒否することを検証する]
    #   処理: [1: NaN・正の無限大・負の無限大の改善量でAutoを解決する, 2: いずれもValueErrorになり予算が変わらないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_non_finite_historical_gain_is_rejected(self):
        for gain in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(gain=gain):
                with self.assertRaises(ValueError):
                    resolve_auto_level(0.1, 0.9, historical_gain_per_second=gain)
                with self.assertRaises(ValueError):
                    decide_search_budget("auto", 0.1, 0.9, historical_gain_per_second=gain)

    # {
    #   責務: [test_decide_search_budget_handles_requests: 指定値ごとに正しい予算が決まることを検証する]
    #   処理: [1: 固定指定を確認する, 2: auto指定を確認する, 3: 未知の指定を拒否することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_decide_search_budget_handles_requests(self):
        self.assertIs(decide_search_budget("balanced"), BUDGET_TABLE["balanced"])
        self.assertEqual(decide_search_budget("auto", 0.9, 0.1).level, "fast")
        with self.assertRaises(ValueError):
            decide_search_budget("ultra")

    # {
    #   責務: [test_invalid_auto_input_is_rejected: Autoの入力値が範囲外なら拒否することを検証する]
    #   処理: [1: 確からしさが1.5のAutoを指定する, 2: ValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_invalid_auto_input_is_rejected(self):
        with self.assertRaises(ValueError):
            decide_search_budget("auto", 1.5, 0.5)

    # {
    #   責務: [test_should_stop_early_on_small_gains: 改善量が下限未満の反復が続いた時だけ止めることを検証する]
    #   処理: [1: 反復が足りない時は止めないことを確認する, 2: 直近が小さい時は止めることを確認する, 3: 直近に大きい改善がある時は止めないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_should_stop_early_on_small_gains(self):
        self.assertFalse(should_stop_early([], 0.05))
        self.assertTrue(should_stop_early([0.2, 0.01], 0.05))
        self.assertFalse(should_stop_early([0.01, 0.2], 0.05))
        self.assertFalse(should_stop_early([0.01], 0.05, patience=2))
        self.assertTrue(should_stop_early([0.2, 0.01, 0.02], 0.05, patience=2))

    # {
    #   責務: [test_quality_gain_per_second_and_threshold: 秒あたり改善量の計算と見合い判定を検証する]
    #   処理: [1: 品質と時間の増分から秒あたり改善量を求める, 2: 下限との比較を確認する, 3: 時間の増分が正でない時に拒否することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_quality_gain_per_second_and_threshold(self):
        gain = quality_gain_per_second(0.5, 0.7, 10.0, 20.0)
        self.assertAlmostEqual(gain, 0.02)
        self.assertTrue(is_worth_more_compute(gain))
        self.assertFalse(is_worth_more_compute(0.0))
        with self.assertRaises(ValueError):
            quality_gain_per_second(0.5, 0.7, 10.0, 10.0)


if __name__ == "__main__":
    unittest.main()
