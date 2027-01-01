"""Tests for Touka shape/appearance candidate pure logic (Issue #65 stage 1)."""

import unittest

from src.comfyui_support_tools.shared.shape_candidates import (
    PROVENANCE_INFERRED,
    PROVENANCE_OBSERVED,
    ColorCandidate,
    ShapeHypothesis,
    accept_shape_hypotheses,
    build_color_candidates,
    build_conservative_candidate,
    build_shape_hypotheses,
    refine_candidates,
    reprojection_distance,
    score_candidate,
)

# テスト用の観測色（赤寄り2色と青1色）
_OBSERVED = ((250, 10, 10), (240, 20, 30), (10, 10, 250))
# テスト用の基準形状と目標形状（同じ次元）
_BASE = (1.0, 2.0, 3.0)
_TARGET = (1.2, 2.1, 2.8)


# {
#   責務: [_seed_initial: テスト用の初期候補（形状仮説と色候補の組）を作る]
#   処理: [形状仮説を作り、観測色の候補のうち先頭の色と組み合わせる]
#   引数: []
#   戻り値: [tuple[tuple[ShapeHypothesis, ColorCandidate], ...]: 初期候補の一覧]
# }
def _seed_initial():
    shapes = build_shape_hypotheses(_BASE, count=3, spread=0.5, seed=7)
    colors = build_color_candidates(_OBSERVED)
    return tuple((shape, colors[index % len(colors)]) for index, shape in enumerate(shapes))


# {
#   責務: [ShapeHypothesisTests: 形状仮説の生成・受理の振る舞いを検証する]
#   フィールド: [なし（各test_メソッドが個別の振る舞いを検証する）]
#   処理: [決定性、幅の遵守、不正引数の拒否、重複の除外を個別テストで確かめる]
# }
class ShapeHypothesisTests(unittest.TestCase):
    # {
    #   責務: [ShapeHypothesisTests.test_build_is_deterministic: 同じ種なら同じ形状仮説が作られることを確認する]
    #   処理: [同じ引数で2回作り、一致と先頭が基準形状であることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_build_is_deterministic(self):
        first = build_shape_hypotheses(_BASE, count=4, spread=0.3, seed=11)
        second = build_shape_hypotheses(_BASE, count=4, spread=0.3, seed=11)
        self.assertEqual(first, second)
        self.assertEqual(first[0].params, _BASE)
        self.assertEqual(len(first), 4)

    # {
    #   責務: [ShapeHypothesisTests.test_spread_bounds_parameters: 生成パラメータがspread以内に収まることを確認する]
    #   処理: [多数の仮説を作り、各パラメータの基準からの差が幅以内か確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_spread_bounds_parameters(self):
        hypotheses = build_shape_hypotheses(_BASE, count=20, spread=0.2, seed=3)
        for hypothesis in hypotheses[1:]:
            for value, base in zip(hypothesis.params, _BASE, strict=True):
                self.assertLessEqual(abs(value - base), 0.2)

    # {
    #   責務: [ShapeHypothesisTests.test_invalid_arguments_raise: 不正な引数が拒否されることを確認する]
    #   処理: [件数0、負の幅、不正な信頼度、空の識別子を順に与えて例外を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_invalid_arguments_raise(self):
        with self.assertRaises(ValueError):
            build_shape_hypotheses(_BASE, count=0, spread=0.1, seed=1)
        with self.assertRaises(ValueError):
            build_shape_hypotheses(_BASE, count=2, spread=-0.1, seed=1)
        with self.assertRaises(ValueError):
            ShapeHypothesis("a", _BASE, 1.5, "src")
        with self.assertRaises(ValueError):
            ShapeHypothesis("", _BASE, 0.5, "src")

    # {
    #   責務: [ShapeHypothesisTests.test_accept_drops_duplicates: 受理処理が同じ識別子の重複を除外することを確認する]
    #   処理: [同じshape_idの仮説を含む一覧を渡し、受理数と除外された識別子を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_accept_drops_duplicates(self):
        first = ShapeHypothesis("a", _BASE, 0.9, "src")
        duplicate = ShapeHypothesis("a", _BASE, 0.1, "src")
        second = ShapeHypothesis("b", _BASE, 0.5, "src")
        accepted, rejected = accept_shape_hypotheses((first, duplicate, second))
        self.assertEqual(accepted, (first, second))
        self.assertEqual(rejected, ("a",))


