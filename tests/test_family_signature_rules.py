"""Tests for the family signature rule registry (pure data, fixture-only shapes)."""

import unittest

from src.comfyui_support_tools.shared.family_signature_rules import (
    ANY_DIM,
    UNKNOWN_FAMILY,
    RuleMatch,
    SignatureClause,
    SignatureRule,
    SignatureRuleRegistry,
    match_rule,
    resolve_rule_matches,
)

_FAMILY_A_KEY = r"fixture_a\.block\.\d+\.weight"
_FAMILY_B_KEY = r"fixture_b\.proj\.weight"


# {
# 責務: [ _rule_a: テスト用の家族Aルール（shape (320, 任意, 3, 3) のtensorに一致する） ]
# 処理: [ 1: 任意次元付きのclauseを1つ持つSignatureRuleを作る ]
# 引数: [ rule_id: ルールの識別子, kinds: 適用種別の集合（Noneなら全種別） ]
# 戻り値: [ rule: 家族Aのテスト用SignatureRule ]
# }
def _rule_a(rule_id: str = "fixture-a", kinds: frozenset[str] | None = None) -> SignatureRule:
    """テスト用の家族Aルールを作る。"""
    return SignatureRule(
        rule_id=rule_id,
        family="family_a",
        version=1,
        clauses=(SignatureClause(_FAMILY_A_KEY, (320, ANY_DIM, 3, 3)),),
        kinds=kinds,
        description="fixture family A",
    )


# {
# 責務: [ _rule_b: テスト用の家族Bルール（2次元のprojに一致する） ]
# 処理: [ 1: 固定shapeのclauseを1つ持つSignatureRuleを作る ]
# 引数: [ なし ]
# 戻り値: [ rule: 家族Bのテスト用SignatureRule ]
# }
def _rule_b() -> SignatureRule:
    """テスト用の家族Bルールを作る。"""
    return SignatureRule(
        rule_id="fixture-b",
        family="family_b",
        version=2,
        clauses=(SignatureClause(_FAMILY_B_KEY, (768, 768)),),
        description="fixture family B",
    )


# {
#   責務: [ SignatureClauseValidationTest: SignatureClauseの生成時検証（正規表現・shape形式）を確認するテスト群 ]
#   フィールド: [ なし ]
# }
class SignatureClauseValidationTest(unittest.TestCase):
    # {
    #   責務: [ test_invalid_regex_is_rejected: 不正な正規表現を生成時に拒否することを確認する ]
    #   処理: [ 1: 閉じていない括弧の正規表現でSignatureClauseを作る, 2: ValueErrorを期待する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_invalid_regex_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            SignatureClause("broken(", (1,))

    # {
    #   責務: [ test_invalid_dimensions_are_rejected: 空・bool・0以下の次元を拒否することを確認する ]
    #   処理: [ 1: 空のshapeを拒否する, 2: bool次元と0以下の次元を拒否する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_invalid_dimensions_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            SignatureClause("x", ())
        with self.assertRaises(ValueError):
            SignatureClause("x", (True, 3))
        with self.assertRaises(ValueError):
            SignatureClause("x", (0, 3))


# {
#   責務: [ SignatureRuleValidationTest: SignatureRuleの生成時検証（識別子・版・clause）を確認するテスト群 ]
#   フィールド: [ なし ]
# }
class SignatureRuleValidationTest(unittest.TestCase):
    # {
    #   責務: [ test_empty_rule_fields_are_rejected: 識別子・家族・版・clauseの不正を拒否することを確認する ]
    #   処理: [ 1: 空のrule_idと空のfamilyを拒否する, 2: 版0と空clausesを拒否する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_empty_rule_fields_are_rejected(self) -> None:
        clause = SignatureClause("x", (1,))
        with self.assertRaises(ValueError):
            SignatureRule(rule_id="", family="f", version=1, clauses=(clause,))
        with self.assertRaises(ValueError):
            SignatureRule(rule_id="r", family="", version=1, clauses=(clause,))
        with self.assertRaises(ValueError):
            SignatureRule(rule_id="r", family="f", version=0, clauses=(clause,))
        with self.assertRaises(ValueError):
            SignatureRule(rule_id="r", family="f", version=1, clauses=())


