"""参考記述の重み付き統合 integrate_reference_prior の決定性・欠損・信頼度・入力検証を確認するテスト。"""

import copy
import unittest

from comfyui_support_tools.shared.reference_prior import (
    REFERENCE_SMOOTHING,
    integrate_reference_prior,
)


# {
#   責務: [
#     ReferencePriorIntegrationTest: 参考記述の統合結果と入力検証を確認する
#   ]
#   処理: [
#     1: 0件・単一件・重み付き・欠損・同点の挙動を確認する, 2: 不正な入力の例外を確認する, 3: 同じ入力で同じ結果になることを確認する
#   ]
#   フィールド: [ なし ]
# }
class ReferencePriorIntegrationTest(unittest.TestCase):
    # {
    #   責務: [ test_no_references_gives_all_none_and_zero_reliance: 参考が0件でも全項目Noneの Prior を返すことを確認する ]
    #   処理: [ 1: 空の列を統合する, 2: 件数・信頼度・None の項目を確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_no_references_gives_all_none_and_zero_reliance(self) -> None:
        prior = integrate_reference_prior([])
        self.assertEqual(prior["reference_count"], 0)
        self.assertEqual(prior["total_weight"], 0.0)
        self.assertEqual(prior["reliance"], 0.0)
        self.assertIsNone(prior["shape"])
        self.assertEqual(prior["attributes"], {})
        self.assertEqual(prior["landmarks"], {})

    # {
    #   責務: [ test_single_reference_is_shrunk_by_smoothing: 1件だけの参考は平滑化により過信されないことを確認する ]
    #   処理: [ 1: 形状だけを持つ1件を統合する, 2: 分布の合計が1であること、信頼度が reliance と一致することを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_single_reference_is_shrunk_by_smoothing(self) -> None:
        prior = integrate_reference_prior([{"shape": {"long_sleeve": 2.0, "short_sleeve": 2.0}}])
        expected_reliance = 1.0 / (1.0 + REFERENCE_SMOOTHING)
        self.assertAlmostEqual(prior["reliance"], expected_reliance)
        self.assertAlmostEqual(sum(prior["shape"]["labels"].values()), 1.0)
        self.assertAlmostEqual(prior["shape"]["labels"]["long_sleeve"], 0.5)
        self.assertAlmostEqual(prior["shape"]["confidence"], expected_reliance)

    # {
    #   責務: [ test_reliance_grows_with_reference_count: 参考件数が増えると信頼度係数が上がることを確認する ]
    #   処理: [ 1: 1件と10件の統合結果を比べる, 2: 10件の方が reliance が大きいことを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_reliance_grows_with_reference_count(self) -> None:
        one = integrate_reference_prior([{"weight": 1.0}])
        ten = integrate_reference_prior([{"weight": 1.0} for _ in range(10)])
        self.assertLess(one["reliance"], ten["reliance"])

    # {
    #   責務: [ test_shape_is_weighted_average: 形状分布が参考の重みで平均されることを確認する ]
    #   処理: [ 1: 重み3のAと重み1のBを統合する, 2: Aが0.75、Bが0.25になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_shape_is_weighted_average(self) -> None:
        prior = integrate_reference_prior(
            [
                {"weight": 3.0, "shape": {"A": 1.0}},
                {"weight": 1.0, "shape": {"B": 1.0}},
            ]
        )
        self.assertAlmostEqual(prior["shape"]["labels"]["A"], 0.75)
        self.assertAlmostEqual(prior["shape"]["labels"]["B"], 0.25)
        self.assertEqual(list(prior["shape"]["labels"]), ["A", "B"])

    # {
    #   責務: [ test_missing_fields_are_none_and_excluded: 欠けた項目が None になり、統合から除外されることを確認する ]
    #   処理: [ 1: ランドマークを片方の参考だけが持つ場合を統合する, 2: 観測した座標がそのまま使われ、信頼度が観測割合で下がることを確認する,
    #     3: どの参考も持たない属性は None になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_missing_fields_are_none_and_excluded(self) -> None:
        prior = integrate_reference_prior(
            [
                {"weight": 1.0, "landmarks": {"collar": (10.0, 20.0)}, "attributes": {"hem": None}},
                {"weight": 1.0, "landmarks": {"collar": None}, "attributes": {"hem": None}},
            ]
        )
        collar = prior["landmarks"]["collar"]
        self.assertAlmostEqual(collar["x"], 10.0)
        self.assertAlmostEqual(collar["y"], 20.0)
        self.assertAlmostEqual(collar["confidence"], 0.5 * prior["reliance"])
        self.assertIsNone(prior["attributes"]["hem"])
        self.assertIsNone(prior["shape"])

    # {
    #   責務: [ test_attribute_weighted_majority_and_tie_break: 属性が重み付き多数決で決まり、同点は文字列順で決まることを確認する ]
    #   処理: [ 1: 重み2のlongと重み1のshortを統合する, 2: longが選ばれ信頼度が勝者の重み割合になることを確認する,
    #     3: 同重みの2値では文字列順で先の値が選ばれることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_attribute_weighted_majority_and_tie_break(self) -> None:
        prior = integrate_reference_prior(
            [
                {"weight": 2.0, "attributes": {"sleeve": "long"}},
                {"weight": 1.0, "attributes": {"sleeve": "short"}},
            ]
        )
        self.assertEqual(prior["attributes"]["sleeve"]["value"], "long")
        self.assertAlmostEqual(
            prior["attributes"]["sleeve"]["confidence"], (2.0 / 3.0) * prior["reliance"]
        )

        tied = integrate_reference_prior(
            [
                {"attributes": {"collar": "round"}},
                {"attributes": {"collar": "v"}},
            ]
        )
        self.assertEqual(tied["attributes"]["collar"]["value"], "round")

    # {
    #   責務: [ test_same_input_gives_same_output: 同じ入力で同じ Prior になり、引数が変更されないことを確認する ]
    #   処理: [ 1: 複数項目を含む入力を2回統合する, 2: 結果が等しいこと、入力が変わっていないことを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_same_input_gives_same_output(self) -> None:
        descriptions = [
            {
                "weight": 1.5,
                "shape": {"b": 0.2, "a": 0.8},
                "attributes": {"sleeve": "long", "collar": None},
                "landmarks": {"hem_left": (1.0, 2.0), "hem_right": None},
            },
            {
                "shape": {"a": 1.0},
                "attributes": {"sleeve": "short"},
                "landmarks": {"hem_left": (3.0, 4.0)},
            },
        ]
        original = copy.deepcopy(descriptions)
        first = integrate_reference_prior(descriptions)
        second = integrate_reference_prior(descriptions)
        self.assertEqual(first, second)
        self.assertEqual(descriptions, original)

    # {
    #   責務: [ test_invalid_inputs_raise: 不正な参考記述が TypeError または ValueError になることを確認する ]
    #   処理: [ 1: 型違い・値違い・未知キー・空の形状・smoothing 不正の各例を順に統合する, 2: 期待する例外が出ることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    # }
    def test_invalid_inputs_raise(self) -> None:
        type_cases = [
            ["not a mapping"],
            [{"weight": True}],
            [{"shape": {"a": "1.0"}}],
            [{"attributes": {"sleeve": 1}}],
            [{"landmarks": {"p": (1.0, True)}}],
            [{"landmarks": {"p": (1.0, 2.0, 3.0)}}],
        ]
        for case in type_cases:
            with self.subTest(case=case), self.assertRaises(TypeError):
                integrate_reference_prior(case)

        value_cases = [
            [{"weight": 0.0}],
            [{"weight": -1.0}],
            [{"weight": float("nan")}],
            [{"unknown": 1}],
            [{"shape": {}}],
            [{"shape": {"a": -1.0}}],
            [{"shape": {"a": 0.0}}],
            [{"landmarks": {"p": (float("inf"), 0.0)}}],
        ]
        for case in value_cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                integrate_reference_prior(case)

        with self.assertRaises(ValueError):
            integrate_reference_prior([], smoothing=0.0)
        with self.assertRaises(TypeError):
            integrate_reference_prior([], smoothing=True)


if __name__ == "__main__":
    unittest.main()
