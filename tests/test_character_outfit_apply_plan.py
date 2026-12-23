"""Tests for the deterministic outfit application plan."""

import unittest
from dataclasses import FrozenInstanceError

from src.comfyui_support_tools.applications.character_registry.process.processing.character_outfit_apply_plan import (
    OUTFIT_CATEGORIES,
    OutfitApplicationStep,
    plan_outfit_application,
)


# {
#   責務: [CharacterOutfitApplyPlanTest: 衣装差分の適用計画が決定的で、抑制と隠し属性を分けることを検証する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [固定順、カテゴリ抑制、innerwearの分離、重複、入力検証を確認する]
# }
class CharacterOutfitApplyPlanTest(unittest.TestCase):
    """Keep the outfit apply order fixed and separate suppressed or hidden traits."""

    # {
    #   責務: [test_order_is_fixed_regardless_of_input_order: 入力の辞書順に関係なく固定順で並ぶことを検証する]
    #   処理: [逆順のカテゴリ辞書で計画を作り、OUTFIT_CATEGORIES順の手順を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_order_is_fixed_regardless_of_input_order(self) -> None:
        traits = {
            "accessory": ("hair ribbon",),
            "outerwear": ("blue jacket",),
            "footwear": ("loafers",),
        }

        plan = plan_outfit_application(traits)

        self.assertEqual(
            [step.category for step in plan.steps],
            ["footwear", "outerwear", "accessory"],
        )
        self.assertEqual(plan.traits_for("apply"), ("loafers", "blue jacket", "hair ribbon"))

    # {
    #   責務: [test_suppressed_category_is_removed_and_others_are_kept: 指定カテゴリだけ抑制し他は適用することを検証する]
    #   処理: [outerwearを抑制し、footwearが適用、outerwearがsuppressになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_suppressed_category_is_removed_and_others_are_kept(self) -> None:
        traits = {"outerwear": ("blue jacket",), "footwear": ("loafers",)}

        plan = plan_outfit_application(traits, suppressed_categories=("outerwear",))

        self.assertEqual(plan.traits_for("suppress"), ("blue jacket",))
        self.assertEqual(plan.traits_for("apply"), ("loafers",))

    # {
    #   責務: [test_innerwear_is_routed_to_visibility_not_applied: innerwearを常時適用せず隠し属性として分けることを検証する]
    #   処理: [innerwearの特徴がvisibility動作になり、applyに含まれないことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_innerwear_is_routed_to_visibility_not_applied(self) -> None:
        plan = plan_outfit_application({"innerwear": ("white bra",)})

        self.assertEqual(plan.traits_for("visibility"), ("white bra",))
        self.assertEqual(plan.traits_for("apply"), ())

    # {
    #   責務: [test_duplicate_active_trait_is_kept_once_and_suppressed_does_not_hide_it: 適用対象の重複は1件だけ残し、抑制側が後続を隠さないことを検証する]
    #   処理: [upper_body_clothingを抑制し、outerwearに同じ特徴を置いて適用が1件残ることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_duplicate_active_trait_is_kept_once_and_suppressed_does_not_hide_it(self) -> None:
        traits = {
            "upper_body_clothing": ("white shirt",),
            "outerwear": ("white shirt", "white shirt"),
        }

        plan = plan_outfit_application(traits, suppressed_categories=("upper_body_clothing",))

        self.assertEqual(plan.traits_for("suppress"), ("white shirt",))
        self.assertEqual(plan.traits_for("apply"), ("white shirt",))

    # {
    #   責務: [test_empty_input_gives_empty_plan: 特徴がない時は空の計画になることを検証する]
    #   処理: [空の辞書で計画を作り、手順が空であることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_empty_input_gives_empty_plan(self) -> None:
        plan = plan_outfit_application({})

        self.assertEqual(plan.steps, ())

    # {
    #   責務: [test_unknown_category_and_invalid_traits_are_rejected: 未知カテゴリと不正な特徴を拒否することを検証する]
    #   処理: [未知カテゴリ、未知の抑制カテゴリ、空文字、list型の入力で ValueError を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_unknown_category_and_invalid_traits_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            plan_outfit_application({"hat": ("cap",)})
        with self.assertRaises(ValueError):
            plan_outfit_application({}, suppressed_categories=("shoes",))
        with self.assertRaises(ValueError):
            plan_outfit_application({"footwear": (" ",)})
        with self.assertRaises(ValueError):
            plan_outfit_application({"footwear": ["loafers"]})  # type: ignore[dict-item]

    # {
    #   責務: [test_step_is_immutable_and_validated: 手順がimmutableで動作値を検証することを検証する]
    #   処理: [不正な動作値を拒否し、作成済み手順の変更がFrozenInstanceErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_step_is_immutable_and_validated(self) -> None:
        step = OutfitApplicationStep("footwear", "loafers", "apply")

        with self.assertRaises(ValueError):
            OutfitApplicationStep("footwear", "loafers", "inject")
        with self.assertRaises(FrozenInstanceError):
            step.trait = "boots"  # type: ignore[misc]
        self.assertIn("accessory", OUTFIT_CATEGORIES)


if __name__ == "__main__":
    unittest.main()
