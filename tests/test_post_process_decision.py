from __future__ import annotations

import unittest

from comfyui_support_tools.shared.compute_budget import BudgetUsage, budget_for_mode
from comfyui_support_tools.shared.post_process_decision import (
    CandidateFinding,
    StopPolicy,
    decide_next_step,
)
from comfyui_support_tools.shared.regen_decision import CandidateVerdict


# {
#   責務: [PostProcessDecisionTests: 判定と予算から次の一手を決める純粋関数の振る舞いを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PostProcessDecisionTests(unittest.TestCase):
    # {
    #   責務: [_finding: テスト用の候補判定を作る]
    #   処理: [1: 候補ID・判定・スコアから CandidateFinding を作り、補助情報は引数で渡す]
    #   引数: [
    #     candidate_id: 候補ID
    #     decision: 判定の種類
    #     score: 評価値
    #     **extra: CandidateFinding の補助情報（target_region など）
    #   ]
    #   戻り値: [CandidateFinding: テスト用の判定]
    # }
    def _finding(
        self, candidate_id: str, decision: str, score: float, **extra: object
    ) -> CandidateFinding:
        return CandidateFinding(CandidateVerdict(candidate_id, decision, score), **extra)

    # {
    #   責務: [test_keep_selects_best_acceptable: 採用可能な候補があれば最高スコアを keep で選ぶことを確認する]
    #   処理: [
    #     1: keep・rejectの候補を混ぜて判定する
    #     2: 採用候補 cand_b の keep が返り、scores と candidate_refs が入力全体を含むことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_keep_selects_best_acceptable(self) -> None:
        findings = [
            self._finding("cand_a", "keep", 0.7),
            self._finding("cand_b", "warn", 0.9),
            self._finding("cand_c", "reject", 0.99),
        ]
        result = decide_next_step(findings, budget_for_mode("standard"), BudgetUsage())
        self.assertEqual(result.action, "keep")
        self.assertEqual(result.selected_candidate_id, "cand_b")
        self.assertEqual(result.candidate_refs, ("cand_a", "cand_b", "cand_c"))
        self.assertEqual(result.scores["cand_c"], 0.99)

    # {
    #   責務: [test_local_repair_returned_with_region: 局所領域がある local_repair を全再生成より優先して返すことを確認する]
    #   処理: [
    #     1: 局所領域付きの local_repair 判定を1件与える
    #     2: action が local_repair で target_region が引き継がれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_local_repair_returned_with_region(self) -> None:
        findings = [
            self._finding(
                "cand_a", "local_repair", 0.4, target_region={"x": 10, "y": 20, "w": 64, "h": 64}
            ),
        ]
        result = decide_next_step(findings, budget_for_mode("standard"), BudgetUsage())
        self.assertEqual(result.action, "local_repair")
        self.assertEqual(result.target_region, {"x": 10, "y": 20, "w": 64, "h": 64})
        self.assertIsNone(result.selected_candidate_id)

    # {
    #   責務: [test_local_repair_without_region_falls_back_to_reroll: 局所領域がなければ再生成へ切り替えることを確認する]
    #   処理: [
    #     1: 領域のない local_repair 判定を与える
    #     2: action が reroll になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_local_repair_without_region_falls_back_to_reroll(self) -> None:
        findings = [self._finding("cand_a", "local_repair", 0.4)]
        result = decide_next_step(findings, budget_for_mode("standard"), BudgetUsage())
        self.assertEqual(result.action, "reroll")

    # {
    #   責務: [test_parameter_and_backend_actions: parameter_adjust と switch_backend を差分・切替先つきで返すことを確認する]
    #   処理: [
    #     1: parameter差分つきの候補を与えて parameter_adjust を確認する
    #     2: 切替先つきの候補を与えて switch_backend を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_parameter_and_backend_actions(self) -> None:
        budget = budget_for_mode("quality")
        adjust = decide_next_step(
            [self._finding("cand_a", "parameter_adjust", 0.3, parameter_delta={"cfg": -1.0})],
            budget,
            BudgetUsage(),
        )
        self.assertEqual(adjust.action, "parameter_adjust")
        self.assertEqual(adjust.parameter_delta, {"cfg": -1.0})
        switch = decide_next_step(
            [self._finding("cand_a", "switch_backend", 0.3, preferred_backend="a1111")],
            budget,
            BudgetUsage(),
        )
        self.assertEqual(switch.action, "switch_backend")
        self.assertEqual(switch.preferred_backend, "a1111")

    # {
    #   責務: [test_fast_budget_stops_reroll_loop: fastの予算では再生成要求でも無限に再生成せず停止することを確認する]
    #   処理: [
    #     1: rejectだけの判定と fast 予算を用意し、候補数の上限に達した使用量を与える
    #     2: action が none になり stop_reason が入ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_fast_budget_stops_reroll_loop(self) -> None:
        findings = [self._finding("cand_a", "reject", 0.2)]
        result = decide_next_step(findings, budget_for_mode("fast"), BudgetUsage(candidates_used=1))
        self.assertEqual(result.action, "none")
        self.assertIsNotNone(result.stop_reason)

    # {
    #   責務: [test_reroll_consumes_budget_then_stops: 再生成の残りがあれば reroll、尽きたら停止することを確認する]
    #   処理: [
    #     1: standard 予算で再生成の残りがある使用量を与え reroll を確認する
    #     2: 再生成の回数を使い切った使用量では停止することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_reroll_consumes_budget_then_stops(self) -> None:
        findings = [self._finding("cand_a", "reroll", 0.2)]
        budget = budget_for_mode("standard")
        self.assertEqual(decide_next_step(findings, budget, BudgetUsage()).action, "reroll")
        exhausted = BudgetUsage(candidates_used=1, retries_used=1)
        self.assertEqual(decide_next_step(findings, budget, exhausted).action, "none")

    # {
    #   責務: [test_stops_when_score_stalls: 直近の改善が下限未満なら早期停止することを確認する]
    #   処理: [
    #     1: 改善が止まったベストスコアの履歴を与える
    #     2: 停止理由が停滞になることを確認する
    #     3: 改善が続いている履歴では停止しないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stops_when_score_stalls(self) -> None:
        findings = [self._finding("cand_a", "reroll", 0.3)]
        budget = budget_for_mode("quality")
        stalled = decide_next_step(
            findings, budget, BudgetUsage(), score_trail=[0.3, 0.3, 0.3, 0.3]
        )
        self.assertEqual(stalled.action, "none")
        self.assertIn("停滞", stalled.stop_reason)
        improving = decide_next_step(
            findings, budget, BudgetUsage(), score_trail=[0.1, 0.2, 0.3, 0.4]
        )
        self.assertEqual(improving.action, "reroll")

    # {
    #   責務: [test_stops_when_same_failure_repeats: 同じ失敗が続いたら停止し、失敗が変われば続けることを確認する]
    #   処理: [
    #     1: 同じ失敗理由が3回続く履歴で停止することを確認する
    #     2: 失敗理由が混ざる履歴では停止しないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stops_when_same_failure_repeats(self) -> None:
        findings = [self._finding("cand_a", "reroll", 0.3)]
        budget = budget_for_mode("overnight")
        repeated = decide_next_step(
            findings, budget, BudgetUsage(), failure_trail=["hands", "hands", "hands"]
        )
        self.assertEqual(repeated.action, "none")
        mixed = decide_next_step(
            findings, budget, BudgetUsage(), failure_trail=["hands", "face", "hands"]
        )
        self.assertEqual(mixed.action, "reroll")

    # {
    #   責務: [test_escalate_budget_returns_next_mode: escalate_budget が次のモードの予算を返し、最大では停止することを確認する]
    #   処理: [
    #     1: quality の予算で escalate_budget を与え next_budget が overnight になることを確認する
    #     2: overnight で escalate_budget を与え停止することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_escalate_budget_returns_next_mode(self) -> None:
        findings = [self._finding("cand_a", "escalate_budget", 0.5)]
        result = decide_next_step(findings, budget_for_mode("quality"), BudgetUsage())
        self.assertEqual(result.action, "escalate_budget")
        self.assertEqual(result.next_budget.mode, "overnight")
        at_max = decide_next_step(findings, budget_for_mode("overnight"), BudgetUsage())
        self.assertEqual(at_max.action, "none")

    # {
    #   責務: [test_invalid_inputs_are_rejected: 空の判定列・候補ID重複・不正な履歴を拒否することを確認する]
    #   処理: [
    #     1: 空の判定列でValueErrorになることを確認する
    #     2: 同じ候補IDの重複でValueErrorになることを確認する
    #     3: 不正な失敗理由の履歴でValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_inputs_are_rejected(self) -> None:
        budget = budget_for_mode("standard")
        with self.assertRaises(ValueError):
            decide_next_step([], budget, BudgetUsage())
        duplicated = [self._finding("cand_a", "keep", 0.5), self._finding("cand_a", "warn", 0.6)]
        with self.assertRaises(ValueError):
            decide_next_step(duplicated, budget, BudgetUsage())
        with self.assertRaises(ValueError):
            decide_next_step(
                [self._finding("cand_a", "reroll", 0.3)], budget, BudgetUsage(), failure_trail=[""]
            )

    # {
    #   責務: [test_stop_policy_rejects_invalid_window: 停止基準の不正な窓の値を拒否することを確認する]
    #   処理: [
    #     1: stall_window が0の StopPolicy を作ろうとしてValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_stop_policy_rejects_invalid_window(self) -> None:
        with self.assertRaises(ValueError):
            StopPolicy(stall_window=0)


if __name__ == "__main__":
    unittest.main()