# {
#   責務: [ColorAndReprojectionTests: 色候補のprovenanceと観測色への再投影距離を検証する]
#   フィールド: [なし（各test_メソッドが個別の振る舞いを検証する）]
#   処理: [観測由来と推論由来の区別、最近傍距離、推論ペナルティ、次元不一致を確かめる]
# }
class ColorAndReprojectionTests(unittest.TestCase):
    # {
    #   責務: [ColorAndReprojectionTests.test_color_candidates_mark_provenance: 観測色と推論補完色のprovenanceを区別できることを確認する]
    #   処理: [観測色から候補を作り、観測由来の数と末尾の推論由来色を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_color_candidates_mark_provenance(self):
        candidates = build_color_candidates(_OBSERVED)
        observed = [item for item in candidates if item.provenance == PROVENANCE_OBSERVED]
        inferred = [item for item in candidates if item.provenance == PROVENANCE_INFERRED]
        self.assertEqual(len(observed), 3)
        self.assertEqual(len(inferred), 1)
        self.assertEqual(candidates[-1].provenance, PROVENANCE_INFERRED)

    # {
    #   責務: [ColorAndReprojectionTests.test_single_observed_color_has_no_inferred: 観測色が1色だけなら推論補完色を作らないことを確認する]
    #   処理: [1色の観測から候補を作り、全てがobservedであることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_single_observed_color_has_no_inferred(self):
        candidates = build_color_candidates(((1, 2, 3),))
        self.assertEqual(candidates, (ColorCandidate((1, 2, 3), PROVENANCE_OBSERVED),))

    # {
    #   責務: [ColorAndReprojectionTests.test_reprojection_distance_uses_nearest: 再投影距離が最近傍の観測色までの距離になることを確認する]
    #   処理: [観測色そのものの距離が0、離れた色の距離が最近傍までのユークリッド距離と一致することを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_reprojection_distance_uses_nearest(self):
        self.assertEqual(reprojection_distance((250, 10, 10), _OBSERVED), 0.0)
        self.assertAlmostEqual(reprojection_distance((0, 0, 0), ((3, 4, 0),)), 5.0)

    # {
    #   責務: [ColorAndReprojectionTests.test_empty_observed_raises: 観測色が空の場合に拒否されることを確認する]
    #   処理: [空の観測色で距離と色候補の生成を呼び、例外を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_empty_observed_raises(self):
        with self.assertRaises(ValueError):
            reprojection_distance((0, 0, 0), ())
        with self.assertRaises(ValueError):
            build_color_candidates(())

    # {
    #   責務: [ColorAndReprojectionTests.test_inferred_color_is_penalized: 推論由来の色がペナルティで減点されることを確認する]
    #   処理: [同じ色をobservedとinferredで比べ、inferredの方がスコアが低いことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_inferred_color_is_penalized(self):
        shape = ShapeHypothesis("s", _BASE, 1.0, "src")
        observed_score = score_candidate(
            shape, ColorCandidate((250, 10, 10), PROVENANCE_OBSERVED), _OBSERVED, _TARGET
        )
        inferred_score = score_candidate(
            shape, ColorCandidate((250, 10, 10), PROVENANCE_INFERRED), _OBSERVED, _TARGET
        )
        self.assertLess(inferred_score, observed_score)

    # {
    #   責務: [ColorAndReprojectionTests.test_dimension_mismatch_raises: 形状の次元が目標と違う場合に拒否されることを確認する]
    #   処理: [次元の違う目標でスコア化を呼び、例外を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_dimension_mismatch_raises(self):
        shape = ShapeHypothesis("s", _BASE, 1.0, "src")
        with self.assertRaises(ValueError):
            score_candidate(
                shape, ColorCandidate((1, 1, 1), PROVENANCE_OBSERVED), _OBSERVED, (1.0,)
            )


