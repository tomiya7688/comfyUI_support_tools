from __future__ import annotations

import unittest

from comfyui_support_tools.shared.hard_case.calibration import (
    CalibrationSample,
    expected_calibration_error,
    high_confidence_errors,
)
from comfyui_support_tools.shared.hard_case.regression import (
    CaseResult,
    RegressionCase,
    RegressionSet,
    compare_runs,
    summarize_run,
)


# {
#   責務: [build_set: テスト用の固定 regression set を作る]
#   処理: [
#     1: 軸付きの3ケースを組み立てる
#   ]
#   引数: []
#   戻り値: [regression_set: 3ケースの regression set]
# }
def build_set() -> RegressionSet:
    return RegressionSet(
        name="real-regression-v1",
        cases=(
            RegressionCase("c1", {"material": "glass", "lighting": "backlit"}),
            RegressionCase("c2", {"material": "silk", "motion": "fast"}),
            RegressionCase("c3", {"reference_count": "few"}),
        ),
    )


# {
#   責務: [CalibrationTests: 校正誤差・区間集計・高confidenceの誤りを確認する]
#   フィールド: [なし: 各testが独立にサンプルを作る]
# }
class CalibrationTests(unittest.TestCase):
    # {
    #   責務: [test_ece_matches_hand_computed_value: ECEが手計算の値と一致することを確認する]
    #   処理: [
    #     1: confidence 0.9 の正解1件と不正解1件を作る（同じ区間に入る）
    #     2: 区間の正解率0.5と平均confidence0.9の差0.4がECEになることを確認する
    #     3: 空のサンプルが ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_ece_matches_hand_computed_value(self) -> None:
        samples = [
            CalibrationSample("a", 0.9, True),
            CalibrationSample("b", 0.9, False),
        ]
        self.assertAlmostEqual(expected_calibration_error(samples, n_bins=10), 0.4)
        with self.assertRaises(ValueError):
            expected_calibration_error([], n_bins=10)

    # {
    #   責務: [test_confidence_one_goes_to_last_bin: confidence 1.0 が範囲外にならず最後の区間に入ることを確認する]
    #   処理: [
    #     1: confidence 1.0 のサンプルで校正誤差を求める
    #     2: エラーにならず、ECE が 0 になることを確認する（正解のとき）
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_confidence_one_goes_to_last_bin(self) -> None:
        self.assertAlmostEqual(
            expected_calibration_error([CalibrationSample("a", 1.0, True)], n_bins=5), 0.0
        )

    # {
    #   責務: [test_high_confidence_errors_are_separated: 高confidenceの誤りだけを別枠で抽出することを確認する]
    #   処理: [
    #     1: 閾値以上の誤り・閾値未満の誤り・高confidenceの正解を含むサンプルを作る
    #     2: 閾値以上の誤りだけが confidence の高い順で返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_high_confidence_errors_are_separated(self) -> None:
        samples = [
            CalibrationSample("x", 0.95, False),
            CalibrationSample("y", 0.85, False),
            CalibrationSample("z", 0.6, False),
            CalibrationSample("w", 0.99, True),
        ]
        errors = high_confidence_errors(samples, threshold=0.8)
        self.assertEqual([e.case_id for e in errors], ["x", "y"])


# {
#   責務: [RegressionTests: 固定 regression set の集計と、実行間の比較を確認する]
#   フィールド: [なし: 各testが独立に結果を作る]
# }
class RegressionTests(unittest.TestCase):
    # {
    #   責務: [test_summarize_run_computes_rates: Top-k包含率と破綻率を集計することを確認する]
    #   処理: [
    #     1: 順位1・3・7（候補外）と破綻1件を含む結果を作る
    #     2: Top-1 が 1/3、Top-3 が 2/3、Top-5 が 2/3 になることを確認する
    #     3: 破綻率が 1/3 になることを確認する
    #     4: 高confidenceで Top-1 を外したケースが別枠に出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_summarize_run_computes_rates(self) -> None:
        results = [
            CaseResult("c1", 1, False, 0.95, 2.0),
            CaseResult("c2", 3, True, 0.9, 4.0),
            CaseResult("c3", None, False, 0.3, 3.0),
        ]
        summary = summarize_run(build_set(), results, "touka-0.2", "cfg-b")
        self.assertAlmostEqual(summary.top1_rate, 1 / 3)
        self.assertAlmostEqual(summary.top3_rate, 2 / 3)
        self.assertAlmostEqual(summary.top5_rate, 2 / 3)
        self.assertAlmostEqual(summary.catastrophic_rate, 1 / 3)
        self.assertAlmostEqual(summary.mean_runtime_seconds, 3.0)
        self.assertEqual(summary.high_confidence_error_ids, ("c2",))

    # {
    #   責務: [test_results_must_match_regression_cases: 結果の過不足・重複がValueErrorになることを確認する]
    #   処理: [
    #     1: ケースが欠けた結果、余分な結果、重複した結果を渡す
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_results_must_match_regression_cases(self) -> None:
        full = [CaseResult(c, 1, False, 0.5, 1.0) for c in ("c1", "c2", "c3")]
        bad_inputs = [
            full[:2],
            full + [CaseResult("c9", 1, False, 0.5, 1.0)],
            full + [CaseResult("c1", 1, False, 0.5, 1.0)],
        ]
        for results in bad_inputs:
            with self.subTest(count=len(results)):
                with self.assertRaises(ValueError):
                    summarize_run(build_set(), results, "touka-0.2", "cfg-b")

    # {
    #   責務: [test_compare_runs_flags_regressions_and_new_errors: 悪化した指標と新規の高confidenceの誤りを検出することを確認する]
    #   処理: [
    #     1: 基準は全件Top-1正解、候補は1件Top-1を外し破綻を増やした結果を作る
    #     2: Top-1 と catastrophic 率の悪化が検出されることを確認する
    #     3: 候補だけに現れた高confidenceの誤りが検出されることを確認する
    #     4: 異なる regression set の比較が ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_compare_runs_flags_regressions_and_new_errors(self) -> None:
        base_results = [CaseResult(c, 1, False, 0.6, 1.0) for c in ("c1", "c2", "c3")]
        cand_results = [
            CaseResult("c1", 1, False, 0.6, 1.0),
            CaseResult("c2", 2, True, 0.95, 1.0),
            CaseResult("c3", 1, False, 0.6, 1.0),
        ]
        base = summarize_run(build_set(), base_results, "touka-0.1", "cfg-a")
        cand = summarize_run(build_set(), cand_results, "touka-0.2", "cfg-b")
        comparison = compare_runs(base, cand)
        self.assertIn("top1_rate", comparison.regressed_metrics)
        self.assertIn("catastrophic_rate", comparison.regressed_metrics)
        self.assertEqual(comparison.new_high_confidence_error_ids, ("c2",))

        other = RegressionSet(name="other", cases=build_set().cases)
        other_summary = summarize_run(other, base_results, "touka-0.1", "cfg-a")
        with self.assertRaises(ValueError):
            compare_runs(base, other_summary)


if __name__ == "__main__":
    unittest.main()
