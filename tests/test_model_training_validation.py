"""学習後の検証指標の定義・判定・結果の要約を確かめる。純粋ロジックだけで、学習・GPU・通信は使わない。"""

import json
import unittest

from scripts.backend.model_training_validation import (
    TARGET_TYPES,
    VALIDATION_PRESETS,
    FailureReason,
    RetrainKnob,
    evaluate_validation,
    judge_metric,
    suggest_retraining,
    summary_to_dict,
    validation_preset,
)


# {
#   責務: [_all_pass: 指定した用途の全指標を合格の値にした測定結果を作る]
#   処理: [1: 用途の指標を順に読む, 2: 向きに応じて境界を満たす値を入れる]
#   引数: [target_type: 用途の種類]
#   戻り値: [dict[str, float]: 指標の識別子から測定値への対応]
#   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
#   引数: [なし]
#   戻り値: [なし]
# }
def _all_pass(target_type):
    scores = {}
    for spec in validation_preset(target_type):
        scores[spec.key] = 0.9 if spec.higher_is_better else 0.05
    return scores


# {
#   責務: [PresetTest: 用途ごとの検証指標の定義を確かめる]
#   フィールド: [なし]
# }
class PresetTest(unittest.TestCase):
    # {
    #   責務: [用途ごとに指標があり、境界が0〜1に収まることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_every_target_type_has_metrics_in_range(self):
        self.assertEqual(set(TARGET_TYPES), set(VALIDATION_PRESETS))
        for target in TARGET_TYPES:
            specs = validation_preset(target)
            self.assertTrue(specs, target)
            for spec in specs:
                self.assertTrue(0.0 <= spec.threshold <= 1.0, spec.key)

    # {
    #   責務: [Issue の用途別の指標がそろっていることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_issue_metrics_are_defined(self):
        expected = {
            "character": {
                "identity",
                "outfit",
                "pose_diversity",
                "expression",
                "background_independence",
            },
            "style": {"style_strength", "content_preservation", "prompt_flexibility"},
            "object": {
                "object_identity",
                "viewpoint_diversity",
                "shape_consistency",
                "context_generalization",
            },
            "general": {"prompt_adherence", "overfit", "underfit", "artifact_frequency"},
        }
        for target, keys in expected.items():
            self.assertEqual({s.key for s in validation_preset(target)}, keys)

    # {
    #   責務: [未対応の用途が ValueError になることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_unknown_target_is_rejected(self):
        with self.assertRaises(ValueError):
            validation_preset("pose")


# {
#   責務: [JudgeMetricTest: 指標1つの合否判定の境界と不正値の拒否を確かめる]
#   フィールド: [なし]
# }
class JudgeMetricTest(unittest.TestCase):
    # {
    #   責務: [値が大きいほど良い指標の境界を確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_higher_is_better_boundary(self):
        spec = validation_preset("style")[0]
        self.assertTrue(judge_metric(spec, spec.threshold).passed)
        judged = judge_metric(spec, spec.threshold - 0.01)
        self.assertFalse(judged.passed)
        self.assertEqual(judged.failure, FailureReason.STYLE_TOO_WEAK)

    # {
    #   責務: [値が小さいほど良い指標の境界を確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_lower_is_better_boundary(self):
        spec = next(s for s in validation_preset("general") if s.key == "overfit")
        self.assertTrue(judge_metric(spec, spec.threshold).passed)
        judged = judge_metric(spec, spec.threshold + 0.01)
        self.assertFalse(judged.passed)
        self.assertEqual(judged.failure, FailureReason.OVERFIT)

    # {
    #   責務: [不正な測定値が ValueError になることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_invalid_values_are_rejected(self):
        spec = validation_preset("object")[0]
        for bad in (float("nan"), float("inf"), -0.1, 1.2, "0.5", None):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    judge_metric(spec, bad)


