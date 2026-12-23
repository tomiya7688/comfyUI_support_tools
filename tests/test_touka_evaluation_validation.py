from __future__ import annotations

import unittest

from comfyui_support_tools.shared.touka_evaluation.contract import CalibrationRecord
from comfyui_support_tools.shared.touka_evaluation.validation import (
    ValidationSummary,
    adoption_violations,
    failure_case_recall,
    false_improvement_rate,
    is_adoptable_on_validation,
    summarize_calibration_by_preset,
)


# {
#   責務: [ToukaEvaluationValidationTests: 東華候補評価の検証集計と採用判定を確認する]
#   フィールド: [なし: 各testが必要な入力を作る]
# }
class ToukaEvaluationValidationTests(unittest.TestCase):
    # {
    #   責務: [_record: テスト用の校正記録を作る]
    #   処理: [1: 指定された値で校正記録を組み立てる]
    #   引数: [
    #     preset: 対象preset名, version: 評価器version, samples: サンプル数,
    #     pairwise: 順位一致率, top1: Top-1正解率, top_k: K, inclusion: Top-K包含率
    #   ]
    #   戻り値: [CalibrationRecord: テスト用の校正記録]
    # }
    def _record(
        self,
        preset: str = "glass",
        version: str = "1",
        samples: int = 10,
        pairwise: float = 0.5,
        top1: float = 0.5,
        top_k: int = 3,
        inclusion: float = 0.5,
    ) -> CalibrationRecord:
        return CalibrationRecord(
            evaluator_name="touka_eval",
            evaluator_version=version,
            spec_fingerprint="abc",
            preset=preset,
            ground_truth_source="synthetic_gt",
            sample_count=samples,
            pairwise_accuracy=pairwise,
            top1_rate=top1,
            top_k=top_k,
            top_k_inclusion_rate=inclusion,
        )

    # {
    #   責務: [test_failure_case_recall: 失敗ケースの検出割合と、失敗が無い場合のエラーを確認する]
    #   処理: [
    #     1: 4件中2件の失敗を検出した場合に再現率0.5になることを確認する
    #     2: 失敗が1件も無い場合にエラーになることを確認する
    #     3: 空入力と真偽値でない入力がエラーになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_failure_case_recall(self) -> None:
        samples = [(True, True), (True, False), (False, True), (False, False)]
        self.assertAlmostEqual(failure_case_recall(samples), 0.5)
        with self.assertRaises(ValueError):
            failure_case_recall([(False, True)])
        with self.assertRaises(ValueError):
            failure_case_recall([])
        with self.assertRaises(ValueError):
            failure_case_recall([(1, True)])  # type: ignore[list-item]

    # {
    #   責務: [test_false_improvement_rate: 改善主張のうち誤りの割合と、主張が無い場合の0を確認する]
    #   処理: [
    #     1: 3件の主張のうち1件が誤りなら率が1/3になることを確認する
    #     2: 改善の主張が1件も無い場合に0になることを確認する
    #     3: 空入力がエラーになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_false_improvement_rate(self) -> None:
        samples = [(True, True), (True, False), (True, True), (False, False)]
        self.assertAlmostEqual(false_improvement_rate(samples), 1 / 3)
        self.assertEqual(false_improvement_rate([(False, True), (False, False)]), 0.0)
        with self.assertRaises(ValueError):
            false_improvement_rate([])

    # {
    #   責務: [test_validation_adoption_requires_no_regression: 1指標でも悪化したrankerを採用しないことを確認する]
    #   処理: [
    #     1: 全指標で基準以上なら採用されることを確認する
    #     2: 誤改善率だけが基準より高い場合に悪化指標として列挙され不採用になることを確認する
    #     3: 率が範囲外の場合にエラーになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_validation_adoption_requires_no_regression(self) -> None:
        baseline = ValidationSummary(0.6, 0.5, 0.4, 0.2)
        better = ValidationSummary(0.7, 0.5, 0.5, 0.1)
        worse_false = ValidationSummary(0.7, 0.5, 0.5, 0.3)
        self.assertTrue(is_adoptable_on_validation(better, baseline))
        self.assertEqual(adoption_violations(worse_false, baseline), ("false_improvement_rate",))
        self.assertFalse(is_adoptable_on_validation(worse_false, baseline))
        with self.assertRaises(ValueError):
            ValidationSummary(1.5, 0.5, 0.5, 0.5)

    # {
    #   責務: [test_summarize_calibration_by_preset: preset・version・Kごとにサンプル数で重み付けした集計を確認する]
    #   処理: [
    #     1: 同じpreset・version・Kの2件をサンプル数で重み付けした率になることを確認する
    #     2: versionが違う記録は混ぜずに別の集計になることを確認する
    #     3: 記録が空なら空の結果になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_summarize_calibration_by_preset(self) -> None:
        records = [
            self._record(samples=10, pairwise=0.5, top1=0.4, inclusion=0.6),
            self._record(samples=30, pairwise=0.9, top1=0.8, inclusion=1.0),
            self._record(version="2", samples=5, pairwise=0.1, top1=0.0, inclusion=0.2),
        ]
        summaries = summarize_calibration_by_preset(records)
        self.assertEqual(len(summaries), 2)
        first = summaries[0]
        self.assertEqual(first.evaluator_version, "1")
        self.assertEqual(first.record_count, 2)
        self.assertEqual(first.total_sample_count, 40)
        self.assertAlmostEqual(first.pairwise_accuracy, (0.5 * 10 + 0.9 * 30) / 40)
        self.assertAlmostEqual(first.top1_rate, (0.4 * 10 + 0.8 * 30) / 40)
        self.assertAlmostEqual(first.top_k_inclusion_rate, (0.6 * 10 + 1.0 * 30) / 40)
        self.assertEqual(summaries[1].evaluator_version, "2")
        self.assertEqual(summarize_calibration_by_preset([]), ())


if __name__ == "__main__":
    unittest.main()
