from __future__ import annotations

import unittest

from src.comfyui_support_tools.shared.contracts.dataset_curation import (
    LORA_USAGES,
    CaptionPolicy,
    DatasetCurationPlan,
    DatasetCurationRequest,
    DatasetImageEntry,
)
from src.comfyui_support_tools.shared.dataset_curation_planner import (
    plan_dataset_curation,
    resolve_caption_policy,
)


# {
#   責務: [ _entries: テスト用に、group_size枚ごとに同じgroupへ属する画像一覧を作る ]
#   処理: [ 1: 連番のimage_idを作る, 2: 画像index除算でgroup_idを決める ]
#   引数: [ count: 画像枚数, group_size: 1 groupあたりの枚数 ]
#   戻り値: [ entries: DatasetImageEntryのtuple ]
# }
def _entries(count: int, group_size: int = 1) -> tuple[DatasetImageEntry, ...]:
    return tuple(
        DatasetImageEntry(image_id=f"img{index:03d}", group_id=f"g{index // group_size:03d}")
        for index in range(count)
    )


# {
#   責務: [TestDatasetCurationPlanner: 決定的なgroup分割、caption方針、入力検証を単体で確認する]
#   処理: [各テストで計画入力を作り、計画結果と例外を照合する]
#   フィールド: [計画テストの対象は関数、テストごとの入力と期待値は各テストメソッド内に置く]
# }
class TestDatasetCurationPlanner(unittest.TestCase):
    # {
    #   責務: [test_same_input_yields_same_plan: 同じ入力から毎回同じ分割が得られることを確認する]
    #   処理: [同一requestで2回計画し、結果が等しいことを比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_same_input_yields_same_plan(self) -> None:
        request = DatasetCurationRequest(
            usage="character", images=_entries(20), validation_ratio=0.2, seed=7
        )
        self.assertEqual(plan_dataset_curation(request), plan_dataset_curation(request))

    # {
    #   責務: [test_split_is_disjoint_and_covers_all_images: train/validationが重ならず全画像を覆うことを確認する]
    #   処理: [20枚・比率0.2で計画し、和集合と交差を検査する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_split_is_disjoint_and_covers_all_images(self) -> None:
        request = DatasetCurationRequest(
            usage="style", images=_entries(20), validation_ratio=0.2, seed=1
        )
        plan = plan_dataset_curation(request)
        self.assertEqual(len(plan.validation_image_ids), 4)
        self.assertEqual(set(plan.train_image_ids) & set(plan.validation_image_ids), set())
        self.assertEqual(
            set(plan.train_image_ids) | set(plan.validation_image_ids),
            {entry.image_id for entry in request.images},
        )

    # {
    #   責務: [test_near_duplicate_groups_stay_on_one_side: 同一groupの画像がtrainとvalidationに分かれないことを確認する]
    #   処理: [group_size=3の画像群で計画し、各groupが片側にのみ現れることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_near_duplicate_groups_stay_on_one_side(self) -> None:
        images = _entries(30, group_size=3)
        plan = plan_dataset_curation(
            DatasetCurationRequest(usage="character", images=images, validation_ratio=0.3, seed=3)
        )
        group_of = {entry.image_id: entry.group_id for entry in images}
        validation_groups = {group_of[image_id] for image_id in plan.validation_image_ids}
        train_groups = {group_of[image_id] for image_id in plan.train_image_ids}
        self.assertEqual(validation_groups & train_groups, set())

    # {
    #   責務: [test_single_group_warns_and_keeps_train: 1 groupしか無い場合にvalidationを空にし警告することを確認する]
    #   処理: [全画像を同一groupにして計画し、validation空・警告・train非空を検査する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_single_group_warns_and_keeps_train(self) -> None:
        images = _entries(5, group_size=5)
        plan = plan_dataset_curation(
            DatasetCurationRequest(usage="object", images=images, validation_ratio=0.2, seed=0)
        )
        self.assertEqual(plan.validation_image_ids, ())
        self.assertEqual(len(plan.train_image_ids), 5)
        self.assertIn("validation_empty", plan.warnings)

    # {
    #   責務: [test_zero_ratio_has_no_validation: validation比率0では検証画像を作らないことを確認する]
    #   処理: [ratio=0で計画し、validationが空で警告が無いことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_zero_ratio_has_no_validation(self) -> None:
        plan = plan_dataset_curation(
            DatasetCurationRequest(usage="pose", images=_entries(6), validation_ratio=0.0)
        )
        self.assertEqual(plan.validation_image_ids, ())
        self.assertEqual(plan.warnings, ())

    # {
    #   責務: [test_caption_ownership_differs_by_usage: 用途ごとにcaption方針が変わることを確認する]
    #   処理: [character/style/objectの方針を取得し、吸収概念とcaption概念が互いに異なることを検査する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_caption_ownership_differs_by_usage(self) -> None:
        character = resolve_caption_policy("character")
        style = resolve_caption_policy("style")
        obj = resolve_caption_policy("object")
        self.assertIn("identity", character.absorbed_concepts)
        self.assertIn("pose", character.caption_concepts)
        self.assertIn("line", style.absorbed_concepts)
        self.assertIn("composition", style.caption_concepts)
        self.assertIn("object_identity", obj.absorbed_concepts)
        self.assertNotEqual(character.caption_concepts, style.caption_concepts)
        self.assertNotEqual(style.caption_format, character.caption_format)

    # {
    #   責務: [test_all_usages_resolve_without_overlap: 全用途の方針が有効で吸収とcaptionが重ならないことを確認する]
    #   処理: [LORA_USAGESを走査し、方針を解決して重複が無いことを検査する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_all_usages_resolve_without_overlap(self) -> None:
        for usage in LORA_USAGES:
            policy = resolve_caption_policy(usage)
            self.assertIsInstance(policy, CaptionPolicy)
            self.assertEqual(set(policy.absorbed_concepts) & set(policy.caption_concepts), set())

    # {
    #   責務: [test_plan_carries_usage_and_policy: 計画が用途と方針を一致させて返すことを確認する]
    #   処理: [styleで計画し、planのusageとcaption_policyのusageを比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_plan_carries_usage_and_policy(self) -> None:
        plan = plan_dataset_curation(DatasetCurationRequest(usage="style", images=_entries(4)))
        self.assertIsInstance(plan, DatasetCurationPlan)
        self.assertEqual(plan.usage, "style")
        self.assertEqual(plan.caption_policy.usage, "style")

    # {
    #   責務: [test_invalid_inputs_raise: 不正な計画入力が例外になることを確認する]
    #   処理: [未知用途・重複ID・範囲外比率・空画像一覧を与え、ValueErrorを期待する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_invalid_inputs_raise(self) -> None:
        with self.assertRaises(ValueError):
            DatasetCurationRequest(usage="unknown", images=_entries(2))
        with self.assertRaises(ValueError):
            DatasetCurationRequest(
                usage="character",
                images=(DatasetImageEntry("a", "g1"), DatasetImageEntry("a", "g2")),
            )
        with self.assertRaises(ValueError):
            DatasetCurationRequest(usage="character", images=_entries(2), validation_ratio=1.0)
        with self.assertRaises(ValueError):
            DatasetCurationRequest(usage="character", images=())
        with self.assertRaises(ValueError):
            DatasetImageEntry(image_id=" ", group_id="g1")

    # {
    #   責務: [test_caption_policy_rejects_overlap: caption方針で吸収概念と残す概念の衝突を拒否することを確認する]
    #   処理: [同一概念を両方に入れた方針を作り、ValueErrorを期待する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_caption_policy_rejects_overlap(self) -> None:
        with self.assertRaises(ValueError):
            CaptionPolicy(
                usage="character",
                absorbed_concepts=("pose",),
                caption_concepts=("pose",),
                caption_format="tags",
            )


if __name__ == "__main__":
    unittest.main()