# {
#   責務: [RefinementTests: 反復Refinementと保守的候補の振る舞いを検証する]
#   フィールド: [なし（各test_メソッドが個別の振る舞いを検証する）]
#   処理: [スコアの非悪化、決定性、保証候補の存在、引数検証を確かめる]
# }
class RefinementTests(unittest.TestCase):
    # {
    #   責務: [RefinementTests.test_refinement_does_not_decrease_score: 反復後の最良スコアが初期を下回らず、履歴が記録されることを確認する]
    #   処理: [初期候補でrefinementを実行し、最終最良が初期最良以上で各段のスコア変化が記録されていることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_refinement_does_not_decrease_score(self):
        result = refine_candidates(
            _seed_initial(), _OBSERVED, _TARGET, iterations=5, keep=2, seed=42
        )
        self.assertGreaterEqual(result.candidates[0].score, result.initial_best_score)
        self.assertGreaterEqual(len(result.history), 1)
        for step in result.history:
            self.assertGreaterEqual(step.best_score_after, step.best_score_before)
            self.assertGreaterEqual(step.accepted, 0)

    # {
    #   責務: [RefinementTests.test_refinement_is_deterministic: 同じ入力と種で同じ結果になることを確認する]
    #   処理: [同じ引数でrefinementを2回実行し、結果が完全一致することを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_refinement_is_deterministic(self):
        first = refine_candidates(_seed_initial(), _OBSERVED, _TARGET, iterations=4, keep=2, seed=9)
        second = refine_candidates(
            _seed_initial(), _OBSERVED, _TARGET, iterations=4, keep=2, seed=9
        )
        self.assertEqual(first, second)

    # {
    #   責務: [RefinementTests.test_conservative_candidate_always_present: 保守的な候補が必ず結果に含まれ、観測由来のみであることを確認する]
    #   処理: [refinement結果に保証候補が含まれ、その色がobservedであることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_conservative_candidate_always_present(self):
        result = refine_candidates(
            _seed_initial(), _OBSERVED, _TARGET, iterations=3, keep=1, seed=5
        )
        self.assertEqual(result.conservative.color.provenance, PROVENANCE_OBSERVED)
        self.assertIn(result.conservative, result.candidates)

    # {
    #   責務: [RefinementTests.test_zero_iterations_keeps_initial: 反復0回では初期候補の最良だけが返ることを確認する]
    #   処理: [iterations=0で実行し、履歴が空で保証候補を含む結果になることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_zero_iterations_keeps_initial(self):
        result = refine_candidates(
            _seed_initial(), _OBSERVED, _TARGET, iterations=0, keep=2, seed=1
        )
        self.assertEqual(result.history, ())
        self.assertIn(result.conservative, result.candidates)

    # {
    #   責務: [RefinementTests.test_invalid_refinement_arguments_raise: 不正なrefinement引数が拒否されることを確認する]
    #   処理: [空の初期候補、負の反復数、0の保持数、範囲外のstepを与えて例外を確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_invalid_refinement_arguments_raise(self):
        with self.assertRaises(ValueError):
            refine_candidates((), _OBSERVED, _TARGET, iterations=1, keep=1, seed=1)
        with self.assertRaises(ValueError):
            refine_candidates(_seed_initial(), _OBSERVED, _TARGET, iterations=-1, keep=1, seed=1)
        with self.assertRaises(ValueError):
            refine_candidates(_seed_initial(), _OBSERVED, _TARGET, iterations=1, keep=0, seed=1)
        with self.assertRaises(ValueError):
            refine_candidates(
                _seed_initial(), _OBSERVED, _TARGET, iterations=1, keep=1, seed=1, step=0.0
            )

    # {
    #   責務: [RefinementTests.test_conservative_candidate_standalone: 保守的候補が単独で作れることを確認する]
    #   処理: [基準形状と観測色から保証候補を作り、反復段0で観測由来の色であることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_conservative_candidate_standalone(self):
        base = ShapeHypothesis("base", _BASE, 1.0, "src")
        candidate = build_conservative_candidate(base, _OBSERVED, _TARGET)
        self.assertEqual(candidate.iteration, 0)
        self.assertEqual(candidate.color.provenance, PROVENANCE_OBSERVED)


if __name__ == "__main__":
    unittest.main()
