from __future__ import annotations

import unittest

from comfyui_support_tools.shared.regen_decision import (
    CandidateVerdict,
    RegenAction,
    decide_regeneration,
)


# {
#   責務: [RegenDecisionTests: 判定列から再生成・採用・停止を決める純粋関数を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class RegenDecisionTests(unittest.TestCase):
    # {
    #   責務: [test_selects_highest_score_among_acceptable: 採用可能な候補のうち最高スコアを選ぶことを確認する]
    #   処理: [
    #     1: keep・warn・rejectの候補を混ぜた判定列を用意する
    #     2: 採用可能な候補の中で最高スコアのcand_bを選ぶことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_selects_highest_score_among_acceptable(self) -> None:
        verdicts = [
            CandidateVerdict("cand_a", "keep", 0.7),
            CandidateVerdict("cand_b", "warn", 0.9),
            CandidateVerdict("cand_c", "reject", 0.99),
        ]
        result = decide_regeneration(verdicts, attempts_used=0, max_retries=2)
        self.assertEqual(result.action, RegenAction.SELECT)
        self.assertEqual(result.selected_candidate_id, "cand_b")

    # {
    #   責務: [test_tie_breaks_by_input_order: 同点の候補は入力順で先頭を選ぶことを確認する]
    #   処理: [
    #     1: 同じスコアのkeep候補を入力順を変えて2回判定する
    #     2: どちらの場合も入力順で先頭の候補を選ぶことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_tie_breaks_by_input_order(self) -> None:
        first = [CandidateVerdict("x", "keep", 0.5), CandidateVerdict("y", "keep", 0.5)]
        second = [CandidateVerdict("y", "keep", 0.5), CandidateVerdict("x", "keep", 0.5)]
        self.assertEqual(decide_regeneration(first, 0, 1).selected_candidate_id, "x")
        self.assertEqual(decide_regeneration(second, 0, 1).selected_candidate_id, "y")

    # {
    #   責務: [test_rerolls_when_no_acceptable_and_budget_left: 採用可能な候補がなく回数に残りがあれば再生成することを確認する]
    #   処理: [
    #     1: rejectだけの判定列で残り回数がある状態を与える
    #     2: REROLLで採用候補IDがNoneになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_rerolls_when_no_acceptable_and_budget_left(self) -> None:
        verdicts = [
            CandidateVerdict("cand_a", "reject", 0.1),
            CandidateVerdict("cand_b", "retry", 0.2),
        ]
        result = decide_regeneration(verdicts, attempts_used=1, max_retries=2)
        self.assertEqual(result.action, RegenAction.REROLL)
        self.assertIsNone(result.selected_candidate_id)

    # {
    #   責務: [test_stops_when_retry_limit_reached: 再生成の上限に達したら停止することを確認する]
    #   処理: [
    #     1: attempts_usedがmax_retriesと同じ判定列を与える
    #     2: 再生成ではなくSTOPになり採用候補がないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stops_when_retry_limit_reached(self) -> None:
        verdicts = [CandidateVerdict("cand_a", "reroll", 0.1)]
        result = decide_regeneration(verdicts, attempts_used=3, max_retries=3)
        self.assertEqual(result.action, RegenAction.STOP)
        self.assertIsNone(result.selected_candidate_id)

    # {
    #   責務: [test_stops_when_no_acceptable_and_no_regenerate_request: 採用も再生成要求もない場合に停止することを確認する]
    #   処理: [
    #     1: manual_reviewとscore_onlyだけの判定列を与える
    #     2: 残り回数があってもSTOPになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stops_when_no_acceptable_and_no_regenerate_request(self) -> None:
        verdicts = [
            CandidateVerdict("cand_a", "manual_review", 0.4),
            CandidateVerdict("cand_b", "score_only", 0.6),
        ]
        result = decide_regeneration(verdicts, attempts_used=0, max_retries=5)
        self.assertEqual(result.action, RegenAction.STOP)

    # {
    #   責務: [test_acceptable_wins_over_regenerate_request: 採用可能な候補があれば再生成要求より採用を優先することを確認する]
    #   処理: [
    #     1: keepとrejectが混在し残り回数がある判定列を与える
    #     2: 再生成ではなくkeep候補をSELECTすることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_acceptable_wins_over_regenerate_request(self) -> None:
        verdicts = [
            CandidateVerdict("cand_a", "reject", 0.9),
            CandidateVerdict("cand_b", "keep", 0.2),
        ]
        result = decide_regeneration(verdicts, attempts_used=0, max_retries=3)
        self.assertEqual(result.action, RegenAction.SELECT)
        self.assertEqual(result.selected_candidate_id, "cand_b")

    # {
    #   責務: [test_same_input_gives_same_result: 同じ入力に対して毎回同じ結果を返すことを確認する]
    #   処理: [
    #     1: 同じ判定列で3回決定する
    #     2: 3回の結果が一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_gives_same_result(self) -> None:
        verdicts = [CandidateVerdict("a", "keep", 0.5), CandidateVerdict("b", "keep", 0.5)]
        results = {decide_regeneration(verdicts, 0, 1) for _ in range(3)}
        self.assertEqual(len(results), 1)

    # {
    #   責務: [test_rejects_empty_verdicts: 判定列が空の場合にValueErrorになることを確認する]
    #   処理: [
    #     1: 空の判定列でdecide_regenerationを呼ぶ
    #     2: ValueErrorが発生することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: ValueErrorが発生しない場合]
    # }
    def test_rejects_empty_verdicts(self) -> None:
        with self.assertRaises(ValueError):
            decide_regeneration([], attempts_used=0, max_retries=1)

    # {
    #   責務: [test_rejects_negative_or_non_int_limits: 回数に負の値や整数以外を渡すとValueErrorになることを確認する]
    #   処理: [
    #     1: 負のmax_retriesとbool型のattempts_usedをそれぞれ渡す
    #     2: どちらもValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: ValueErrorが発生しない場合]
    # }
    def test_rejects_negative_or_non_int_limits(self) -> None:
        verdicts = [CandidateVerdict("a", "reject", 0.1)]
        with self.assertRaises(ValueError):
            decide_regeneration(verdicts, attempts_used=0, max_retries=-1)
        with self.assertRaises(ValueError):
            decide_regeneration(verdicts, attempts_used=True, max_retries=1)

    # {
    #   責務: [test_candidate_verdict_rejects_invalid_values: 候補判定の不正な値を生成時に拒否することを確認する]
    #   処理: [
    #     1: 未対応のdecision、空のcandidate_id、bool型のscore、NaNのscoreをそれぞれ渡す
    #     2: 4件ともValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: ValueErrorが発生しない場合]
    # }
    def test_candidate_verdict_rejects_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            CandidateVerdict("a", "unknown_decision", 0.1)
        with self.assertRaises(ValueError):
            CandidateVerdict("  ", "keep", 0.1)
        with self.assertRaises(ValueError):
            CandidateVerdict("a", "keep", True)
        with self.assertRaises(ValueError):
            CandidateVerdict("a", "keep", float("nan"))
