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


# {
#   責務: [
#     ScoredCandidateTest: ScoredCandidate の正規化、不変性、検証を確認する
#   ]
#   フィールド: [
#     なし（各テストメソッドが独立して値を組み立てる）
#   ]
#   処理: [
#     1: 整数スコアのfloat化と不変性を確認する
#     2: 空の識別子と不正なスコアの拒否を確認する
#   ]
# }
class ScoredCandidateTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_score_is_normalized_to_float_and_frozen: 整数スコアがfloatになり値を変更できないことを検証する
    #   ]
    #   処理: [
    #     1: 整数スコアで候補を生成する
    #     2: スコアがfloatであることを確認する
    #     3: スコアへの再代入が FrozenInstanceError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_score_is_normalized_to_float_and_frozen(self):
        candidate = ScoredCandidate(method="color", candidate_id="a", score=1)
        self.assertIsInstance(candidate.score, float)
        with self.assertRaises(FrozenInstanceError):
            candidate.score = 2.0  # type: ignore[misc]

    # {
    #   責務: [
    #     test_rejects_empty_identifiers: 空の方式名と候補IDを拒否することを検証する
    #   ]
    #   処理: [
    #     1: 空白だけの方式名で生成して ValueError を確認する
    #     2: 空の候補IDで生成して ValueError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_empty_identifiers(self):
        with self.assertRaises(ValueError):
            ScoredCandidate(method=" ", candidate_id="a", score=0.5)
        with self.assertRaises(ValueError):
            ScoredCandidate(method="color", candidate_id="", score=0.5)

    # {
    #   責務: [
    #     test_rejects_non_finite_or_bool_score: NaN、無限大、bool、非数値のスコアを拒否することを検証する
    #   ]
    #   処理: [
    #     1: 不正なスコアの一覧を順に候補生成へ渡す
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_finite_or_bool_score(self):
        for bad in (float("nan"), float("inf"), True, "0.5", None):
            with self.subTest(score=bad):
                with self.assertRaises(ValueError):
                    ScoredCandidate(method="color", candidate_id="a", score=bad)


# {
#   責務: [
#     SelectBestOfNTest: 上位N件の選択が決定的で入力順の同点規則を守ることを確認する
#   ]
#   フィールド: [
#     なし（各テストメソッドが独立して値を組み立てる）
#   ]
#   処理: [
#     1: スコア降順と同点の入力順を確認する
#     2: 決定性、件数不足、入力不変性、不正入力の拒否を確認する
#   ]
# }
class SelectBestOfNTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_picks_top_n_by_descending_score: スコア降順で上位N件が選ばれることを検証する
    #   ]
    #   処理: [
    #     1: 4件の候補から上位2件を選ぶ
    #     2: スコアの高い c1 と c3 がその順で返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_picks_top_n_by_descending_score(self):
        candidates = make_candidates("color", [0.2, 0.9, 0.5, 0.7])
        selected = select_best_of_n(candidates, 2)
        self.assertEqual([c.candidate_id for c in selected], ["c1", "c3"])

    # {
    #   責務: [
    #     test_ties_keep_input_order: 同点の候補が入力順で並ぶことを検証する
    #   ]
    #   処理: [
    #     1: 同点0.5の候補を含む4件から上位3件を選ぶ
    #     2: 高得点の c2 の後に入力順の c0, c1 が続くことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_ties_keep_input_order(self):
        candidates = make_candidates("shape", [0.5, 0.5, 0.9, 0.5])
        selected = select_best_of_n(candidates, 3)
        self.assertEqual([c.candidate_id for c in selected], ["c2", "c0", "c1"])

    # {
    #   責務: [
    #     test_is_deterministic_across_calls: 同じ入力で同じ結果になることを検証する
    #   ]
    #   処理: [
    #     1: 同じ候補列に対して2回選択を実行する
    #     2: 2回の結果が等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_is_deterministic_across_calls(self):
        candidates = make_candidates("shape", [0.3, 0.3, 0.8, 0.8, 0.1])
        first = select_best_of_n(candidates, 4)
        second = select_best_of_n(candidates, 4)
        self.assertEqual(first, second)

    # {
    #   責務: [
    #     test_returns_all_when_fewer_than_top_n: 候補数が上位件数に満たない場合は全件が返ることを検証する
    #   ]
    #   処理: [
    #     1: 2件の候補から上位5件を要求する
    #     2: 2件がスコア降順で返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_returns_all_when_fewer_than_top_n(self):
        candidates = make_candidates("color", [0.1, 0.4])
        selected = select_best_of_n(candidates, 5)
        self.assertEqual([c.candidate_id for c in selected], ["c1", "c0"])

    # {
    #   責務: [
    #     test_empty_input_returns_empty: 候補が無い場合は空が返ることを検証する
    #   ]
    #   処理: [
    #     1: 空の候補列を渡す
    #     2: 空のタプルが返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_input_returns_empty(self):
        self.assertEqual(select_best_of_n([], 3), ())

    # {
    #   責務: [
    #     test_does_not_mutate_input: 入力の候補列を並べ替えないことを検証する
    #   ]
    #   処理: [
    #     1: 候補列の複製を保持する
    #     2: 選択を実行する
    #     3: 入力列が変わっていないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_does_not_mutate_input(self):
        candidates = make_candidates("color", [0.1, 0.9])
        snapshot = list(candidates)
        select_best_of_n(candidates, 1)
        self.assertEqual(candidates, snapshot)

    # {
    #   責務: [
    #     test_rejects_invalid_top_n: 不正な上位件数を拒否することを検証する
    #   ]
    #   処理: [
    #     1: 0、負数、小数、bool、None を順に渡す
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_invalid_top_n(self):
        candidates = make_candidates("color", [0.1])
        for bad in (0, -1, 1.0, True, None):
            with self.subTest(top_n=bad):
                with self.assertRaises(ValueError):
                    select_best_of_n(candidates, bad)

    # {
    #   責務: [
    #     test_rejects_non_candidate_items: ScoredCandidate 以外の要素を拒否することを検証する
    #   ]
    #   処理: [
    #     1: 数値の列を候補列として渡す
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_candidate_items(self):
        with self.assertRaises(ValueError):
            select_best_of_n([0.5, 0.7], 1)  # type: ignore[list-item]


