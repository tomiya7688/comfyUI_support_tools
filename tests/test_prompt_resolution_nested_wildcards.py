from __future__ import annotations

import unittest

from src.comfyui_support_tools.applications.prompt_resolution.nested_resolution import (
    WildcardCycleError,
    WildcardDepthError,
    WildcardReferenceError,
    expand_nested_wildcards,
)
from src.comfyui_support_tools.applications.prompt_resolution.wildcard_resolution import (
    WildcardDefinition,
    WildcardEntry,
)


# {
#   責務: [_definition: テスト用のワイルドカード定義を1候補で組み立てる]
#   処理: [名前と本文から候補1件の定義を作る]
#   引数: [name: ワイルドカード名, text: 候補本文]
#   戻り値: [WildcardDefinition: テスト用の定義]
# }
def _definition(name: str, *texts: str) -> WildcardDefinition:
    return WildcardDefinition(name=name, entries=tuple(WildcardEntry(text=text) for text in texts))


# {
#   責務: [NestedWildcardExpansionTests: ネスト参照の展開と循環・深さの拒否を検証する]
#   処理: [1: 単純な入れ子の展開を確認する, 2: 再現性を確認する, 3: 循環と深さ超過の拒否を確認する, 4: 不正入力を確認する]
#   フィールド: []
# }
class NestedWildcardExpansionTests(unittest.TestCase):
    # {
    #   責務: [test_expands_nested_reference: 参照先の定義が再帰的に展開されることを検証する]
    #   処理: [1: 2段の定義を作る, 2: ルートを展開する, 3: 参照が本文に置き換わることを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_expands_nested_reference(self):
        definitions = {
            "outfit": _definition("outfit", "__top__ and skirt"),
            "top": _definition("top", "blue shirt"),
        }
        self.assertEqual(expand_nested_wildcards(definitions, "outfit", seed=1), "blue shirt and skirt")

    # {
    #   責務: [test_plain_definition_without_reference_is_unchanged: 参照の無い定義は本文のまま返ることを検証する]
    #   処理: [1: 参照の無い定義を展開する, 2: 本文がそのまま返ることを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_plain_definition_without_reference_is_unchanged(self):
        definitions = {"hair": _definition("hair", "red hair")}
        self.assertEqual(expand_nested_wildcards(definitions, "hair", seed=7), "red hair")

    # {
    #   責務: [test_multiple_references_use_distinct_seeds_deterministically: 同じ参照が複数あっても同じseedで同じ結果になることを検証する]
    #   処理: [1: 同じ参照を2回含む定義を作る, 2: 同じseedで2回展開する, 3: 結果が一致することを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_multiple_references_use_distinct_seeds_deterministically(self):
        definitions = {
            "pair": _definition("pair", "__color__ / __color__"),
            "color": WildcardDefinition(
                name="color",
                entries=tuple(WildcardEntry(text=text) for text in ("red", "blue", "green", "black")),
            ),
        }
        first = expand_nested_wildcards(definitions, "pair", seed=42)
        second = expand_nested_wildcards(definitions, "pair", seed=42)
        self.assertEqual(first, second)
        self.assertNotIn("__", first)

    # {
    #   責務: [test_three_level_nesting_is_expanded: 3段の入れ子が展開されることを検証する]
    #   処理: [1: a→b→c の定義を作る, 2: aを展開する, 3: cの本文まで置き換わることを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_three_level_nesting_is_expanded(self):
        definitions = {
            "a": _definition("a", "[__b__]"),
            "b": _definition("b", "<__c__>"),
            "c": _definition("c", "leaf"),
        }
        self.assertEqual(expand_nested_wildcards(definitions, "a", seed=0), "[<leaf>]")

    # {
    #   責務: [test_self_reference_is_rejected_as_cycle: 自己参照が循環として拒否されることを検証する]
    #   処理: [1: 自分自身を参照する定義を作る, 2: 展開して循環エラーになることを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_self_reference_is_rejected_as_cycle(self):
        definitions = {"loop": _definition("loop", "x __loop__")}
        with self.assertRaises(WildcardCycleError):
            expand_nested_wildcards(definitions, "loop", seed=0)

    # {
    #   責務: [test_indirect_cycle_is_rejected: 相互参照の循環が拒否されることを検証する]
    #   処理: [1: a→b→a の定義を作る, 2: 展開して循環エラーになり経路が含まれることを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_indirect_cycle_is_rejected(self):
        definitions = {
            "a": _definition("a", "__b__"),
            "b": _definition("b", "__a__"),
        }
        with self.assertRaises(WildcardCycleError) as context:
            expand_nested_wildcards(definitions, "a", seed=0)
        self.assertIn("a -> b -> a", str(context.exception))

    # {
    #   責務: [test_depth_limit_rejects_deep_nesting: 深さ上限を超えるネストが拒否されることを検証する]
    #   処理: [1: 4段の定義を作る, 2: 上限3で展開して深さエラーになることを確認する, 3: 上限4では展開できることを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_depth_limit_rejects_deep_nesting(self):
        definitions = {
            "d1": _definition("d1", "__d2__"),
            "d2": _definition("d2", "__d3__"),
            "d3": _definition("d3", "__d4__"),
            "d4": _definition("d4", "end"),
        }
        with self.assertRaises(WildcardDepthError):
            expand_nested_wildcards(definitions, "d1", seed=0, max_depth=3)
        self.assertEqual(expand_nested_wildcards(definitions, "d1", seed=0, max_depth=4), "end")

    # {
    #   責務: [test_missing_reference_is_rejected: 存在しない参照先が拒否されることを検証する]
    #   処理: [1: 未定義の名前を参照する定義を作る, 2: 展開して参照エラーになることを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_missing_reference_is_rejected(self):
        definitions = {"top": _definition("top", "__missing__")}
        with self.assertRaises(WildcardReferenceError):
            expand_nested_wildcards(definitions, "top", seed=0)

    # {
    #   責務: [test_invalid_arguments_are_rejected: 不正な起点・seed・深さ上限が拒否されることを検証する]
    #   処理: [1: 未定義の起点を確認する, 2: seedの型を確認する, 3: 深さ上限0を確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_invalid_arguments_are_rejected(self):
        definitions = {"hair": _definition("hair", "red")}
        with self.assertRaises(WildcardReferenceError):
            expand_nested_wildcards(definitions, "eyes", seed=0)
        with self.assertRaises(TypeError):
            expand_nested_wildcards(definitions, "hair", seed="0")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            expand_nested_wildcards(definitions, "hair", seed=0, max_depth=0)

    # {
    #   責務: [test_definitions_are_not_mutated: 展開が入力の定義を変更しないことを検証する]
    #   処理: [1: 定義の候補数と本文を保存する, 2: 展開する, 3: 定義が変わらないことを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_definitions_are_not_mutated(self):
        definitions = {
            "outfit": _definition("outfit", "__top__"),
            "top": _definition("top", "shirt"),
        }
        before = {name: definition for name, definition in definitions.items()}
        expand_nested_wildcards(definitions, "outfit", seed=3)
        self.assertEqual(definitions, before)
        self.assertEqual(definitions["top"].entries[0].text, "shirt")
