import sys
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[3] / "tools" / "context"
sys.path.insert(0, str(MODULE_DIR))

from context_budget import (  # noqa: E402
    ContextBudget,
    ContextItem,
    plan_reduction,
    validate_budget,
    validate_items,
)


# {
#   責務: [context_budget の予算検証・候補検証・縮約計画をユニットテストする]
#   フィールド: []
# }
class ContextBudgetTests(unittest.TestCase):
    # {
    #   責務: [予算内に全候補が収まる場合は何も落とさないことを確認する]
    #   処理: [1: 合計が上限以内の候補を作る, 2: 縮約計画を作る, 3: 全候補が残り超過が無いことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_keeps_everything_when_within_budget(self):
        items = [ContextItem("a", 3, 1), ContextItem("b", 4, 2)]
        plan = plan_reduction(items, ContextBudget(max_items=5, max_units=10))
        self.assertEqual(plan.keep, ("a", "b"))
        self.assertEqual(plan.drop, ())
        self.assertEqual(plan.kept_units, 7)
        self.assertFalse(plan.over_budget)

    # {
    #   責務: [件数上限では優先度の高い候補が残ることを確認する]
    #   処理: [1: 優先度の異なる3候補を作る, 2: 件数上限2で縮約計画を作る, 3: 優先度上位2件が残ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_count_limit_keeps_highest_priority(self):
        items = [ContextItem("a", 1, 1), ContextItem("b", 1, 5), ContextItem("c", 1, 3)]
        plan = plan_reduction(items, ContextBudget(max_items=2, max_units=100))
        self.assertEqual(plan.keep, ("b", "c"))
        self.assertEqual(plan.drop, ("a",))
        self.assertFalse(plan.over_budget)

    # {
    #   責務: [見積もりサイズ上限では収まらない大きい候補を飛ばして次を試すことを確認する]
    #   処理: [1: 大きい高優先度候補と小さい候補2件を作る, 2: サイズ上限6で縮約計画を作る, 3: 大きい候補が落ち小さい候補2件が残ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_units_limit_skips_large_item_and_continues(self):
        items = [
            ContextItem("big", 10, 9),
            ContextItem("small1", 3, 5),
            ContextItem("small2", 3, 4),
        ]
        plan = plan_reduction(items, ContextBudget(max_items=10, max_units=6))
        self.assertEqual(plan.keep, ("small1", "small2"))
        self.assertEqual(plan.drop, ("big",))
        self.assertEqual(plan.kept_units, 6)
        self.assertFalse(plan.over_budget)

    # {
    #   責務: [必須候補は予算を超えても落とされず、超過が報告されることを確認する]
    #   処理: [1: 必須候補2件と任意候補を作る, 2: 件数上限1で縮約計画を作る, 3: 必須候補が残り任意候補が落ち超過が報告されることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_required_items_are_kept_and_overflow_reported(self):
        items = [
            ContextItem("req1", 2, 0, required=True),
            ContextItem("opt", 1, 9),
            ContextItem("req2", 2, 0, required=True),
        ]
        plan = plan_reduction(items, ContextBudget(max_items=1, max_units=100))
        self.assertEqual(plan.keep, ("req1", "req2"))
        self.assertEqual(plan.drop, ("opt",))
        self.assertEqual(plan.kept_units, 4)
        self.assertTrue(plan.over_budget)

    # {
    #   責務: [必須候補がサイズ上限内なら超過と判定しないことを確認する]
    #   処理: [1: 必須候補を上限内に収まる量で作る, 2: 縮約計画を作る, 3: 超過が無いことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_required_within_budget_is_not_overflow(self):
        items = [ContextItem("req", 5, 0, required=True), ContextItem("opt", 5, 1)]
        plan = plan_reduction(items, ContextBudget(max_items=2, max_units=10))
        self.assertEqual(plan.keep, ("req", "opt"))
        self.assertFalse(plan.over_budget)

    # {
    #   責務: [同じ優先度の候補は入力順で選ばれ、keep と drop が入力順になることを確認する]
    #   処理: [1: 同優先度の3候補を入力順に作る, 2: 件数上限2で縮約計画を作る, 3: 先頭2件が残り入力順で返ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_ties_use_input_order(self):
        items = [ContextItem("x", 1, 2), ContextItem("y", 1, 2), ContextItem("z", 1, 2)]
        plan = plan_reduction(items, ContextBudget(max_items=2, max_units=10))
        self.assertEqual(plan.keep, ("x", "y"))
        self.assertEqual(plan.drop, ("z",))

    # {
    #   責務: [空の候補一覧は空の計画になることを確認する]
    #   処理: [1: 空の候補で縮約計画を作る, 2: 残す・落とすが空であることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_items_give_empty_plan(self):
        plan = plan_reduction([], ContextBudget(max_items=1, max_units=1))
        self.assertEqual(plan.keep, ())
        self.assertEqual(plan.drop, ())
        self.assertEqual(plan.kept_units, 0)
        self.assertFalse(plan.over_budget)

    # {
    #   責務: [不正な予算（0・真偽値・整数でない値）を拒否することを確認する]
    #   処理: [1: 各不正値の予算を作る, 2: validate_budget が ValueError を投げることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_budget_is_rejected(self):
        invalid = [
            ContextBudget(max_items=0, max_units=1),
            ContextBudget(max_items=1, max_units=0),
            ContextBudget(max_items=True, max_units=1),
            ContextBudget(max_items=1, max_units=1.5),
        ]
        for budget in invalid:
            with self.subTest(budget=budget):
                with self.assertRaises(ValueError):
                    validate_budget(budget)

    # {
    #   責務: [不正な候補（空key・重複key・負のサイズ・不正な型）を拒否することを確認する]
    #   処理: [1: 各不正な候補一覧を作る, 2: validate_items が ValueError を投げることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_items_are_rejected(self):
        invalid_lists = [
            [ContextItem("", 1)],
            [ContextItem("   ", 1)],
            [ContextItem("a", 1), ContextItem("a", 2)],
            [ContextItem("a", -1)],
            [ContextItem("a", True)],
            [ContextItem("a", 1, priority="high")],
            [ContextItem("a", 1, required="yes")],
        ]
        for items in invalid_lists:
            with self.subTest(items=items):
                with self.assertRaises(ValueError):
                    validate_items(items)

    # {
    #   責務: [plan_reduction が不正入力で例外を返し、入力を変更しないことを確認する]
    #   処理: [1: 不正な予算で縮約計画を作る, 2: ValueError になることを確認する, 3: 候補の列が変わらないことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_reduction_rejects_invalid_input_without_mutation(self):
        items = [ContextItem("a", 1, 1)]
        snapshot = list(items)
        with self.assertRaises(ValueError):
            plan_reduction(items, ContextBudget(max_items=0, max_units=1))
        self.assertEqual(items, snapshot)


if __name__ == "__main__":
    unittest.main()
