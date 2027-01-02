from __future__ import annotations

import unittest

from comfyui_support_tools.shared.compute_budget import (
    BudgetUsage,
    ComputeBudget,
    budget_for_mode,
    exhausted_limit,
)


# {
#   責務: [ComputeBudgetTests: モード別予算と予算超過の判定を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class ComputeBudgetTests(unittest.TestCase):
    # {
    #   責務: [test_modes_grow_in_order: fast から overnight へ候補数と再生成数が増えることを確認する]
    #   処理: [
    #     1: 4モードの既定予算を作る
    #     2: 候補数と再生成数が低いモードから順に増えることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_modes_grow_in_order(self) -> None:
        budgets = [budget_for_mode(mode) for mode in ("fast", "standard", "quality", "overnight")]
        candidates = [budget.max_candidates for budget in budgets]
        retries = [budget.max_retries for budget in budgets]
        self.assertEqual(candidates, sorted(candidates))
        self.assertLess(candidates[0], candidates[-1])
        self.assertEqual(retries, sorted(retries))
        self.assertEqual(budgets[0].max_retries, 0)

    # {
    #   責務: [test_unknown_mode_is_rejected: 未知のモード名を拒否することを確認する]
    #   処理: [
    #     1: 未知のモード名で既定予算を作ろうとする
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_mode_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            budget_for_mode("maximum")

    # {
    #   責務: [test_fast_forbids_retry_and_repair: fastでは再生成と局所repairが即座に上限に達することを確認する]
    #   処理: [
    #     1: fastの予算と使用量0を用意する
    #     2: rerollとlocal_repairの判定で上限名が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_fast_forbids_retry_and_repair(self) -> None:
        budget = budget_for_mode("fast")
        usage = BudgetUsage()
        self.assertEqual(exhausted_limit(budget, usage, "reroll"), "retries")
        self.assertEqual(exhausted_limit(budget, usage, "local_repair"), "repairs")
        self.assertEqual(
            exhausted_limit(budget, BudgetUsage(candidates_used=1), "reroll"), "candidates"
        )
        custom = ComputeBudget("fast", 5, 0, 2, 0)
        self.assertEqual(exhausted_limit(custom, usage, "reroll"), "retries")
        self.assertEqual(exhausted_limit(custom, usage, "local_repair"), None)

    # {
    #   責務: [test_wall_time_and_cost_limits_apply_to_any_action: 時間と費用の上限が行動に関係なく効くことを確認する]
    #   処理: [
    #     1: 時間と費用に上限を持つ予算を作る
    #     2: 使用量が上限に達すると行動がなくてもwall_timeとcostが返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_wall_time_and_cost_limits_apply_to_any_action(self) -> None:
        budget = ComputeBudget("quality", 8, 2, 3, 1, max_wall_time_seconds=60.0, max_cost=1.5)
        self.assertEqual(exhausted_limit(budget, BudgetUsage(elapsed_seconds=60.0)), "wall_time")
        self.assertEqual(exhausted_limit(budget, BudgetUsage(cost=1.5)), "cost")
        self.assertIsNone(exhausted_limit(budget, BudgetUsage(elapsed_seconds=59.9, cost=1.4)))

    # {
    #   責務: [test_invalid_values_are_rejected: 負の上限・不正な使用量を拒否することを確認する]
    #   処理: [
    #     1: 負の候補数で予算を作ろうとしてValueErrorになることを確認する
    #     2: 負の使用量で BudgetUsage を作ろうとしてValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_values_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ComputeBudget("standard", -1, 0, 0, 0)
        with self.assertRaises(ValueError):
            BudgetUsage(retries_used=-1)
        with self.assertRaises(ValueError):
            BudgetUsage(cost=float("nan"))


if __name__ == "__main__":
    unittest.main()
