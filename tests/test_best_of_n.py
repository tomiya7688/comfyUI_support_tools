import unittest
from dataclasses import FrozenInstanceError

# 実行時の import 先は PYTHONPATH=src で与える（テストファイル内で sys.path を書き換えない）
from comfyui_support_tools.shared.best_of_n import (
    REASON_EMPTY,
    REASON_MISSING,
    EnsembleResult,
    ExcludedMethod,
    MethodResult,
    ScoredCandidate,
    aggregate_ensemble,
    select_best_of_n,
)


# {
#   責務: [
#     make_candidates: テスト用に同じ方式の候補列を組み立てる
#   ]
#   処理: [
#     1: 候補IDを c0, c1, ... の連番にして ScoredCandidate を順に生成する
#   ]
#   引数: [
#     method: 候補の方式名
#     scores: 各候補の総合スコアの列（順番が入力順になる）
#   ]
#   戻り値: [
#     list[ScoredCandidate]: 入力順に並んだ候補の列
#   ]
# }
def make_candidates(method: str, scores: list[float]) -> list[ScoredCandidate]:
    return [
        ScoredCandidate(method=method, candidate_id=f"c{index}", score=score)
        for index, score in enumerate(scores)
    ]


class ScoredCandidateTest(unittest.TestCase):
    def test_score_is_normalized_to_float_and_frozen(self):
        candidate = ScoredCandidate(method="color", candidate_id="a", score=1)
        self.assertIsInstance(candidate.score, float)
        with self.assertRaises(FrozenInstanceError):
            candidate.score = 2.0  # type: ignore[misc]

    def test_rejects_empty_identifiers(self):
        with self.assertRaises(ValueError):
            ScoredCandidate(method=" ", candidate_id="a", score=0.5)
        with self.assertRaises(ValueError):
            ScoredCandidate(method="color", candidate_id="", score=0.5)

    def test_rejects_non_finite_or_bool_score(self):
        for bad in (float("nan"), float("inf"), True, "0.5", None):
            with self.subTest(score=bad):
                with self.assertRaises(ValueError):
                    ScoredCandidate(method="color", candidate_id="a", score=bad)


class SelectBestOfNTest(unittest.TestCase):
    def test_picks_top_n_by_descending_score(self):
        candidates = make_candidates("color", [0.2, 0.9, 0.5, 0.7])
        selected = select_best_of_n(candidates, 2)
        self.assertEqual([c.candidate_id for c in selected], ["c1", "c3"])

    def test_ties_keep_input_order(self):
        candidates = make_candidates("shape", [0.5, 0.5, 0.9, 0.5])
        selected = select_best_of_n(candidates, 3)
        self.assertEqual([c.candidate_id for c in selected], ["c2", "c0", "c1"])

    def test_is_deterministic_across_calls(self):
        candidates = make_candidates("shape", [0.3, 0.3, 0.8, 0.8, 0.1])
        first = select_best_of_n(candidates, 4)
        second = select_best_of_n(candidates, 4)
        self.assertEqual(first, second)

    def test_returns_all_when_fewer_than_top_n(self):
        candidates = make_candidates("color", [0.1, 0.4])
        selected = select_best_of_n(candidates, 5)
        self.assertEqual([c.candidate_id for c in selected], ["c1", "c0"])

    def test_empty_input_returns_empty(self):
        self.assertEqual(select_best_of_n([], 3), ())

    def test_does_not_mutate_input(self):
        candidates = make_candidates("color", [0.1, 0.9])
        snapshot = list(candidates)
        select_best_of_n(candidates, 1)
        self.assertEqual(candidates, snapshot)

    def test_rejects_invalid_top_n(self):
        candidates = make_candidates("color", [0.1])
        for bad in (0, -1, 1.0, True, None):
            with self.subTest(top_n=bad):
                with self.assertRaises(ValueError):
                    select_best_of_n(candidates, bad)

    def test_rejects_non_candidate_items(self):
        with self.assertRaises(ValueError):
            select_best_of_n([0.5, 0.7], 1)  # type: ignore[list-item]


class MethodResultTest(unittest.TestCase):
    def test_candidates_are_normalized_to_tuple(self):
        result = MethodResult(method="color", candidates=make_candidates("color", [0.1]))  # type: ignore[arg-type]
        self.assertIsInstance(result.candidates, tuple)

    def test_none_means_missing(self):
        result = MethodResult(method="color", candidates=None)
        self.assertIsNone(result.candidates)

    def test_rejects_candidate_with_other_method(self):
        with self.assertRaises(ValueError):
            MethodResult(method="color", candidates=make_candidates("shape", [0.1]))

    def test_rejects_string_candidates(self):
        with self.assertRaises(ValueError):
            MethodResult(method="color", candidates="abc")  # type: ignore[arg-type]


class AggregateEnsembleTest(unittest.TestCase):
    def test_merges_methods_and_selects_top_n(self):
        color = MethodResult(method="color", candidates=tuple(make_candidates("color", [0.4, 0.8])))
        shape = MethodResult(method="shape", candidates=tuple(make_candidates("shape", [0.6, 0.95])))
        result = aggregate_ensemble([color, shape], top_n=3)
        self.assertIsInstance(result, EnsembleResult)
        self.assertEqual(
            [(c.method, c.candidate_id) for c in result.selected],
            [("shape", "c1"), ("color", "c1"), ("shape", "c0")],
        )
        self.assertEqual(result.excluded, ())

    def test_ties_across_methods_follow_method_input_order(self):
        first = MethodResult(method="color", candidates=tuple(make_candidates("color", [0.7])))
        second = MethodResult(method="shape", candidates=tuple(make_candidates("shape", [0.7])))
        result = aggregate_ensemble([first, second], top_n=2)
        self.assertEqual([c.method for c in result.selected], ["color", "shape"])
        result_swapped = aggregate_ensemble([second, first], top_n=2)
        self.assertEqual([c.method for c in result_swapped.selected], ["shape", "color"])

    def test_missing_and_empty_methods_are_excluded_with_reason(self):
        ok = MethodResult(method="color", candidates=tuple(make_candidates("color", [0.3])))
        missing = MethodResult(method="shape", candidates=None)
        empty = MethodResult(method="layer", candidates=())
        result = aggregate_ensemble([missing, ok, empty], top_n=5)
        self.assertEqual([c.method for c in result.selected], ["color"])
        self.assertEqual(
            result.excluded,
            (
                ExcludedMethod(method="shape", reason=REASON_MISSING),
                ExcludedMethod(method="layer", reason=REASON_EMPTY),
            ),
        )

    def test_all_methods_missing_returns_empty_selection(self):
        result = aggregate_ensemble([MethodResult(method="color", candidates=None)], top_n=2)
        self.assertEqual(result.selected, ())
        self.assertEqual(len(result.excluded), 1)

    def test_no_methods_returns_empty_result(self):
        result = aggregate_ensemble([], top_n=2)
        self.assertEqual(result, EnsembleResult())

    def test_rejects_duplicate_method_names(self):
        first = MethodResult(method="color", candidates=tuple(make_candidates("color", [0.1])))
        second = MethodResult(method="color", candidates=None)
        with self.assertRaises(ValueError):
            aggregate_ensemble([first, second], top_n=1)

    def test_rejects_invalid_top_n_and_wrong_item_type(self):
        with self.assertRaises(ValueError):
            aggregate_ensemble([], top_n=0)
        with self.assertRaises(ValueError):
            aggregate_ensemble(["color"], top_n=1)  # type: ignore[list-item]


if __name__ == "__main__":
    unittest.main()
