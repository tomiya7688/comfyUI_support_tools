from __future__ import annotations

import sys
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[1] / "tools" / "context"
sys.path.insert(0, str(MODULE_DIR))

from context_telemetry import (  # noqa: E402
    UsageSample,
    format_usage_summary,
    summarize_usage,
)


# {
#   責務: [context_telemetry の集計・閾値判定・要約文字列を純粋関数として検証する]
#   フィールド: []
# }
class ContextTelemetryTest(unittest.TestCase):
    # {
    #   責務: [test_empty_samples_are_not_exceeded: 記録が無い場合に0集計で超過しないことを検証する]
    #   処理: [1: 空の記録で集計する, 2: 件数・最大・超過の値を確認する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: []
    # }
    def test_empty_samples_are_not_exceeded(self):
        summary = summarize_usage([])
        self.assertTrue(summary.enabled)
        self.assertEqual(summary.sample_count, 0)
        self.assertEqual(summary.peak_tokens, 0)
        self.assertEqual(summary.total_tool_calls, 0)
        self.assertFalse(summary.exceeded)
        self.assertIsNone(summary.exceeded_at)

    # {
    #   責務: [test_aggregates_peak_and_tool_calls: 最大トークン数とツール呼び出し数の合計を検証する]
    #   処理: [1: 複数の記録を集計する, 2: 最大値と合計値を比較する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: []
    # }
    def test_aggregates_peak_and_tool_calls(self):
        samples = [
            UsageSample(tokens=10_000, tool_calls=3),
            UsageSample(tokens=40_000, tool_calls=5),
            UsageSample(tokens=25_000, tool_calls=2),
        ]
        summary = summarize_usage(samples)
        self.assertEqual(summary.sample_count, 3)
        self.assertEqual(summary.peak_tokens, 40_000)
        self.assertEqual(summary.total_tool_calls, 10)
        self.assertFalse(summary.exceeded)

    # {
    #   責務: [test_exactly_threshold_is_not_exceeded: 閾値ちょうどは超過にならないことを検証する]
    #   処理: [1: 閾値と同じトークン数の記録で集計する, 2: 超過フラグが偽であることを確認する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: []
    # }
    def test_exactly_threshold_is_not_exceeded(self):
        summary = summarize_usage([UsageSample(tokens=150_000, tool_calls=1)])
        self.assertFalse(summary.exceeded)
        self.assertIsNone(summary.exceeded_at)

    # {
    #   責務: [test_reports_first_exceeding_sample: 閾値を初めて超えた記録番号を検証する]
    #   処理: [1: 閾値を超える記録を途中と後半に含めて集計する, 2: 初めて超えた番号を確認する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: []
    # }
    def test_reports_first_exceeding_sample(self):
        samples = [
            UsageSample(tokens=100_000, tool_calls=1),
            UsageSample(tokens=150_001, tool_calls=2),
            UsageSample(tokens=200_000, tool_calls=3),
        ]
        summary = summarize_usage(samples)
        self.assertTrue(summary.exceeded)
        self.assertEqual(summary.exceeded_at, 1)
        self.assertEqual(summary.peak_tokens, 200_000)

    # {
    #   責務: [test_custom_threshold_is_used: 指定した閾値で超過判定されることを検証する]
    #   処理: [1: 小さい閾値を指定して集計する, 2: 閾値の値と超過判定を確認する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: []
    # }
    def test_custom_threshold_is_used(self):
        summary = summarize_usage([UsageSample(tokens=60, tool_calls=0)], threshold_tokens=50)
        self.assertEqual(summary.threshold_tokens, 50)
        self.assertTrue(summary.exceeded)

    # {
    #   責務: [test_disabled_returns_empty_summary: 無効化時に集計せず空の要約を返すことを検証する]
    #   処理: [1: 超過する記録を無効指定で集計する, 2: 空の要約と無効表示を確認する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: []
    # }
    def test_disabled_returns_empty_summary(self):
        summary = summarize_usage([UsageSample(tokens=999_999, tool_calls=9)], enabled=False)
        self.assertFalse(summary.enabled)
        self.assertEqual(summary.sample_count, 0)
        self.assertEqual(summary.total_tool_calls, 0)
        self.assertFalse(summary.exceeded)
        self.assertEqual(format_usage_summary(summary), "文脈telemetry: 無効")

    # {
    #   責務: [test_rejects_invalid_values: 不正な閾値と負の記録値を拒否することを検証する]
    #   処理: [1: 閾値0で呼び出す, 2: 負のトークン数で呼び出す, 3: 負のツール呼び出し数で呼び出す, 4: いずれも ValueError を確認する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: []
    #   エラー: [AssertionError: ValueError が送出されない場合]
    # }
    def test_rejects_invalid_values(self):
        with self.assertRaises(ValueError):
            summarize_usage([], threshold_tokens=0)
        with self.assertRaises(ValueError):
            summarize_usage([UsageSample(tokens=-1, tool_calls=0)])
        with self.assertRaises(ValueError):
            summarize_usage([UsageSample(tokens=1, tool_calls=-1)])

    # {
    #   責務: [test_format_reports_exceeded_state: 要約文字列が超過の有無と件数を含むことを検証する]
    #   処理: [1: 超過した集計と超過しない集計を作る, 2: 要約文字列に必要な語句が含まれるかを確認する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: []
    # }
    def test_format_reports_exceeded_state(self):
        exceeded = format_usage_summary(
            summarize_usage([UsageSample(tokens=160_000, tool_calls=4)])
        )
        self.assertIn("閾値超過", exceeded)
        self.assertIn("ツール呼び出し4回", exceeded)
        self.assertNotIn("\n", exceeded)
        within = format_usage_summary(summarize_usage([UsageSample(tokens=1_000, tool_calls=0)]))
        self.assertIn("閾値内", within)


if __name__ == "__main__":
    unittest.main()
