"""Strategy Resolver・学習プロファイル・Auto/Manual/Advanced の計画組み立てを確認するテスト。"""

import json
import random
import unittest

from comfyui_support_tools.shared.dataset_analysis import ImageFact, analyze_dataset
from comfyui_support_tools.shared.dataset_training_plan import plan_dataset_training
from comfyui_support_tools.shared.training_profiles import (
    MODEL_FAMILIES,
    profile_from_json,
    profile_to_json,
    resolve_training_profile,
)
from comfyui_support_tools.shared.training_strategy_resolver import (
    STRATEGY_ORDER,
    resolve_training_strategy,
)


# {
#   責務: [ 多様な構図・キャプションを持つ n 枚の入力を作る（テスト用の補助） ]
#   処理: [ 1: 構図キーを8種に循環させ、キャプションを5タグずつ付けた画像を n 枚作る ]
#   引数: [ count: 画像の枚数 ]
#   戻り値: [ list[ImageFact]: 画像の事実情報の列 ]
#   副作用: [ なし ]
# }
def _diverse_facts(count: int) -> list[ImageFact]:
    rng = random.Random(274)
    return [
        ImageFact(
            768,
            768,
            signature=rng.getrandbits(64),
            caption_tags=("a", "b", "c", "d", "e"),
            composition_key=f"c{index % 8}",
            background_key=f"bg{index}",
        )
        for index in range(count)
    ]


