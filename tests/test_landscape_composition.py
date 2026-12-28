from __future__ import annotations

import unittest

from comfyui_support_tools.shared.landscape_composition import (
    HORIZON_RATIOS,
    SUBJECT_POSITIONS,
    CompositionCandidate,
    build_composition_candidates,
    rank_compositions,
    score_composition,
)


# {
#   責務: [LandscapeCompositionTests: 構図候補の生成・採点・順位付けの純粋関数を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class LandscapeCompositionTests(unittest.TestCase):
    # {
    #   責務: [test_build_is_deterministic: 同じcountから同じ構図候補が作られることを確認する]
    #   処理: [
    #     1: 同じcountで2回候補を作る
    #     2: 両者が完全に一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_is_deterministic(self) -> None:
        first = build_composition_candidates(10)
        second = build_composition_candidates(10)
        self.assertEqual(first, second)

    # {
    #   責務: [test_build_returns_requested_count_with_unique_ids: 指定数の候補が重複なしのIDで作られることを確認する]
    #   処理: [
    #     1: count=5で候補を作る
    #     2: 件数が5であることを確認する
    #     3: candidate_idが重複していないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_returns_requested_count_with_unique_ids(self) -> None:
        candidates = build_composition_candidates(5)
        self.assertEqual(len(candidates), 5)
        ids = [candidate.candidate_id for candidate in candidates]
        self.assertEqual(len(set(ids)), 5)

    # {
    #   責務: [test_build_covers_full_combination_range: 候補の上限数まで作れて、それ以上は拒否されることを確認する]
    #   処理: [
    #     1: 総組み合わせ数ぶんの候補が作れることを確認する
    #     2: 総組み合わせ数を1つ超えると ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 上限を超えた件数を指定した場合（テスト内で期待として捕捉）]
    # }
    def test_build_covers_full_combination_range(self) -> None:
        maximum = len(HORIZON_RATIOS) * len(SUBJECT_POSITIONS)
        self.assertEqual(len(build_composition_candidates(maximum)), maximum)
        with self.assertRaises(ValueError):
            build_composition_candidates(maximum + 1)

    # {
    #   責務: [test_build_rejects_invalid_count: 不正な件数（0・負数・bool・小数）を拒否することを確認する]
    #   処理: [
    #     1: countが0・負数・True・小数の場合にValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 不正な件数を指定した場合（テスト内で期待として捕捉）]
    # }
    def test_build_rejects_invalid_count(self) -> None:
        for invalid in (0, -1, True, 2.0):
            with self.subTest(count=invalid), self.assertRaises(ValueError):
                build_composition_candidates(invalid)  # type: ignore[arg-type]

    # {
    #   責務: [test_centered_horizon_scores_zero: 地平線が中央にある候補の地平線の点が0になることを確認する]
    #   処理: [
    #     1: 地平線0.5・主題が三分割線の交点の候補を採点する
    #     2: 地平線の点が0、主題の点が1、総合点が0.5になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_centered_horizon_scores_zero(self) -> None:
        candidate = CompositionCandidate("c", 0.5, 1 / 3, 1 / 3)
        score = score_composition(candidate)
        self.assertAlmostEqual(score.horizon_score, 0.0)
        self.assertAlmostEqual(score.subject_score, 1.0)
        self.assertAlmostEqual(score.total_score, 0.5)

    # {
    #   責務: [test_subject_at_center_scores_zero: 主題が画面中央にあると主題の点が0になることを確認する]
    #   処理: [
    #     1: 主題を(0.5, 0.5)に置いた候補を採点する
    #     2: 主題の点が0になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_subject_at_center_scores_zero(self) -> None:
        candidate = CompositionCandidate("c", 0.25, 0.5, 0.5)
        self.assertAlmostEqual(score_composition(candidate).subject_score, 0.0)

    # {
    #   責務: [test_horizon_far_from_center_scores_full: 地平線が中央から十分離れていれば地平線の点が1になることを確認する]
    #   処理: [
    #     1: 地平線を0.2に置いた候補を採点する
    #     2: 地平線の点が1になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_horizon_far_from_center_scores_full(self) -> None:
        candidate = CompositionCandidate("c", 0.2, 0.9, 0.9)
        self.assertAlmostEqual(score_composition(candidate).horizon_score, 1.0)

    # {
    #   責務: [test_rank_orders_by_total_descending_and_keeps_input_order_on_tie: 総合点の降順に並び、同点は入力順になることを確認する]
    #   処理: [
    #     1: 同点の候補2つ（先頭と後尾）と、より低い候補を並べる
    #     2: 採点順が総合点の降順になることを確認する
    #     3: 同点の2つが入力順（先頭→後尾）で並ぶことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rank_orders_by_total_descending_and_keeps_input_order_on_tie(self) -> None:
        tie_first = CompositionCandidate("tie-first", 0.2, 1 / 3, 1 / 3)
        low = CompositionCandidate("low", 0.5, 0.5, 0.5)
        tie_second = CompositionCandidate("tie-second", 0.2, 2 / 3, 2 / 3)
        ranked = rank_compositions((tie_first, low, tie_second))
        totals = [score.total_score for score in ranked]
        self.assertEqual(totals, sorted(totals, reverse=True))
        self.assertEqual(ranked[-1].candidate_id, "low")
        self.assertEqual(
            [score.candidate_id for score in ranked[:2]],
            ["tie-first", "tie-second"],
        )

    # {
    #   責務: [test_candidate_rejects_invalid_values: 候補の不正な値（空ID・範囲外・非有限・bool）を拒否することを確認する]
    #   処理: [
    #     1: 空のcandidate_id、1を超える比率、NaN、boolの比率を順に与える
    #     2: いずれもValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 不正な値を与えた場合（テスト内で期待として捕捉）]
    # }
    def test_candidate_rejects_invalid_values(self) -> None:
        invalid_cases = [
            ("", 0.5, 0.5, 0.5),
            ("c", 1.5, 0.5, 0.5),
            ("c", 0.5, float("nan"), 0.5),
            ("c", 0.5, 0.5, True),
        ]
        for case in invalid_cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                CompositionCandidate(*case)


if __name__ == "__main__":
    unittest.main()
