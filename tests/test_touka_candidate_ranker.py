from __future__ import annotations

import unittest

from scripts.backend.touka_candidate_ranker import (
    HEURISTIC_BASELINE_VERSION,
    CandidateScore,
    HeuristicBaselineEvaluator,
    pairwise_ranking_accuracy,
    rank_candidates,
    should_adopt_ranker,
    top1_accuracy,
    top_k_inclusion,
)


# {
#   責務: [FixedGroundTruthEvaluator: テスト用に正解品質を返す固定evaluatorを表す]
#   フィールド: [
#     name: evaluatorの名前
#     version: evaluatorの版
#     quality: 候補IDから正解品質へのdict
#   ]
# }
class FixedGroundTruthEvaluator:
    name = "synthetic_gt"
    version = "test-v1"

    # {
    #   責務: [__init__: 候補IDと正解品質の対応を保持する]
    #   処理: [1: 与えられた対応をフィールドへ保存する]
    #   引数: [quality: 候補IDから正解品質へのdict]
    #   戻り値: []
    # }
    def __init__(self, quality: dict[str, float]):
        self.quality = quality

    # {
    #   責務: [evaluate: 候補の正解品質を総合スコアとして返す]
    #   処理: [1: 候補IDを読む, 2: 正解品質を総合スコアにする]
    #   引数: [candidate: 候補記録のdict]
    #   戻り値: [CandidateScore: 採点結果]
    # }
    def evaluate(self, candidate):
        candidate_id = str(candidate["candidate_id"])
        value = self.quality[candidate_id]
        return CandidateScore(candidate_id, self.name, self.version, value, {"gt": value})