# {
#   責務: [
#     StrategyResolverTest: 枚数帯の基準・重複による補正・各モードの切替を検証する
#   ]
#   処理: [
#     1: 各枚数帯の基準戦略を確認する, 2: 重複による下方向の補正を確認する,
#     3: Manual と Advanced の切替と不正入力を確認する, 4: プロファイルの組み立てと保存形式を確認する
#   ]
#   フィールド: [ なし ]
# }
class StrategyResolverTest(unittest.TestCase):
    # {
    #   責務: [ test_acceptance_band_selection: 受け入れ条件の枚数帯ごとに戦略が選ばれることを確認する ]
    #   処理: [ 1: 1,3,10,40,300,1500,10000枚の多様な入力を解析する, 2: 期待する戦略名と比較する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_acceptance_band_selection(self) -> None:
        cases = {
            1: "one_shot",
            3: "low_shot",
            10: "few_shot",
            40: "standard",
            300: "large",
            1500: "very_large",
            10000: "very_large",
        }
        for count, expected in cases.items():
            with self.subTest(count=count):
                analysis = analyze_dataset(_diverse_facts(count))
                decision = resolve_training_strategy(analysis, "character")
                self.assertEqual(decision.strategy, expected)

    # {
    #   責務: [ test_redundant_dataset_is_shifted_down: 重複の多い大量データが1段軽い戦略へ補正されることを確認する ]
    #   処理: [
    #     1: 同じ署名の50枚を解析する, 2: 基準が standard で採用が few_shot になることを確認する,
    #     3: 理由に補正の文が含まれることを確認する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_redundant_dataset_is_shifted_down(self) -> None:
        facts = [ImageFact(768, 768, signature=7, composition_key="one") for _ in range(50)]
        decision = resolve_training_strategy(analyze_dataset(facts), "character")
        self.assertEqual(decision.base_strategy, "standard")
        self.assertEqual(decision.strategy, "few_shot")
        self.assertTrue(any("補正" in reason for reason in decision.reasons))

    # {
    #   責務: [ test_manual_and_advanced_modes: manual の手動指定と auto の戦略指定の扱いを確認する ]
    #   処理: [
    #     1: manual で手動戦略を採用する, 2: manual で戦略名が無い場合と auto で戦略名を渡した場合に ValueError になることを確認する,
    #     3: 不正な mode と target_type を拒否する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_manual_and_advanced_modes(self) -> None:
        analysis = analyze_dataset(_diverse_facts(4))
        manual = resolve_training_strategy(analysis, "style", "manual", "very_large")
        self.assertEqual(manual.strategy, "very_large")
        with self.assertRaises(ValueError):
            resolve_training_strategy(analysis, "style", "manual")
        with self.assertRaises(ValueError):
            resolve_training_strategy(analysis, "style", "auto", "standard")
        with self.assertRaises(ValueError):
            resolve_training_strategy(analysis, "style", "unknown")
        with self.assertRaises(ValueError):
            resolve_training_strategy(analysis, "unknown_target")

    # {
    #   責務: [ test_profiles_cover_all_strategies_and_families: 全戦略・全モデル系統でプロファイルが組めることを確認する ]
    #   処理: [ 1: 戦略とモデル系統の全組み合わせでプロファイルを作る, 2: 戦略名・モデル系統が一致することを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_profiles_cover_all_strategies_and_families(self) -> None:
        for strategy in STRATEGY_ORDER:
            for family in MODEL_FAMILIES:
                with self.subTest(strategy=strategy, family=family):
                    profile = resolve_training_profile(strategy, "object", family)
                    self.assertEqual(profile.strategy, strategy)
                    self.assertEqual(profile.model_family, family)
        self.assertEqual(resolve_training_profile("one_shot", "character", "sd15").resolution, 512)
        self.assertEqual(resolve_training_profile("one_shot", "character", "flux").resolution, 1024)

    # {
    #   責務: [ test_advanced_overrides_and_unknown_keys: 個別設定の上書きと未知の項目の拒否を確認する ]
    #   処理: [ 1: 既知の項目を上書きする, 2: 未知の項目を渡して ValueError になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_advanced_overrides_and_unknown_keys(self) -> None:
        profile = resolve_training_profile(
            "standard", "character", "sdxl", {"rank": 64, "learning_rate": 2e-4}
        )
        self.assertEqual(profile.rank, 64)
        self.assertEqual(profile.learning_rate, 2e-4)
        with self.assertRaises(ValueError):
            resolve_training_profile("standard", "character", "sdxl", {"no_such_field": 1})

    # {
    #   責務: [ test_profile_json_round_trip: 学習プロファイルの保存と復元が一致することを確認する ]
    #   処理: [
    #     1: プロファイルをJSONにして復元する, 2: 元と一致することを確認する,
    #     3: 項目が欠けたJSONを拒否することを確認する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_profile_json_round_trip(self) -> None:
        profile = resolve_training_profile("low_shot", "outfit", "flux")
        self.assertEqual(profile_from_json(profile_to_json(profile)), profile)
        with self.assertRaises(ValueError):
            profile_from_json("{}")
        with self.assertRaises(ValueError):
            profile_from_json("not json")

    # {
    #   責務: [ test_profile_json_rejects_wrong_types: 型が合わない項目を含むJSONを拒否することを確認する ]
    #   処理: [
    #     1: resolution を文字列にしたJSONを拒否することを確認する,
    #     2: int 項目に bool を入れたJSONを拒否することを確認する,
    #     3: float 項目に整数を入れたJSONは受け付けることを確認する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_profile_json_rejects_wrong_types(self) -> None:
        profile = resolve_training_profile("standard", "character", "sdxl")
        base = json.loads(profile_to_json(profile))
        string_resolution = {**base, "resolution": "512"}
        with self.assertRaises(ValueError):
            profile_from_json(json.dumps(string_resolution))
        bool_epochs = {**base, "epochs": True}
        with self.assertRaises(ValueError):
            profile_from_json(json.dumps(bool_epochs))
        int_learning_rate = {**base, "learning_rate": 1}
        self.assertEqual(profile_from_json(json.dumps(int_learning_rate)).learning_rate, 1)

    # {
    #   責務: [ test_plan_modes_and_expansion: Auto/Manual/Advanced の切替と擬似拡張の既定を確認する ]
    #   処理: [
    #     1: 1枚の auto 計画で one_shot と擬似拡張の対象になることを確認する,
    #     2: advanced で個別設定が反映され、auto では個別設定を拒否することを確認する,
    #     3: 表示文に推奨戦略と Risk の見出しが含まれることを確認する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_plan_modes_and_expansion(self) -> None:
        single = plan_dataset_training(
            _diverse_facts(1), "character", "sdxl", expansion_opt_in=True
        )
        self.assertEqual(single.decision.strategy, "one_shot")
        self.assertTrue(single.expansion_enabled)
        self.assertIn("Recommended strategy: one_shot", single.report)
        self.assertIn("Risk:", single.report)

        advanced = plan_dataset_training(
            _diverse_facts(40),
            "character",
            "sdxl",
            mode="advanced",
            advanced_overrides={"rank": 4},
        )
        self.assertEqual(advanced.profile.rank, 4)
        with self.assertRaises(ValueError):
            plan_dataset_training(
                _diverse_facts(40), "character", "sdxl", advanced_overrides={"rank": 4}
            )


if __name__ == "__main__":
    unittest.main()
