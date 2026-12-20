"""Tests for the conditional hidden-attribute Visibility Resolver."""

import unittest
from dataclasses import FrozenInstanceError

from src.comfyui_support_tools.applications.character_registry.process.processing.character_visibility_resolver import (
    VisibilityContext,
    resolve_visibility,
    select_injected_attributes,
)


# {
#   責務: [CharacterVisibilityResolverTest: 隠し属性の条件付き挿入判定を検証する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [根拠なしでの省略, 透け・見え根拠での挿入, 保留, 明示指定, 入力検証を確認する]
# }
class CharacterVisibilityResolverTest(unittest.TestCase):
    """Keep hidden attributes out of prompts unless evidence supports visibility."""

    # {
    #   責務: [test_hidden_attribute_is_omitted_without_visibility_evidence: 根拠がない時は隠し属性を挿入しないことを検証する]
    #   処理: [根拠なしのcontextで判定し, action omitと挿入対象の空を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_hidden_attribute_is_omitted_without_visibility_evidence(self) -> None:
        decisions = resolve_visibility(("white bra",), VisibilityContext())

        self.assertEqual(decisions[0].action, "omit")
        self.assertEqual(select_injected_attributes(decisions), ())

    # {
    #   責務: [test_sheer_evidence_injects_hidden_attribute: 透け根拠で隠し属性を挿入することを検証する]
    #   処理: [sheer根拠で判定し, injectと透ける可能性の正値を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_sheer_evidence_injects_hidden_attribute(self) -> None:
        decisions = resolve_visibility(("white bra",), VisibilityContext(evidence=("sheer",)))

        self.assertEqual(decisions[0].action, "inject")
        self.assertGreater(decisions[0].transparency_likelihood, 0.0)
        self.assertEqual(select_injected_attributes(decisions), ("white bra",))

    # {
    #   責務: [test_two_visibility_evidence_injects_hidden_attribute: 見え根拠が2件以上で挿入することを検証する]
    #   処理: [low_cameraとsittingの根拠で判定し, injectと理由の件数を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_two_visibility_evidence_injects_hidden_attribute(self) -> None:
        context = VisibilityContext(evidence=("low_camera", "sitting"))
        decisions = resolve_visibility(("black panties",), context)

        self.assertEqual(decisions[0].action, "inject")
        self.assertEqual(len(decisions[0].reason), 2)

    # {
    #   責務: [test_single_visibility_evidence_is_uncertain: 見え根拠が1件だけなら保留にすることを検証する]
    #   処理: [high_cameraだけの根拠で判定し, uncertainで挿入対象に含まれないことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_single_visibility_evidence_is_uncertain(self) -> None:
        decisions = resolve_visibility(("white bra",), VisibilityContext(evidence=("high_camera",)))

        self.assertEqual(decisions[0].action, "uncertain")
        self.assertEqual(select_injected_attributes(decisions), ())

    # {
    #   責務: [test_explicit_attribute_is_injected_without_evidence: 明示指定は根拠なしでも挿入することを検証する]
    #   処理: [明示指定を含むcontextで判定し, injectと理由「明示指定」を確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_explicit_attribute_is_injected_without_evidence(self) -> None:
        context = VisibilityContext(explicit_attributes=("white bra",))
        decisions = resolve_visibility(("white bra",), context)

        self.assertEqual(decisions[0].action, "inject")
        self.assertEqual(decisions[0].reason, ("明示指定",))

    # {
    #   責務: [test_unknown_evidence_is_rejected: 未知の根拠トークンを拒否することを検証する]
    #   処理: [未定義の根拠でcontextを作り, ValueErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    #   エラー: [AssertionError: 未知の根拠が拒否されない場合]
    # }
    def test_unknown_evidence_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            VisibilityContext(evidence=("unknown_pose",))

    # {
    #   責務: [test_context_and_decision_are_immutable: 判定入力と結果が不変であることを検証する]
    #   処理: [contextのfieldへ代入を試み, FrozenInstanceErrorを確認する]
    #   引数: [self: テストケース]
    #   戻り値: []
    #   エラー: [AssertionError: 不変性が保たれない場合]
    # }
    def test_context_and_decision_are_immutable(self) -> None:
        context = VisibilityContext()
        with self.assertRaises(FrozenInstanceError):
            context.evidence = ("sheer",)  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
