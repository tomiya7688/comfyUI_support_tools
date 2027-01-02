"""シード固定のオブジェクト出現計画 build_object_plan の決定性・範囲・入力検証を確認するテスト。"""

import unittest

from comfyui_support_tools.shared.random_object_plan import (
    DEFAULT_PLACEMENTS,
    ObjectPlan,
    ObjectPlanItem,
    build_object_plan,
)

CANDIDATES = ("cup", "book", "lamp", "plant", "chair", "vase")


# {
#   責務: [
#     RandomObjectPlanTest: シード固定の計画の決定性、出現数・配置の範囲、入力エラーを検証する
#   ]
#   処理: [
#     1: 同じシードで同じ計画になることを確認する, 2: 出現数と配置の範囲を確認する,
#     3: 候補が空・不正な場合のエラーを確認する, 4: 数値の境界とbool除外を確認する
#   ]
#   フィールド: [ なし ]
# }
class RandomObjectPlanTest(unittest.TestCase):
    # {
    #   責務: [ test_same_seed_returns_same_plan: 同じシードと入力で同じ計画が返ることを確認する ]
    #   処理: [ 1: 同じ入力で2回計画を作る, 2: 両者が等しいことを確認する, 3: 別のシードでは結果が変わり得ることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_same_seed_returns_same_plan(self) -> None:
        first = build_object_plan(CANDIDATES, 42)
        second = build_object_plan(CANDIDATES, 42)
        self.assertEqual(first, second)
        self.assertEqual(first.seed, 42)

        # 別シードの結果が全て同じになるなら、シードが使われていない
        plans = {build_object_plan(CANDIDATES, s) for s in range(20)}
        self.assertGreater(len(plans), 1)

    # {
    #   責務: [ test_counts_and_placements_are_in_range: 出現数と配置と候補が指定範囲内に収まることを確認する ]
    #   処理: [ 1: 多数のシードで計画を作る, 2: 出現数が min_count から max_count の範囲か確認する,
    #     3: 出現オブジェクトが候補の部分集合で重複しないことを確認する, 4: 配置が配置候補に含まれることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_counts_and_placements_are_in_range(self) -> None:
        for seed in range(200):
            plan = build_object_plan(CANDIDATES, seed, min_count=2, max_count=4)
            self.assertGreaterEqual(len(plan.items), 2)
            self.assertLessEqual(len(plan.items), 4)
            names = [item.object_name for item in plan.items]
            self.assertEqual(len(set(names)), len(names))
            self.assertTrue(set(names) <= set(CANDIDATES))
            for item in plan.items:
                self.assertIn(item.placement, DEFAULT_PLACEMENTS)
                self.assertIsInstance(item, ObjectPlanItem)
        self.assertIsInstance(plan, ObjectPlan)

    # {
    #   責務: [ test_count_is_clamped_to_candidate_size: 候補数を超える最多数は候補数に丸められることを確認する ]
    #   処理: [ 1: 候補2件で max_count=5 の計画を作る, 2: 出現数が2件以下であることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_count_is_clamped_to_candidate_size(self) -> None:
        for seed in range(50):
            plan = build_object_plan(("cup", "book"), seed, min_count=1, max_count=5)
            self.assertLessEqual(len(plan.items), 2)
            self.assertGreaterEqual(len(plan.items), 1)

    # {
    #   責務: [ test_fixed_count_when_min_equals_max: min_count と max_count が同じなら出現数が固定されることを確認する ]
    #   処理: [ 1: min と max を3にして計画を作る, 2: 出現数が3件であることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_fixed_count_when_min_equals_max(self) -> None:
        for seed in range(20):
            plan = build_object_plan(CANDIDATES, seed, min_count=3, max_count=3)
            self.assertEqual(len(plan.items), 3)

    # {
    #   責務: [ test_custom_placements_are_used: 指定した配置候補だけが使われることを確認する ]
    #   処理: [ 1: 配置候補を1件だけ渡す, 2: 全ての配置がその1件になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_custom_placements_are_used(self) -> None:
        plan = build_object_plan(CANDIDATES, 7, placements=("corner",))
        self.assertTrue(all(item.placement == "corner" for item in plan.items))

    # {
    #   責務: [ test_empty_candidates_raise_value_error: 候補が空なら明示的なValueErrorになることを確認する ]
    #   処理: [ 1: 空のtupleと空のlistで呼び出す, 2: ValueErrorになることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_empty_candidates_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            build_object_plan((), 1)
        with self.assertRaises(ValueError):
            build_object_plan([], 1)

    # {
    #   責務: [ test_invalid_candidates_raise: 候補の型・空文字・重複の不正を検出することを確認する ]
    #   処理: [ 1: 文字列そのものを渡す, 2: 非文字列要素を渡す, 3: 空白だけの名前を渡す, 4: 重複を渡す ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_invalid_candidates_raise(self) -> None:
        with self.assertRaises(TypeError):
            build_object_plan("cup", 1)
        with self.assertRaises(TypeError):
            build_object_plan(("cup", 3), 1)
        with self.assertRaises(ValueError):
            build_object_plan(("cup", "  "), 1)
        with self.assertRaises(ValueError):
            build_object_plan(("cup", "cup"), 1)

    # {
    #   責務: [ test_invalid_numbers_and_seed_raise: シード・出現数の型と範囲の不正を検出することを確認する ]
    #   処理: [ 1: bool と float のシードを渡す, 2: min_count が0以下を渡す, 3: max_count が min_count 未満を渡す,
    #     4: min_count が候補数を超える場合を渡す, 5: 空の配置候補を渡す ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_invalid_numbers_and_seed_raise(self) -> None:
        with self.assertRaises(TypeError):
            build_object_plan(CANDIDATES, True)
        with self.assertRaises(TypeError):
            build_object_plan(CANDIDATES, 1.0)
        with self.assertRaises(ValueError):
            build_object_plan(CANDIDATES, 1, min_count=0)
        with self.assertRaises(ValueError):
            build_object_plan(CANDIDATES, 1, min_count=3, max_count=2)
        with self.assertRaises(ValueError):
            build_object_plan(("cup", "book"), 1, min_count=3, max_count=3)
        with self.assertRaises(ValueError):
            build_object_plan(CANDIDATES, 1, placements=())


if __name__ == "__main__":
    unittest.main()
