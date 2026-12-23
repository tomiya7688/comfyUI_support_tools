from __future__ import annotations

import unittest

from comfyui_support_tools.shared.touka_evaluation.contract import (
    DIRECTION_HIGHER,
    DIRECTION_LOWER,
    CalibrationRecord,
    EvaluatorSpec,
    MetricSpec,
    evaluate_candidate,
    evaluator_fingerprint,
    is_ranker_adoptable,
    is_uncertain,
    normalize_metric,
    pairwise_ranking_accuracy,
    rank_candidates,
    score_disagreement,
    top_k_inclusion_rate,
)


# {
#   責務: [ToukaEvaluationContractTests: 東華候補評価契約の正規化・重み・ランキング・校正記録を確認する]
#   フィールド: [なし: 各testが必要な定義を作る]
# }
class ToukaEvaluationContractTests(unittest.TestCase):
    # {
    #   責務: [_spec: テスト用の2指標評価器を作る]
    #   処理: [1: 高いほど良い指標と低いほど良い指標を定義する, 2: 重みを明示して評価器を組み立てる]
    #   引数: [version: 評価器version]
    #   戻り値: [EvaluatorSpec: テスト用の評価器定義]
    # }
    def _spec(self, version: str = "1") -> EvaluatorSpec:
        return EvaluatorSpec(
            name="test_eval",
            version=version,
            metrics=(
                MetricSpec("match", DIRECTION_HIGHER, 0.0, 1.0),
                MetricSpec("flicker", DIRECTION_LOWER, 0.0, 10.0),
            ),
            weights=(("match", 3.0), ("flicker", 1.0)),
        )

    # {
    #   責務: [test_normalize_higher_and_lower: 向きに応じた正規化と範囲外の切り詰めを確認する]
    #   処理: [
    #     1: higher指標の中央値が0.5になることを確認する
    #     2: lower指標は小さいほど1に近いことを確認する
    #     3: 範囲外の値が0と1に切り詰められることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_higher_and_lower(self) -> None:
        higher = MetricSpec("match", DIRECTION_HIGHER, 0.0, 1.0)
        lower = MetricSpec("flicker", DIRECTION_LOWER, 0.0, 10.0)
        self.assertAlmostEqual(normalize_metric(0.5, higher), 0.5)
        self.assertAlmostEqual(normalize_metric(2.0, lower), 0.8)
        self.assertEqual(normalize_metric(-1.0, higher), 0.0)
        self.assertEqual(normalize_metric(20.0, higher), 1.0)
        self.assertEqual(normalize_metric(20.0, lower), 0.0)

    # {
    #   責務: [test_metric_and_spec_validation: 不正な指標定義と重み定義が拒否されることを確認する]
    #   処理: [
    #     1: 未知の向きと下限≧上限を拒否することを確認する
    #     2: 重みが指標と過不足なく対応しない場合を拒否することを確認する
    #     3: 負の重み、合計0、bool値を拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_metric_and_spec_validation(self) -> None:
        with self.assertRaises(ValueError):
            MetricSpec("x", "sideways", 0.0, 1.0)
        with self.assertRaises(ValueError):
            MetricSpec("x", DIRECTION_HIGHER, 1.0, 1.0)
        metrics = (MetricSpec("a", DIRECTION_HIGHER, 0.0, 1.0),)
        with self.assertRaises(ValueError):
            EvaluatorSpec("e", "1", metrics, (("b", 1.0),))
        with self.assertRaises(ValueError):
            EvaluatorSpec("e", "1", metrics, (("a", -1.0),))
        with self.assertRaises(ValueError):
            EvaluatorSpec("e", "1", metrics, (("a", 0.0),))
        with self.assertRaises(ValueError):
            EvaluatorSpec("e", "1", metrics, (("a", True),))

    # {
    #   責務: [test_evaluate_weighted_score_and_breakdown: 重み付き平均と内訳・由来が期待どおりか確認する]
    #   処理: [
    #     1: 指標値から総合点が重み付き平均になることを確認する
    #     2: 内訳が定義順の正規化後点数になることを確認する
    #     3: 評価器名・version・指紋が結果に保存されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_evaluate_weighted_score_and_breakdown(self) -> None:
        spec = self._spec()
        result = evaluate_candidate(spec, "c1", {"match": 1.0, "flicker": 10.0})
        # match=1.0 (重み3), flicker=0.0 (重み1) -> 3/4
        self.assertAlmostEqual(result.score, 0.75)
        self.assertEqual(result.breakdown, (("match", 1.0), ("flicker", 0.0)))
        self.assertEqual(result.evaluator_name, "test_eval")
        self.assertEqual(result.evaluator_version, "1")
        self.assertEqual(result.spec_fingerprint, evaluator_fingerprint(spec))

    # {
    #   責務: [test_evaluate_rejects_missing_or_extra_metrics: 指標の不足・余分を既定値で補わず拒否することを確認する]
    #   処理: [1: 不足指標でValueErrorになることを確認する, 2: 未知の指標でValueErrorになることを確認する, 3: 空の候補IDを拒否することを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_evaluate_rejects_missing_or_extra_metrics(self) -> None:
        spec = self._spec()
        with self.assertRaises(ValueError):
            evaluate_candidate(spec, "c1", {"match": 1.0})
        with self.assertRaises(ValueError):
            evaluate_candidate(spec, "c1", {"match": 1.0, "flicker": 1.0, "extra": 1.0})
        with self.assertRaises(ValueError):
            evaluate_candidate(spec, " ", {"match": 1.0, "flicker": 1.0})

    # {
    #   責務: [test_fingerprint_changes_with_weights: 重みや版が変わると指紋も変わり、同じ定義では同じ指紋になることを確認する]
    #   処理: [1: 同じ定義の指紋が一致することを確認する, 2: 重みを変えると指紋が変わることを確認する, 3: versionを変えると指紋が変わることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_fingerprint_changes_with_weights(self) -> None:
        base = self._spec()
        self.assertEqual(evaluator_fingerprint(base), evaluator_fingerprint(self._spec()))
        reweighted = EvaluatorSpec(
            name="test_eval",
            version="1",
            metrics=base.metrics,
            weights=(("match", 2.0), ("flicker", 1.0)),
        )
        self.assertNotEqual(evaluator_fingerprint(base), evaluator_fingerprint(reweighted))
        self.assertNotEqual(evaluator_fingerprint(base), evaluator_fingerprint(self._spec("2")))

    # {
    #   責務: [test_rank_is_deterministic_with_tie_break: 同点は候補ID昇順になり、入力順に依存しないことを確認する]
    #   処理: [
    #     1: 点数の高い順に並ぶことを確認する
    #     2: 同点の候補が候補ID昇順になることを確認する
    #     3: 入力順を入れ替えても同じ結果になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rank_is_deterministic_with_tie_break(self) -> None:
        spec = self._spec()
        high = evaluate_candidate(spec, "z_high", {"match": 1.0, "flicker": 0.0})
        tie_b = evaluate_candidate(spec, "b_tie", {"match": 0.5, "flicker": 5.0})
        tie_a = evaluate_candidate(spec, "a_tie", {"match": 0.5, "flicker": 5.0})
        low = evaluate_candidate(spec, "m_low", {"match": 0.0, "flicker": 10.0})
        ranked = rank_candidates([low, tie_b, high, tie_a])
        self.assertEqual(
            [item.candidate_id for item in ranked], ["z_high", "a_tie", "b_tie", "m_low"]
        )
        shuffled = rank_candidates([tie_a, low, tie_b, high])
        self.assertEqual(ranked, shuffled)
        self.assertEqual(rank_candidates([]), ())

    # {
    #   責務: [test_rank_rejects_duplicates_and_mixed_evaluators: 重複IDと異なる評価器の混在を拒否することを確認する]
    #   処理: [1: 候補IDが重複する場合にValueErrorになることを確認する, 2: versionが異なる評価結果を混ぜるとValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rank_rejects_duplicates_and_mixed_evaluators(self) -> None:
        first = evaluate_candidate(self._spec(), "c1", {"match": 1.0, "flicker": 0.0})
        with self.assertRaises(ValueError):
            rank_candidates([first, first])
        other = evaluate_candidate(self._spec("2"), "c2", {"match": 1.0, "flicker": 0.0})
        with self.assertRaises(ValueError):
            rank_candidates([first, other])

    # {
    #   責務: [test_disagreement_and_uncertainty: 評価器間の食い違い幅と不確かさの判定を確認する]
    #   処理: [1: 最大と最小の差が食い違い幅になることを確認する, 2: 閾値以上でのみ不確かとみなすことを確認する, 3: 空入力と負の閾値を拒否することを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_disagreement_and_uncertainty(self) -> None:
        self.assertAlmostEqual(score_disagreement({"a": 0.2, "b": 0.9, "c": 0.5}), 0.7)
        self.assertEqual(score_disagreement({"a": 0.4}), 0.0)
        self.assertTrue(is_uncertain(0.3, 0.3))
        self.assertFalse(is_uncertain(0.29, 0.3))
        with self.assertRaises(ValueError):
            score_disagreement({})
        with self.assertRaises(ValueError):
            is_uncertain(0.1, -0.1)

    # {
    #   責務: [test_pairwise_ranking_accuracy: 順位一致率の計算と同点の扱いを確認する]
    #   処理: [
    #     1: 完全に一致する予測が1.0になることを確認する
    #     2: 完全に逆転した予測が0.0になることを確認する
    #     3: 予測が同点のペアが0.5点になることを確認する
    #     4: 参照が全て同点の場合と件数不一致を拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_pairwise_ranking_accuracy(self) -> None:
        reference = [3.0, 2.0, 1.0]
        self.assertEqual(pairwise_ranking_accuracy([0.9, 0.5, 0.1], reference), 1.0)
        self.assertEqual(pairwise_ranking_accuracy([0.1, 0.5, 0.9], reference), 0.0)
        # ペア3組中、(0,1)は一致1点、(0,2)は予測が同点で0.5点、(1,2)は逆転0点
        self.assertAlmostEqual(pairwise_ranking_accuracy([0.9, 0.5, 0.9], reference), 1.5 / 3)
        with self.assertRaises(ValueError):
            pairwise_ranking_accuracy([0.1, 0.2], [1.0, 1.0])
        with self.assertRaises(ValueError):
            pairwise_ranking_accuracy([0.1], [1.0, 2.0])

    # {
    #   責務: [test_top_k_inclusion_rate: Top-K包含率と上限外の候補を確認する]
    #   処理: [
    #     1: Top-1正解率が先頭だけを見ることを確認する
    #     2: Top-3包含率が先頭3件の中の正解を数えることを確認する
    #     3: 不正なKと空サンプルを拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_top_k_inclusion_rate(self) -> None:
        samples = [
            (["a", "b", "c"], {"a"}),
            (["b", "c", "a"], {"a"}),
            (["b", "c", "d"], {"d"}),
        ]
        self.assertAlmostEqual(top_k_inclusion_rate(samples, 1), 1 / 3)
        self.assertAlmostEqual(top_k_inclusion_rate(samples, 3), 1.0)
        with self.assertRaises(ValueError):
            top_k_inclusion_rate(samples, 0)
        with self.assertRaises(ValueError):
            top_k_inclusion_rate([], 1)

    # {
    #   責務: [test_ranker_adoption_rule: 旧heuristicより悪化したrankerを採用しないことを確認する]
    #   処理: [1: 基準以上なら採用することを確認する, 2: 基準を下回ると採用しないことを確認する, 3: 範囲外の率を拒否することを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_ranker_adoption_rule(self) -> None:
        self.assertTrue(is_ranker_adoptable(0.8, 0.8))
        self.assertTrue(is_ranker_adoptable(0.9, 0.8))
        self.assertFalse(is_ranker_adoptable(0.7, 0.8))
        with self.assertRaises(ValueError):
            is_ranker_adoptable(1.2, 0.5)

    # {
    #   責務: [test_calibration_record_round_trip: 校正記録の値域検証と辞書化を確認する]
    #   処理: [
    #     1: 正しい値で作成し辞書へ変換できることを確認する
    #     2: 率が範囲外、件数が0以下の場合に拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_calibration_record_round_trip(self) -> None:
        record = CalibrationRecord(
            evaluator_name="test_eval",
            evaluator_version="1",
            spec_fingerprint="abc",
            preset="object:glass",
            ground_truth_source="synthetic_gt",
            sample_count=10,
            pairwise_accuracy=0.8,
            top1_rate=0.6,
            top_k=3,
            top_k_inclusion_rate=0.9,
        )
        self.assertEqual(record.to_dict()["preset"], "object:glass")
        self.assertEqual(record.to_dict()["top_k"], 3)
        with self.assertRaises(ValueError):
            CalibrationRecord(
                evaluator_name="e",
                evaluator_version="1",
                spec_fingerprint="x",
                preset="p",
                ground_truth_source="g",
                sample_count=0,
                pairwise_accuracy=0.5,
                top1_rate=0.5,
                top_k=1,
                top_k_inclusion_rate=0.5,
            )
        with self.assertRaises(ValueError):
            CalibrationRecord(
                evaluator_name="e",
                evaluator_version="1",
                spec_fingerprint="x",
                preset="p",
                ground_truth_source="g",
                sample_count=1,
                pairwise_accuracy=1.5,
                top1_rate=0.5,
                top_k=1,
                top_k_inclusion_rate=0.5,
            )


if __name__ == "__main__":
    unittest.main()