# {
#   責務: [ToukaCandidateRankerTests: 候補採点・順位付け・ranking指標・採用判定を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ToukaCandidateRankerTests(unittest.TestCase):
    # {
    #   責務: [test_baseline_keeps_existing_score: baselineが既存のscoreをそのまま総合スコアにすることを検証する]
    #   処理: [scoreを持つ候補を採点し、総合スコア・evaluator名・版を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_baseline_keeps_existing_score(self):
        result = HeuristicBaselineEvaluator().evaluate({"output": "a.png", "score": 12.5})
        self.assertEqual(result.candidate_id, "a.png")
        self.assertEqual(result.total, 12.5)
        self.assertEqual(result.version, HEURISTIC_BASELINE_VERSION)
        self.assertEqual(result.breakdown, {"heuristic_score": 12.5})

    # {
    #   責務: [test_rank_uses_weighted_mean_and_detects_disagreement: 重み付き平均と不一致の検出を検証する]
    #   処理: [2 evaluatorで候補を採点し、総合スコア・不一致・不確かフラグを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_rank_uses_weighted_mean_and_detects_disagreement(self):
        candidates = [
            {"candidate_id": "x", "score": 10.0},
            {"candidate_id": "y", "score": 2.0},
        ]
        gt = FixedGroundTruthEvaluator({"x": 0.0, "y": 8.0})
        ranked = rank_candidates(
            candidates,
            [HeuristicBaselineEvaluator(), gt],
            weights={"heuristic_baseline": 1.0, "synthetic_gt": 3.0},
            disagreement_threshold=1.0,
        )
        self.assertEqual([item.candidate_id for item in ranked], ["y", "x"])
        self.assertAlmostEqual(ranked[0].total, (2.0 + 3.0 * 8.0) / 4.0)
        self.assertAlmostEqual(ranked[0].disagreement, 6.0)
        self.assertTrue(ranked[0].uncertain)
        self.assertEqual(len(ranked[0].scores), 2)

    # {
    #   責務: [test_rank_tie_breaks_by_candidate_id: 同点の候補を候補IDの昇順で並べることを検証する]
    #   処理: [同じscoreの候補を順位付けし、先頭の候補IDを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_rank_tie_breaks_by_candidate_id(self):
        ranked = rank_candidates(
            [{"candidate_id": "b", "score": 1.0}, {"candidate_id": "a", "score": 1.0}],
            [HeuristicBaselineEvaluator()],
        )
        self.assertEqual([item.candidate_id for item in ranked], ["a", "b"])
        self.assertFalse(ranked[0].uncertain)

    # {
    #   責務: [test_rank_rejects_invalid_input: evaluator不足と重み不正を拒否することを検証する]
    #   処理: [evaluatorが空の場合と重みの合計が0の場合にValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_rank_rejects_invalid_input(self):
        with self.assertRaises(ValueError):
            rank_candidates([], [])
        with self.assertRaises(ValueError):
            rank_candidates(
                [{"candidate_id": "a", "score": 1.0}],
                [HeuristicBaselineEvaluator()],
                weights={"heuristic_baseline": 0.0},
            )

    # {
    #   責務: [test_top1_and_top_k_metrics: 1位一致と上位K件の包含を検証する]
    #   処理: [順位と正解集合から1位一致と上位K件の包含を計算し、期待値と比べる]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_top1_and_top_k_metrics(self):
        self.assertEqual(top1_accuracy(["a", "b"], ["a"]), 1.0)
        self.assertEqual(top1_accuracy(["b", "a"], ["a"]), 0.0)
        self.assertEqual(top1_accuracy([], ["a"]), 0.0)
        self.assertEqual(top_k_inclusion(["c", "b", "a"], ["a"], 3), 1.0)
        self.assertEqual(top_k_inclusion(["c", "b", "a"], ["a"], 2), 0.0)

    # {
    #   責務: [test_pairwise_accuracy_on_synthetic_gt: 合成正解に対するペア一致率を検証する]
    #   処理: [完全一致の予測は1.0、逆順の予測は0.0、同点の予測は0.5になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_pairwise_accuracy_on_synthetic_gt(self):
        truth = {"a": 3.0, "b": 2.0, "c": 1.0}
        self.assertEqual(pairwise_ranking_accuracy({"a": 3.0, "b": 2.0, "c": 1.0}, truth), 1.0)
        self.assertEqual(pairwise_ranking_accuracy({"a": 1.0, "b": 2.0, "c": 3.0}, truth), 0.0)
        self.assertEqual(pairwise_ranking_accuracy({"a": 1.0, "b": 1.0, "c": 1.0}, truth), 0.5)
        self.assertEqual(pairwise_ranking_accuracy({}, truth), 0.0)

    # {
    #   責務: [test_gt_ranker_beats_baseline_and_is_adopted: 正解に近い新rankerが採用され、悪化したrankerは採用されないことを検証する]
    #   処理: [合成GTでbaselineと新rankerの指標を比べ、採用判定の結果を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_gt_ranker_beats_baseline_and_is_adopted(self):
        candidates = [
            {"candidate_id": "good", "score": 1.0},
            {"candidate_id": "bad", "score": 9.0},
        ]
        truth = {"good": 1.0, "bad": 0.0}
        keys = ("top1", "pairwise")

        baseline_order = rank_candidates(candidates, [HeuristicBaselineEvaluator()])
        new_order = rank_candidates(candidates, [FixedGroundTruthEvaluator(truth)])
        baseline_metrics = {
            "top1": top1_accuracy([item.candidate_id for item in baseline_order], ["good"]),
            "pairwise": pairwise_ranking_accuracy(
                {item.candidate_id: item.total for item in baseline_order}, truth
            ),
        }
        new_metrics = {
            "top1": top1_accuracy([item.candidate_id for item in new_order], ["good"]),
            "pairwise": pairwise_ranking_accuracy(
                {item.candidate_id: item.total for item in new_order}, truth
            ),
        }
        self.assertTrue(should_adopt_ranker(baseline_metrics, new_metrics, keys))
        self.assertFalse(should_adopt_ranker(new_metrics, baseline_metrics, keys))


if __name__ == "__main__":
    unittest.main()
