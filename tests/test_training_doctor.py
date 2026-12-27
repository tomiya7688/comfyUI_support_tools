"""Training Doctor の純粋判定（過学習・best checkpoint・推奨値）と契約検証の単体テスト。"""

import dataclasses
import unittest

from comfyui_support_tools.shared.contracts.training_doctor import (
    STOP_REASON_COMPLETED,
    STOP_REASON_EARLY_STOP_NO_IMPROVEMENT,
    STOP_REASON_EARLY_STOP_OVERFIT,
    CheckpointMetrics,
    CheckpointScore,
    ScoreTerm,
    StrengthSample,
    TrainingDoctorPolicy,
    TrainingDoctorReport,
    TriggerSample,
)
from comfyui_support_tools.shared.training_doctor import (
    diagnose_training,
    score_checkpoint,
    select_recommended_strength,
    select_recommended_trigger,
)

# 各評価値の既定値（複合スコア 3.8）
_BASE_VALUES = {
    "fidelity": 0.8,
    "controllability": 0.8,
    "quality": 0.8,
    "diversity": 0.8,
    "base_preservation": 0.8,
    "leakage": 0.1,
    "memorization": 0.1,
}


# {
# 責務: [ _metrics: 既定値に上書きしてCheckpointMetricsを作る ]
# 処理: [ 1: 既定値へ指定値を上書きする, 2: CheckpointMetricsを作る ]
# 引数: [ checkpoint_id: checkpoint識別子, step: 学習step, overrides: 上書きする評価値 ]
# 戻り値: [ metrics: checkpointの評価値 ]
# 副作用: [ なし ]
# }
def _metrics(checkpoint_id: str, step: int, **overrides: float) -> CheckpointMetrics:
    values = {**_BASE_VALUES, **overrides}
    return CheckpointMetrics(checkpoint_id=checkpoint_id, step=step, **values)


