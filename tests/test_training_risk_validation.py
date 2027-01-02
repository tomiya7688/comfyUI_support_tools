"""リスク推定・表示文・対象別の検証と再学習候補・擬似データ拡張の採用判定を確認するテスト。"""

import unittest

from comfyui_support_tools.shared.dataset_analysis import ImageFact, analyze_dataset
from comfyui_support_tools.shared.pseudo_expansion import (
    SyntheticCandidate,
    is_expansion_enabled,
    judge_synthetic_candidates,
)
from comfyui_support_tools.shared.training_risk import estimate_risks, format_recommendation
from comfyui_support_tools.shared.training_strategy_resolver import resolve_training_strategy
from comfyui_support_tools.shared.training_validation import (
    evaluate_validation,
    get_validation_checks,
)


# {
#   責務: [ RiskAndValidationTest: リスク表示・対象別の検証・擬似拡張の採用判定を検証する ]
#   処理: [
#     1: 背景の偏りと重複が高い入力でリスクが出ることを確認する, 2: 表示文に必要な項目が含まれることを確認する,
#     3: 対象別の検証項目と再学習候補を確認する, 4: 擬似データ拡張の採用・不採用を確認する
#   ]
#   フィールド: [ なし ]
# }
class RiskAndValidationTest(unittest.TestCase):
    # {
    #   責務: [ test_risks_flag_bias_and_duplicates: 背景漏れ・重複・過学習のリスクが段階付きで出ることを確認する ]
    #   処理: [
    #     1: 同一背景・同一署名・キャプション無しの4枚を解析する, 2: 戦略を決めてリスクを推定する,
    #     3: 背景漏れ・重複・過学習の段階が high であることを確認する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_risks_flag_bias_and_duplicates(self) -> None:
        facts = [
            ImageFact(256, 256, signature=5, background_key="studio", composition_key="front")
            for _ in range(4)
        ]
        analysis = analyze_dataset(facts)
        decision = resolve_training_strategy(analysis, "character")
        risks = {item.name: item for item in estimate_risks(analysis, decision)}
        self.assertEqual(risks["background_leakage"].level, "high")
        self.assertEqual(risks["duplicate_dominance"].level, "high")
        self.assertEqual(risks["overfitting"].level, "high")
        self.assertEqual(risks["insufficient_resolution"].level, "high")

    # {
    #   責務: [ test_recommendation_text_contains_reasons: 表示文に推奨戦略・理由・リスクが含まれることを確認する ]
    #   処理: [ 1: 1枚の入力の表示文を作る, 2: 枚数・推奨戦略・理由・Risk の見出しが含まれることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_recommendation_text_contains_reasons(self) -> None:
        facts = [ImageFact(1024, 1024, composition_key="front")]
        analysis = analyze_dataset(facts)
        decision = resolve_training_strategy(analysis, "character")
        text = format_recommendation(analysis, decision, estimate_risks(analysis, decision))
        self.assertIn("Images: 1", text)
        self.assertIn("Recommended strategy: one_shot", text)
        self.assertIn("Reasons:", text)
        self.assertIn("overfitting", text)

    # {
    #   責務: [ test_validation_checks_per_target: 対象ごとの検証項目が定義されていることを確認する ]
    #   処理: [ 1: 全対象の検証項目を取る, 2: 空でないことと、不正な対象の拒否を確認する ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_validation_checks_per_target(self) -> None:
        for target in ("character", "person", "outfit", "style", "object", "concept"):
            self.assertTrue(get_validation_checks(target))
        self.assertIn("viewpoint", get_validation_checks("object"))
        with self.assertRaises(ValueError):
            get_validation_checks("unknown")

    # {
    #   責務: [ test_validation_suggests_retraining: 不合格の項目に応じた再学習候補が出ることを確認する ]
    #   処理: [
    #     1: 全項目合格の場合は passed になることを確認する, 2: 1項目不合格の場合に候補が付くことを確認する,
    #     3: スコアの欠落と範囲外を拒否することを確認する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_validation_suggests_retraining(self) -> None:
        scores = {name: 0.9 for name in get_validation_checks("character")}
        self.assertTrue(evaluate_validation("character", scores).passed)
        scores["identity"] = 0.2
        result = evaluate_validation("character", scores)
        self.assertFalse(result.passed)
        self.assertEqual(result.failed, ("identity",))
        self.assertTrue(any("rank" in text for text in result.suggestions))
        with self.assertRaises(ValueError):
            evaluate_validation("character", {"identity": 0.9})
        scores["identity"] = 1.5
        with self.assertRaises(ValueError):
            evaluate_validation("character", scores)

    # {
    #   責務: [ test_pseudo_expansion_gate: 擬似拡張の利用条件と生成候補の採用判定を確認する ]
    #   処理: [
    #     1: 少数枚の戦略だけ利用者の選択で有効になることを確認する,
    #     2: 4つの閾値を全て満たす候補だけ採用されることを確認する
    #   ]
    #   引数: [ なし ]
    #   戻り値: [ なし ]
    #   副作用: [ なし ]
    # }
    def test_pseudo_expansion_gate(self) -> None:
        self.assertTrue(is_expansion_enabled("one_shot", True))
        self.assertFalse(is_expansion_enabled("one_shot", False))
        self.assertFalse(is_expansion_enabled("standard", True))
        good = SyntheticCandidate(0.9, 0.8, 0.9, 0.5)
        bad_identity = SyntheticCandidate(0.5, 0.8, 0.9, 0.5)
        bad_artifact = SyntheticCandidate(0.9, 0.8, 0.1, 0.5)
        decision = judge_synthetic_candidates([good, bad_identity, bad_artifact])
        self.assertEqual(decision.accepted, (0,))
        self.assertEqual(decision.rejected, (1, 2))


if __name__ == "__main__":
    unittest.main()
