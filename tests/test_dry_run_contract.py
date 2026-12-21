"""Tests for the Dry Run / Preview / Apply contract."""

import dataclasses
import unittest

from src.comfyui_support_tools.shared.dry_run_contract import (
    PlannedAction,
    build_apply_plan,
    require_confirmation,
)


# {
#   責務: [DryRunContractTests: Dry Run / Apply契約の確認要否・検証・不変性を検証する]
#   フィールド: []
#   処理: [非破壊の少件数計画は確認不要で通ることを確かめる, 破壊的・一括の計画は確認が必要で確認済みなら通ることを確かめる, 空の操作名を拒否することを確かめる, 計画が不変であることを確かめる]
# }
class DryRunContractTests(unittest.TestCase):
    # {
    #   責務: [test_non_destructive_small_plan_passes_without_confirmation: 非破壊かつ少件数の計画は確認なしで通ることを検証する]
    #   処理: [非破壊の操作を2件含む計画を作る, 確認なしでrequire_confirmationを呼ぶ, 例外が出ないことを確かめる]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_non_destructive_small_plan_passes_without_confirmation(self) -> None:
        plan = build_apply_plan(
            [
                PlannedAction(target="a.png", operation="rename", destructive=False),
                PlannedAction(target="b.png", operation="tag", destructive=False),
            ]
        )
        self.assertEqual(plan.destructive_count, 0)
        self.assertFalse(plan.bulk)
        require_confirmation(plan, confirmed=False)

    # {
    #   責務: [test_destructive_plan_requires_confirmation: 破壊的操作を含む計画は確認なしで拒否されることを検証する]
    #   処理: [破壊的操作を1件含む計画を作る, 確認なしでPermissionErrorになることを確かめる]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_destructive_plan_requires_confirmation(self) -> None:
        plan = build_apply_plan(
            [PlannedAction(target="a.png", operation="delete", destructive=True)]
        )
        self.assertEqual(plan.destructive_count, 1)
        with self.assertRaises(PermissionError):
            require_confirmation(plan, confirmed=False)

    # {
    #   責務: [test_bulk_plan_requires_confirmation: 閾値以上の件数の計画は確認なしで拒否されることを検証する]
    #   処理: [閾値2で非破壊の操作を2件含む計画を作る, bulkがTrueであることを確かめる, 確認なしでPermissionErrorになることを確かめる]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_bulk_plan_requires_confirmation(self) -> None:
        plan = build_apply_plan(
            [
                PlannedAction(target="a.png", operation="tag", destructive=False),
                PlannedAction(target="b.png", operation="tag", destructive=False),
            ],
            bulk_threshold=2,
        )
        self.assertTrue(plan.bulk)
        with self.assertRaises(PermissionError):
            require_confirmation(plan, confirmed=False)

    # {
    #   責務: [test_confirmed_plan_passes: 確認済みであれば破壊的・一括の計画も通ることを検証する]
    #   処理: [破壊的かつ一括の計画を作る, confirmed=Trueで例外が出ないことを確かめる]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_confirmed_plan_passes(self) -> None:
        plan = build_apply_plan(
            [
                PlannedAction(target="a.png", operation="delete", destructive=True),
                PlannedAction(target="b.png", operation="delete", destructive=True),
            ],
            bulk_threshold=2,
        )
        self.assertTrue(plan.bulk)
        require_confirmation(plan, confirmed=True)

    # {
    #   責務: [test_empty_operation_raises_value_error: 空の操作名がValueErrorになることを検証する]
    #   処理: [operationを空文字にしてPlannedActionを作る, ValueErrorになることを確かめる, targetが空の場合も同様にValueErrorになることを確かめる]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_empty_operation_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            PlannedAction(target="a.png", operation="", destructive=False)
        with self.assertRaises(ValueError):
            PlannedAction(target="", operation="tag", destructive=False)

    # {
    #   責務: [test_plan_is_immutable: ApplyPlanとPlannedActionが変更できないことを検証する]
    #   処理: [計画のdestructive_countへ代入を試みてFrozenInstanceErrorになることを確かめる, 操作のtargetへ代入を試みて同様になることを確かめる, actionsがタプルであることを確かめる]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_plan_is_immutable(self) -> None:
        action = PlannedAction(target="a.png", operation="tag", destructive=False)
        plan = build_apply_plan([action])
        with self.assertRaises(dataclasses.FrozenInstanceError):
            plan.destructive_count = 5  # type: ignore[misc]
        with self.assertRaises(dataclasses.FrozenInstanceError):
            action.target = "b.png"  # type: ignore[misc]
        self.assertIsInstance(plan.actions, tuple)


if __name__ == "__main__":
    unittest.main()