# {
#   責務: [ SignatureMatchingTest: shape照合と一致結果の決定性を確認するテスト群 ]
#   フィールド: [ なし ]
# }
class SignatureMatchingTest(unittest.TestCase):
    # {
    #   責務: [ test_positive_fixture_matches_with_provenance: 正例のfixtureが一致し由来のtensor名を記録することを確認する ]
    #   処理: [ 1: 期待shapeに合うtensorを含むmappingを作る, 2: match_ruleで照合する, 3: 一致したtensor名を確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_positive_fixture_matches_with_provenance(self) -> None:
        shapes = {"fixture_a.block.0.weight": [320, 1024, 3, 3]}
        match = match_rule(_rule_a(), shapes)
        self.assertEqual(
            match,
            RuleMatch(
                rule_id="fixture-a",
                family="family_a",
                version=1,
                matched_keys=("fixture_a.block.0.weight",),
            ),
        )

    # {
    #   責務: [ test_near_match_negative_is_not_matched: 名前は合うがshapeが違うtensorを一致させないことを確認する ]
    #   処理: [ 1: 先頭次元が期待値と違うshapeを与える, 2: match_ruleがNoneを返すことを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_near_match_negative_is_not_matched(self) -> None:
        shapes = {"fixture_a.block.0.weight": [321, 1024, 3, 3]}
        self.assertIsNone(match_rule(_rule_a(), shapes))

    # {
    #   責務: [ test_ambiguous_keys_pick_smallest_matching_name: 複数tensorが一致する時に決定的な最小名を選ぶことを確認する ]
    #   処理: [ 1: 一致する2つのtensor名を与える, 2: 一致結果が昇順で最小の名前になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_ambiguous_keys_pick_smallest_matching_name(self) -> None:
        shapes = {
            "fixture_a.block.9.weight": [320, 768, 3, 3],
            "fixture_a.block.1.weight": [320, 2048, 3, 3],
        }
        match = match_rule(_rule_a(), shapes)
        self.assertIsNotNone(match)
        self.assertEqual(match.matched_keys, ("fixture_a.block.1.weight",))

    # {
    #   責務: [ test_invalid_shape_values_are_not_matched: bool・0以下・非list のshape値を一致させないことを確認する ]
    #   処理: [ 1: 不正なshape値を順に与える, 2: いずれもNoneになることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_invalid_shape_values_are_not_matched(self) -> None:
        for bad in ([True, 1024, 3, 3], [320, 0, 3, 3], [320, -1, 3, 3], "320,4,3,3", []):
            with self.subTest(bad=bad):
                self.assertIsNone(match_rule(_rule_a(), {"fixture_a.block.0.weight": bad}))