# {
#   責務: [
#     MethodResultTest: 方式結果の欠損表現と整合性検証を確認する
#   ]
#   フィールド: [
#     なし（各テストメソッドが独立して値を組み立てる）
#   ]
#   処理: [
#     1: None による欠損表現と候補列の正規化を確認する
#     2: 方式名が一致しない候補や文字列の拒否を確認する
#   ]
# }
class MethodResultTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_candidates_are_normalized_to_tuple: 候補列が不変のタプルへ変換されることを検証する
    #   ]
    #   処理: [
    #     1: リストの候補列で方式結果を生成する
    #     2: candidates がタプルになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_candidates_are_normalized_to_tuple(self):
        candidates = make_candidates("color", [0.1])
        result = MethodResult(method="color", candidates=candidates)
        self.assertIsInstance(result.candidates, tuple)

    # {
    #   責務: [
    #     test_none_means_missing: None が欠損として保持されることを検証する
    #   ]
    #   処理: [
    #     1: candidates に None を渡して方式結果を生成する
    #     2: candidates が None のまま保持されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_none_means_missing(self):
        result = MethodResult(method="color", candidates=None)
        self.assertIsNone(result.candidates)

    # {
    #   責務: [
    #     test_rejects_candidate_with_other_method: 方式名が一致しない候補を拒否することを検証する
    #   ]
    #   処理: [
    #     1: 方式 color の結果に方式 shape の候補を入れて生成する
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_candidate_with_other_method(self):
        with self.assertRaises(ValueError):
            MethodResult(method="color", candidates=make_candidates("shape", [0.1]))

    # {
    #   責務: [
    #     test_rejects_string_candidates: 文字列を候補の列として拒否することを検証する
    #   ]
    #   処理: [
    #     1: candidates に文字列を渡して生成する
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_string_candidates(self):
        with self.assertRaises(ValueError):
            MethodResult(method="color", candidates="abc")  # type: ignore[arg-type]