# {
#   責務: [EvaluateValidationTest: 検証結果の要約・総合点・入力の拒否を確かめる]
#   フィールド: [なし]
# }
class EvaluateValidationTest(unittest.TestCase):
    # {
    #   責務: [全指標が合格なら passed になることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_all_pass(self):
        summary = evaluate_validation("character", "lora", _all_pass("character"))
        self.assertTrue(summary.passed)
        self.assertEqual(summary.failures, ())
        self.assertEqual(summary.suggestions, ())
        self.assertEqual(summary.preset_version, 1)

    # {
    #   責務: [不合格の失敗理由が構造化され候補が付くことを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_failures_are_structured_and_suggest_retraining(self):
        scores = _all_pass("character")
        scores["identity"] = 0.1
        scores["background_independence"] = 0.1
        summary = evaluate_validation("character", "lora", scores)
        self.assertFalse(summary.passed)
        self.assertEqual(
            summary.failures,
            (FailureReason.IDENTITY_DRIFT, FailureReason.BACKGROUND_LEAK),
        )
        knobs = [s.knob for s in summary.suggestions]
        self.assertIn(RetrainKnob.DATASET_SUBSET, knobs)
        self.assertIn(RetrainKnob.CAPTION_POLICY, knobs)
        self.assertEqual(len(knobs), len(set(knobs)))

    # {
    #   責務: [総合点が向きを揃えた平均になることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_overall_aligns_direction(self):
        scores = {
            key: 0.5 for key in ("prompt_adherence", "overfit", "underfit", "artifact_frequency")
        }
        summary = evaluate_validation("general", "full", scores)
        self.assertAlmostEqual(summary.overall, (0.5 + 0.5 + 0.5 + 0.5) / 4)
        scores["overfit"] = 0.0
        scores["underfit"] = 1.0
        summary = evaluate_validation("general", "full", scores)
        self.assertAlmostEqual(summary.overall, (0.5 + 1.0 + 0.0 + 0.5) / 4)

    # {
    #   責務: [指標の過不足が ValueError になることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_missing_or_extra_metrics_are_rejected(self):
        scores = _all_pass("style")
        del scores["style_strength"]
        with self.assertRaises(ValueError):
            evaluate_validation("style", "lora", scores)
        scores = _all_pass("style")
        scores["unknown"] = 0.9
        with self.assertRaises(ValueError):
            evaluate_validation("style", "lora", scores)

    # {
    #   責務: [未対応の方式・用途が ValueError になることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_unknown_strategy_and_target_are_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_validation("style", "sd-scripts", _all_pass("style"))
        with self.assertRaises(ValueError):
            evaluate_validation("pose", "lora", {})


# {
#   責務: [SuggestRetrainingTest: 失敗理由から再学習候補を作る規則を確かめる]
#   フィールド: [なし]
# }
class SuggestRetrainingTest(unittest.TestCase):
    # {
    #   責務: [失敗が無ければ候補も空になることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_no_failures_no_suggestions(self):
        self.assertEqual(suggest_retraining(()), ())

    # {
    #   責務: [同じ設定がまとめられ根拠が並ぶことを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_same_knob_is_merged_with_reasons(self):
        suggestions = suggest_retraining((FailureReason.OVERFIT, FailureReason.ARTIFACT))
        by_knob = {s.knob: s for s in suggestions}
        self.assertEqual(
            by_knob[RetrainKnob.REGULARIZATION].reasons,
            (FailureReason.OVERFIT, FailureReason.ARTIFACT),
        )
        self.assertEqual(by_knob[RetrainKnob.LEARNING_RATE].reasons, (FailureReason.ARTIFACT,))
        self.assertEqual(by_knob[RetrainKnob.STEPS_EPOCHS].reasons, (FailureReason.OVERFIT,))

    # {
    #   責務: [過学習と学習不足で助言が逆向きになることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_overfit_and_underfit_advice_differ(self):
        over = {s.knob: s.advice for s in suggest_retraining((FailureReason.OVERFIT,))}
        under = {s.knob: s.advice for s in suggest_retraining((FailureReason.UNDERFIT,))}
        self.assertEqual(over[RetrainKnob.STEPS_EPOCHS], "ステップ数を減らす")
        self.assertEqual(under[RetrainKnob.STEPS_EPOCHS], "ステップ数を増やす")


# {
#   責務: [SummaryToDictTest: 要約の JSON 変換を確かめる]
#   フィールド: [なし]
# }
class SummaryToDictTest(unittest.TestCase):
    # {
    #   責務: [要約が JSON に変換でき失敗理由が残ることを確かめる]
    #   処理: [1: テスト対象を呼び出す, 2: 結果を検証する]
    #   引数: [なし]
    #   戻り値: [なし]
    # }
    def test_summary_is_json_serializable(self):
        scores = _all_pass("object")
        scores["shape_consistency"] = 0.1
        summary = evaluate_validation("object", "lora", scores)
        data = summary_to_dict(summary)
        text = json.dumps(data, ensure_ascii=False)
        restored = json.loads(text)
        self.assertEqual(restored["failures"], ["shape_drift"])
        self.assertFalse(restored["passed"])
        self.assertEqual(restored["target_type"], "object")
        self.assertEqual(restored["suggestions"][0]["reasons"], ["shape_drift"])


if __name__ == "__main__":
    unittest.main()
