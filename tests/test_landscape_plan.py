from __future__ import annotations

import json
import random
import unittest

from comfyui_support_tools.shared.landscape_plan import (
    ELEMENT_MOUNTAIN,
    ELEMENT_WATER,
    HORIZON_Y_MAX,
    HORIZON_Y_MIN,
    LAYER_BACKGROUND,
    LAYER_MIDDLE,
    MAX_MOUNTAINS_NARROW,
    MAX_MOUNTAINS_WIDE,
    build_landscape_plan,
)


# {
#   責務: [LandscapePlanTests: 風景の構造配置計画の決定性・範囲・検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class LandscapePlanTests(unittest.TestCase):
    # {
    #   責務: [test_same_seed_gives_same_plan: 同じシードと比率から同一の計画ができることを確認する]
    #   処理: [
    #     1: シード 1234 で同じ条件の計画を2回作る
    #     2: 計画全体が等しく、辞書表現も等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_seed_gives_same_plan(self) -> None:
        first = build_landscape_plan(1234)
        second = build_landscape_plan(1234)
        self.assertEqual(first, second)
        self.assertEqual(first.to_dict(), second.to_dict())

    # {
    #   責務: [test_plan_ignores_global_random_state: 全体の乱数状態に影響されないことを確認する]
    #   処理: [
    #     1: 全体の乱数を別々の値で初期化してから同じシードで計画を作る
    #     2: 両方の計画が等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_ignores_global_random_state(self) -> None:
        random.seed(1)
        first = build_landscape_plan(77)
        random.seed(999)
        second = build_landscape_plan(77)
        self.assertEqual(first, second)

    # {
    #   責務: [test_different_seeds_change_plan: 異なるシードで計画が変わることを確認する]
    #   処理: [
    #     1: シード 0 から 19 までの計画を作る
    #     2: 計画の辞書表現が2種類以上あることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_different_seeds_change_plan(self) -> None:
        plans = {
            json.dumps(build_landscape_plan(seed).to_dict(), sort_keys=True) for seed in range(20)
        }
        self.assertGreater(len(plans), 1)

    # {
    #   責務: [test_horizon_and_elements_stay_in_bounds: 多数のシードで地平線と要素が範囲内に収まることを確認する]
    #   処理: [
    #     1: シード 0 から 499 までの計画を作る
    #     2: 地平線が指定範囲に入ることを確認する
    #     3: 山は地平線より上に、水面は地平線より下に置かれることを確認する
    #     4: 全要素の座標・寸法が 0.0〜1.0 に収まることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_horizon_and_elements_stay_in_bounds(self) -> None:
        for seed in range(500):
            plan = build_landscape_plan(seed)
            self.assertGreaterEqual(plan.horizon_y, HORIZON_Y_MIN)
            self.assertLessEqual(plan.horizon_y, HORIZON_Y_MAX)
            for element in plan.elements:
                for value in (
                    element.center_x,
                    element.base_y,
                    element.width,
                    element.height,
                ):
                    self.assertGreaterEqual(value, 0.0)
                    self.assertLessEqual(value, 1.0)
                if element.kind == ELEMENT_MOUNTAIN:
                    self.assertEqual(element.base_y, plan.horizon_y)
                    self.assertLessEqual(element.height, plan.horizon_y)
                    self.assertEqual(element.layer, LAYER_BACKGROUND)
                elif element.kind == ELEMENT_WATER:
                    self.assertGreater(element.base_y, plan.horizon_y)
                    self.assertEqual(element.layer, LAYER_MIDDLE)
                    self.assertGreater(element.height, 0.0)
                else:
                    self.fail(f"想定外の要素種類: {element.kind}")

    # {
    #   責務: [test_mountain_count_follows_aspect_ratio: 横長ほど山の上限が増えることを確認する]
    #   処理: [
    #     1: 狭い比率（4:3）で多数のシードの山の数を集計し、上限以下で1以上であることを確認する
    #     2: 横長（21:9）で山の数が狭い比率の上限を超える例があることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_mountain_count_follows_aspect_ratio(self) -> None:
        narrow_counts = [
            sum(1 for e in build_landscape_plan(s, 4 / 3).elements if e.kind == ELEMENT_MOUNTAIN)
            for s in range(300)
        ]
        wide_counts = [
            sum(1 for e in build_landscape_plan(s, 21 / 9).elements if e.kind == ELEMENT_MOUNTAIN)
            for s in range(300)
        ]
        self.assertTrue(all(1 <= count <= MAX_MOUNTAINS_NARROW for count in narrow_counts))
        self.assertTrue(all(1 <= count <= MAX_MOUNTAINS_WIDE for count in wide_counts))
        self.assertGreater(max(wide_counts), MAX_MOUNTAINS_NARROW)

    # {
    #   責務: [test_water_appears_for_some_seeds: 水面が置かれる場合と置かれない場合の両方があることを確認する]
    #   処理: [
    #     1: 多数のシードで水面要素の有無を集計する
    #     2: 水面ありと水面なしの両方が存在することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_water_appears_for_some_seeds(self) -> None:
        has_water = [
            any(e.kind == ELEMENT_WATER for e in build_landscape_plan(s).elements)
            for s in range(200)
        ]
        self.assertTrue(any(has_water))
        self.assertFalse(all(has_water))

    # {
    #   責務: [test_to_dict_is_json_serializable: 辞書表現がJSONへ変換できることを確認する]
    #   処理: [
    #     1: シード 5 の計画を辞書へ変換する
    #     2: JSON 文字列へ変換して戻せることと、主要キーがあることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_to_dict_is_json_serializable(self) -> None:
        data = build_landscape_plan(5).to_dict()
        restored = json.loads(json.dumps(data))
        self.assertEqual(restored, data)
        self.assertEqual(set(data), {"seed", "aspect_ratio", "horizon_y", "elements"})
        self.assertEqual(restored["seed"], 5)

    # {
    #   責務: [test_invalid_inputs_are_rejected: 不正なシードとアスペクト比が拒否されることを確認する]
    #   処理: [
    #     1: 文字列・小数・bool のシードを TypeError で拒否することを確認する
    #     2: 0・負数・NaN・無限大のアスペクト比を ValueError で拒否することを確認する
    #     3: 文字列のアスペクト比を TypeError で拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_inputs_are_rejected(self) -> None:
        for bad_seed in ("1", 1.5, True):
            with self.subTest(seed=bad_seed):
                with self.assertRaises(TypeError):
                    build_landscape_plan(bad_seed)  # type: ignore[arg-type]
        for bad_ratio in (0, -1.0, float("nan"), float("inf")):
            with self.subTest(aspect_ratio=bad_ratio):
                with self.assertRaises(ValueError):
                    build_landscape_plan(1, bad_ratio)
        with self.assertRaises(TypeError):
            build_landscape_plan(1, "16:9")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