# {
#   責務: [TrainingDoctorTest: Training Doctorの判定と契約検証を単体テストする]
#   フィールド: []
# }
class TrainingDoctorTest(unittest.TestCase):
    # {
    #   責務: [test_selects_non_final_checkpoint_as_best_and_reports_onset: 中盤のcheckpointをbestとし、過学習開始と停止を報告する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_selects_non_final_checkpoint_as_best_and_reports_onset(self):
        # 1. 中盤で最良、後半で過学習が進むシリーズ
        series = (
            _metrics("c100", 100),
            _metrics("c200", 200, fidelity=0.9, controllability=0.85),
            _metrics("c300", 300, controllability=0.6, leakage=0.3, base_preservation=0.7),
            _metrics("c400", 400, controllability=0.6, leakage=0.3, base_preservation=0.7),
        )
        policy = TrainingDoctorPolicy(patience=2)

        report = diagnose_training(series, policy)

        self.assertEqual(report.best_checkpoint_id, "c200")
        self.assertEqual(report.final_checkpoint_id, "c400")
        self.assertNotEqual(report.best_checkpoint_id, report.final_checkpoint_id)
        self.assertEqual(report.overfit_onset_step, 300)
        self.assertEqual(report.stop_reason, STOP_REASON_EARLY_STOP_OVERFIT)
        self.assertIn("step 400", report.stop_detail)
        self.assertEqual(len(report.scores), 4)
        self.assertAlmostEqual(report.leakage_score, 0.1)

    # {
    #   責務: [test_same_input_gives_identical_report: 同じ入力から同じ報告が得られることを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_same_input_gives_identical_report(self):
        # 2. 同じ入力は同じ報告になる（決定性）
        series = (
            _metrics("a", 10),
            _metrics("b", 20, fidelity=0.95),
            _metrics("c", 30, fidelity=0.5),
        )
        policy = TrainingDoctorPolicy()
        samples = (StrengthSample(0.8, 0.5), StrengthSample(1.0, 0.7))

        first = diagnose_training(series, policy, samples)
        second = diagnose_training(series, policy, samples)

        self.assertEqual(first, second)

    # {
    #   責務: [test_transient_dip_does_not_stop_or_flag_overfit: 一時的な悪化で停止せず、単一signalを過学習にしないことを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_transient_dip_does_not_stop_or_flag_overfit(self):
        # 3. 一時的な悪化は1回では停止せず、単一signalは過学習にしない
        series = (
            _metrics("c1", 100),
            _metrics("c2", 200, fidelity=0.75),
            _metrics("c3", 300, fidelity=0.85),
        )
        policy = TrainingDoctorPolicy(patience=3)

        report = diagnose_training(series, policy)

        self.assertEqual(report.stop_reason, STOP_REASON_COMPLETED)
        self.assertIsNone(report.overfit_onset_step)
        self.assertEqual(report.final_checkpoint_id, "c3")

    # {
    #   責務: [test_no_improvement_stops_with_reason_and_keeps_earliest_tie: 改善なしの停止理由と同点時の先行選択を確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_no_improvement_stops_with_reason_and_keeps_earliest_tie(self):
        # 4. 改善が続かない場合は停止理由を残し、同点は先のcheckpointを選ぶ
        series = tuple(_metrics(f"c{step}", step) for step in (100, 200, 300, 400))
        policy = TrainingDoctorPolicy(patience=3)

        report = diagnose_training(series, policy)

        self.assertEqual(report.stop_reason, STOP_REASON_EARLY_STOP_NO_IMPROVEMENT)
        self.assertEqual(len(report.scores), 4)
        self.assertEqual(report.best_checkpoint_id, "c100")
        self.assertEqual(report.final_checkpoint_id, "c400")
        self.assertIsNone(report.overfit_onset_step)

    # {
    #   責務: [test_overfit_checkpoint_is_not_selected_as_best: 過学習と判定されたcheckpointをbestにしないことを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_overfit_checkpoint_is_not_selected_as_best(self):
        # 5. 複合スコアが最大でも過学習と判定されたcheckpointは best にしない
        series = (
            _metrics("c1", 100),
            _metrics("c2", 200, leakage=0.3, memorization=0.3, controllability=0.6),
            _metrics(
                "c3",
                300,
                fidelity=1.0,
                leakage=0.3,
                memorization=0.3,
                controllability=0.6,
                base_preservation=0.7,
            ),
        )
        policy = TrainingDoctorPolicy(patience=5)

        report = diagnose_training(series, policy)

        self.assertNotEqual(report.best_checkpoint_id, "c3")

    # {
    #   責務: [test_identical_checkpoints_raise_no_signal_with_tiny_threshold: 悪化が無い同一checkpoint列は極小閾値でもsignalを出さず停止もしないことを確認する]
    #   処理: [1: 閾値1e-10の同一checkpoint列を判定する, 2: signal・停止理由・best選択を期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_identical_checkpoints_raise_no_signal_with_tiny_threshold(self):
        # 6. 悪化量が0の同一checkpointは、極小閾値でも過学習signalを出さず、後続も best 候補に残る
        series = tuple(_metrics(f"c{step}", step) for step in (100, 200, 300, 400))
        policy = TrainingDoctorPolicy(
            patience=5,
            signal_drop_threshold=1e-10,
            leakage_rise_threshold=1e-10,
        )

        report = diagnose_training(series, policy)

        self.assertEqual(len(report.scores), 4)
        for score in report.scores:
            self.assertEqual(score.overfit_signals, ())
        self.assertEqual(report.stop_reason, STOP_REASON_COMPLETED)
        self.assertIsNone(report.overfit_onset_step)
        # 同点は先のcheckpointを選ぶため best は c100、後続 c400 も候補から外れていない
        self.assertEqual(report.best_checkpoint_id, "c100")
        self.assertEqual(report.final_checkpoint_id, "c400")

    # {
    #   責務: [test_later_checkpoint_stays_best_candidate_with_tiny_threshold: 極小閾値でも後続の改善checkpointがbestに選ばれることを確認する]
    #   処理: [1: 後続だけ複合スコアが高い系列を極小閾値で判定する, 2: best選択を期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_later_checkpoint_stays_best_candidate_with_tiny_threshold(self):
        # 7. 悪化が無い後続checkpointは過学習と判定されず、複合スコアが最大ならbestに選ばれる
        series = (
            _metrics("c1", 100),
            _metrics("c2", 200),
            _metrics("c3", 300, fidelity=0.9),
        )
        policy = TrainingDoctorPolicy(
            patience=5,
            signal_drop_threshold=1e-10,
            leakage_rise_threshold=1e-10,
        )

        report = diagnose_training(series, policy)

        self.assertEqual(report.best_checkpoint_id, "c3")
        self.assertEqual(report.scores[-1].overfit_signals, ())

    # {
    #   責務: [test_recommended_values_are_attached_when_samples_given: 試行を渡した時に推奨強度とtriggerが報告へ入ることを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_recommended_values_are_attached_when_samples_given(self):
        # 6. 強度・triggerの試行を渡すと推奨値が報告に入る
        series = (_metrics("c1", 100),)

        report = diagnose_training(
            series,
            TrainingDoctorPolicy(),
            strength_samples=(StrengthSample(0.6, 0.4), StrengthSample(0.8, 0.9)),
            trigger_samples=(
                TriggerSample("trigger only", 0.5),
                TriggerSample("trigger + tags", 0.7),
            ),
        )

        self.assertEqual(report.recommended_strength, 0.8)
        self.assertEqual(report.recommended_trigger, "trigger + tags")

    # {
    #   責務: [test_recommended_values_are_none_without_samples: 試行が無い時は推奨値を算出しないことを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_recommended_values_are_none_without_samples(self):
        # 7. 試行が無ければ推奨値は算出しない
        report = diagnose_training((_metrics("c1", 100),), TrainingDoctorPolicy())

        self.assertIsNone(report.recommended_strength)
        self.assertIsNone(report.recommended_trigger)

    # {
    #   責務: [test_recommended_strength_prefers_weaker_on_tie: 同点の強度で弱い方が選ばれることを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_recommended_strength_prefers_weaker_on_tie(self):
        # 8. 同点の強度は弱い方を選ぶ
        samples = (StrengthSample(1.2, 0.8), StrengthSample(0.6, 0.8), StrengthSample(1.0, 0.5))

        self.assertEqual(select_recommended_strength(samples), 0.6)

    # {
    #   責務: [test_recommended_trigger_uses_name_order_on_tie: 同点のtrigger方式が名前順で選ばれることを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_recommended_trigger_uses_name_order_on_tie(self):
        # 9. 同点のtrigger方式は方式名の昇順で選ぶ
        samples = (TriggerSample("b", 0.5), TriggerSample("a", 0.5))

        self.assertEqual(select_recommended_trigger(samples), "a")

    # {
    #   責務: [test_empty_samples_are_rejected: 空の試行を拒否することを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_empty_samples_are_rejected(self):
        # 10. 空の試行は推奨値を決められないので拒否する
        with self.assertRaises(ValueError):
            select_recommended_strength(())
        with self.assertRaises(ValueError):
            select_recommended_trigger(())

    # {
    #   責務: [test_score_uses_weights_and_negative_axes: 重み付けと否定軸の減算で複合スコアを求めることを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_score_uses_weights_and_negative_axes(self):
        # 11. 複合スコアは肯定軸の加算と否定軸（leakage・memorization）の減算で求める
        score = score_checkpoint(_metrics("c1", 100), TrainingDoctorPolicy())

        self.assertAlmostEqual(score.composite, 3.8)
        leakage_term = next(term for term in score.terms if term.name == "leakage")
        self.assertAlmostEqual(leakage_term.contribution, -0.1)

    # {
    #   責務: [test_invalid_checkpoint_metrics_are_rejected: 範囲外の評価値・負のstep・bool stepを拒否することを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_invalid_checkpoint_metrics_are_rejected(self):
        # 12. 範囲外の評価値・負のstep・bool stepは拒否する
        with self.assertRaises(ValueError):
            _metrics("c1", 100, fidelity=1.2)
        with self.assertRaises(ValueError):
            _metrics("c1", -1)
        with self.assertRaises(ValueError):
            CheckpointMetrics(checkpoint_id="c1", step=True, **_BASE_VALUES)
        with self.assertRaises(ValueError):
            _metrics("", 100)

    # {
    #   責務: [test_invalid_series_is_rejected: 空・step非昇順・識別子重複の系列を拒否することを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_invalid_series_is_rejected(self):
        # 13. 空・step非昇順・識別子重複の系列は拒否する
        policy = TrainingDoctorPolicy()
        with self.assertRaises(ValueError):
            diagnose_training((), policy)
        with self.assertRaises(ValueError):
            diagnose_training((_metrics("a", 200), _metrics("b", 100)), policy)
        with self.assertRaises(ValueError):
            diagnose_training((_metrics("a", 100), _metrics("a", 200)), policy)

    # {
    #   責務: [test_invalid_policy_is_rejected: 範囲外の方針値を拒否することを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_invalid_policy_is_rejected(self):
        # 14. 範囲外の方針値は拒否する
        with self.assertRaises(ValueError):
            TrainingDoctorPolicy(patience=0)
        with self.assertRaises(ValueError):
            TrainingDoctorPolicy(weight_leakage=-1.0)
        with self.assertRaises(ValueError):
            TrainingDoctorPolicy(signal_drop_threshold=0.0)
        with self.assertRaises(ValueError):
            TrainingDoctorPolicy(min_overfit_signals=7)

    # {
    #   責務: [test_report_rejects_inconsistent_references: scoresに無いcheckpointを指す報告を拒否することを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_report_rejects_inconsistent_references(self):
        # 15. 報告がscoresに無いcheckpointを指す場合は拒否する
        score = CheckpointScore(
            checkpoint_id="c1",
            step=100,
            composite=3.8,
            terms=(ScoreTerm(name="fidelity", value=0.8, contribution=0.8),),
        )
        with self.assertRaises(ValueError):
            TrainingDoctorReport(
                best_checkpoint_id="missing",
                final_checkpoint_id="c1",
                best_score=3.8,
                overfit_onset_step=None,
                leakage_score=0.1,
                base_preservation=0.8,
                recommended_strength=None,
                recommended_trigger=None,
                scores=(score,),
                stop_reason=STOP_REASON_COMPLETED,
                stop_detail="",
            )

    # {
    #   責務: [test_contracts_are_immutable: 契約が不変で、書き換えると例外になることを確認する]
    #   処理: [1: テスト対象を実行する, 2: 期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_contracts_are_immutable(self):
        # 16. 契約はimmutableで、書き換えると例外になる
        metrics = _metrics("c1", 100)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            metrics.fidelity = 0.1


if __name__ == "__main__":
    unittest.main()