# {
#   責務: [
#     AggregateEnsembleTest: Ensemble集計の統合、同点規則、欠損除外、検証を確認する
#   ]
#   フィールド: [
#     なし（各テストメソッドが独立して値を組み立てる）
#   ]
#   処理: [
#     1: 複数方式の統合と上位N件の選択を確認する
#     2: 同点の方式順、欠損・0件の除外と理由、不正入力の拒否を確認する
#   ]
# }
class AggregateEnsembleTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_merges_methods_and_selects_top_n: 複数方式の候補が統合されて上位N件になることを検証する
    #   ]
    #   処理: [
    #     1: color と shape の2方式の結果を作る
    #     2: 上位3件の集計を実行する
    #     3: スコア順の選択結果と除外が無いことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_merges_methods_and_selects_top_n(self):
        color = MethodResult(method="color", candidates=tuple(make_candidates("color", [0.4, 0.8])))
        shape = MethodResult(
            method="shape", candidates=tuple(make_candidates("shape", [0.6, 0.95]))
        )
        result = aggregate_ensemble([color, shape], top_n=3)
        self.assertIsInstance(result, EnsembleResult)
        self.assertEqual(
            [(c.method, c.candidate_id) for c in result.selected],
            [("shape", "c1"), ("color", "c1"), ("shape", "c0")],
        )
        self.assertEqual(result.excluded, ())

    # {
    #   責務: [
    #     test_ties_across_methods_follow_method_input_order: 方式をまたぐ同点が方式の入力順になることを検証する
    #   ]
    #   処理: [
    #     1: 同点0.7の color と shape を入力順を変えて2回集計する
    #     2: 各回の先頭が入力で先に渡した方式になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_ties_across_methods_follow_method_input_order(self):
        first = MethodResult(method="color", candidates=tuple(make_candidates("color", [0.7])))
        second = MethodResult(method="shape", candidates=tuple(make_candidates("shape", [0.7])))
        result = aggregate_ensemble([first, second], top_n=2)
        self.assertEqual([c.method for c in result.selected], ["color", "shape"])
        result_swapped = aggregate_ensemble([second, first], top_n=2)
        self.assertEqual([c.method for c in result_swapped.selected], ["shape", "color"])

    # {
    #   責務: [
    #     test_missing_and_empty_methods_are_excluded_with_reason: 欠損と0件の方式を除外し理由を返すことを検証する
    #   ]
    #   処理: [
    #     1: 正常、欠損、0件の3方式を入力する
    #     2: 集計して正常方式の候補だけが選ばれることを確認する
    #     3: 除外が入力順に理由付きで返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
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

    # {
    #   責務: [
    #     test_all_methods_missing_returns_empty_selection: 全方式が欠損なら採用候補が空になることを検証する
    #   ]
    #   処理: [
    #     1: 欠損の方式が1件だけの集計を実行する
    #     2: 採用候補が空で除外が1件であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_all_methods_missing_returns_empty_selection(self):
        result = aggregate_ensemble([MethodResult(method="color", candidates=None)], top_n=2)
        self.assertEqual(result.selected, ())
        self.assertEqual(len(result.excluded), 1)

    # {
    #   責務: [
    #     test_no_methods_returns_empty_result: 方式が1件も無い場合に空の結果が返ることを検証する
    #   ]
    #   処理: [
    #     1: 空の方式結果列で集計する
    #     2: 既定値の EnsembleResult と等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_methods_returns_empty_result(self):
        result = aggregate_ensemble([], top_n=2)
        self.assertEqual(result, EnsembleResult())

    # {
    #   責務: [
    #     test_rejects_duplicate_method_names: 方式名の重複を拒否することを検証する
    #   ]
    #   処理: [
    #     1: 同じ方式名の結果を2件入力する
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_duplicate_method_names(self):
        first = MethodResult(method="color", candidates=tuple(make_candidates("color", [0.1])))
        second = MethodResult(method="color", candidates=None)
        with self.assertRaises(ValueError):
            aggregate_ensemble([first, second], top_n=1)

    # {
    #   責務: [
    #     test_rejects_invalid_top_n_and_wrong_item_type: 不正な上位件数と要素型を拒否することを検証する
    #   ]
    #   処理: [
    #     1: top_n に 0 を渡して ValueError を確認する
    #     2: MethodResult 以外の要素を渡して ValueError を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_invalid_top_n_and_wrong_item_type(self):
        with self.assertRaises(ValueError):
            aggregate_ensemble([], top_n=0)
        with self.assertRaises(ValueError):
            aggregate_ensemble(["color"], top_n=1)  # type: ignore[list-item]


if __name__ == "__main__":
    unittest.main()