# {
#   責務: [ SignatureRegistryTest: registryの登録・種別適用・家族判定の解決を確認するテスト群 ]
#   フィールド: [ なし ]
# }
class SignatureRegistryTest(unittest.TestCase):
    # {
    #   責務: [ test_extension_family_registers_without_editing_existing_rules: 新family fixtureを登録するだけで判定できることを確認する ]
    #   処理: [ 1: 既存の家族Aルールだけを登録する, 2: 家族Bのfixtureを追加登録する, 3: 家族Bのshapeで家族Bと判定されることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_extension_family_registers_without_editing_existing_rules(self) -> None:
        registry = SignatureRuleRegistry([_rule_a()])
        registry.register(_rule_b())
        result = registry.evaluate({"fixture_b.proj.weight": [768, 768]}, "checkpoint")
        self.assertEqual(result.family, "family_b")
        self.assertEqual(registry.rule_ids, ("fixture-a", "fixture-b"))

    # {
    #   責務: [ test_conflicting_evidence_becomes_unknown: 2家族に一致する証拠をunknownへ解決することを確認する ]
    #   処理: [ 1: 家族Aと家族Bの両方に一致するshapesを与える, 2: 判定結果がunknownで競合理由を含むことを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_conflicting_evidence_becomes_unknown(self) -> None:
        registry = SignatureRuleRegistry([_rule_a(), _rule_b()])
        shapes = {
            "fixture_a.block.0.weight": [320, 1024, 3, 3],
            "fixture_b.proj.weight": [768, 768],
        }
        result = registry.evaluate(shapes, "checkpoint")
        self.assertEqual(result.family, UNKNOWN_FAMILY)
        self.assertIn("Conflicting signature rules", result.reason)
        self.assertEqual(len(result.matches), 2)

    # {
    #   責務: [ test_unsupported_variant_falls_back_to_unknown: 未登録の変種を誤って家族へ一致させないことを確認する ]
    #   処理: [ 1: 登録されていないキー名の変種shapesを与える, 2: どのルールにも一致せずunknownになることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_unsupported_variant_falls_back_to_unknown(self) -> None:
        registry = SignatureRuleRegistry([_rule_a(), _rule_b()])
        result = registry.evaluate({"converted.fixture_b.proj.weight": [768, 768]}, "checkpoint")
        self.assertEqual(result.family, UNKNOWN_FAMILY)
        self.assertEqual(result.matches, ())

    # {
    #   責務: [ test_recognized_unsupported_marker_is_unknown: unknown家族のルールが一致した時に非対応として返すことを確認する ]
    #   処理: [ 1: family=unknownのルールを登録する, 2: 一致させるとunknownで非対応の理由になることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_recognized_unsupported_marker_is_unknown(self) -> None:
        marker = SignatureRule(
            rule_id="fixture-unsupported",
            family=UNKNOWN_FAMILY,
            version=1,
            clauses=(SignatureClause(_FAMILY_B_KEY, (768, 768)),),
        )
        result = SignatureRuleRegistry([marker]).evaluate(
            {"fixture_b.proj.weight": [768, 768]}, "checkpoint"
        )
        self.assertEqual(result.family, UNKNOWN_FAMILY)
        self.assertIn("Recognized unsupported signature", result.reason)

    # {
    #   責務: [ test_kind_applicability_limits_rules: 適用種別外のルールを照合しないことを確認する ]
    #   処理: [ 1: loraだけに適用する家族Aルールを登録する, 2: checkpointでは一致せず、loraでは一致することを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_kind_applicability_limits_rules(self) -> None:
        registry = SignatureRuleRegistry([_rule_a(kinds=frozenset({"lora"}))])
        shapes = {"fixture_a.block.0.weight": [320, 1024, 3, 3]}
        self.assertEqual(registry.evaluate(shapes, "checkpoint").family, UNKNOWN_FAMILY)
        self.assertEqual(registry.evaluate(shapes, "lora").family, "family_a")

    # {
    #   責務: [ test_duplicate_rule_id_is_rejected: 同じrule_idの登録を拒否することを確認する ]
    #   処理: [ 1: 同じidの2つ目のルールを登録する, 2: ValueErrorになることを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_duplicate_rule_id_is_rejected(self) -> None:
        registry = SignatureRuleRegistry([_rule_a()])
        with self.assertRaises(ValueError):
            registry.register(_rule_a())

    # {
    #   責務: [ test_none_shapes_and_input_are_not_modified: 入力がNoneでも例外にならず、入力mappingを変更しないことを確認する ]
    #   処理: [ 1: shapesにNoneを与えてunknownになることを確認する, 2: 一致評価後も入力mappingの内容が変わらないことを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_none_shapes_and_input_are_not_modified(self) -> None:
        registry = SignatureRuleRegistry([_rule_a()])
        self.assertEqual(registry.evaluate(None, "checkpoint").family, UNKNOWN_FAMILY)
        shapes = {"fixture_a.block.0.weight": [320, 1024, 3, 3]}
        registry.evaluate(shapes, "checkpoint")
        self.assertEqual(shapes, {"fixture_a.block.0.weight": [320, 1024, 3, 3]})

    # {
    #   責務: [ test_resolve_without_matches_is_unknown: 一致が無い場合にunknownを返すことを確認する ]
    #   処理: [ 1: 空の一致一覧を解決する, 2: unknownで理由が空でないことを確認する ]
    #   引数: [ なし ]
    #   戻り値: [ None ]
    # }
    def test_resolve_without_matches_is_unknown(self) -> None:
        result = resolve_rule_matches([])
        self.assertEqual(result.family, UNKNOWN_FAMILY)
        self.assertTrue(result.reason)


if __name__ == "__main__":
    unittest.main()
