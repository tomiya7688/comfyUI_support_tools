from __future__ import annotations

import unittest

from src.comfyui_support_tools.applications.prompt_resolution.wildcard_resolution import (
    WildcardDefinition,
    WildcardEntry,
    resolve_wildcard_definition,
    validate_wildcard_definition,
)


# {
#   責務: [_definition: テスト用のワイルドカード定義を組み立てる]
#   処理: [重みつき本文の組を候補列へ変換する]
#   引数: [weighted_texts: (本文, 相対重み) の組]
#   戻り値: [WildcardDefinition: テスト用の定義]
# }
def _definition(*weighted_texts: tuple[str, float]) -> WildcardDefinition:
    return WildcardDefinition(
        name="hair",
        entries=tuple(WildcardEntry(text=text, weight=weight) for text, weight in weighted_texts),
    )


# {
#   責務: [WildcardResolutionTests: ワイルドカード定義解決の純粋関数を検証する]
#   処理: [1: 同一seedの再現性を確認する, 2: 重みに従う選択を確認する, 3: 選択記録と不正入力を確認する]
#   フィールド: []
# }
class WildcardResolutionTests(unittest.TestCase):
    # {
    #   責務: [test_same_seed_gives_same_resolution: 同じseedで同じ結果になることを検証する]
    #   処理: [1: 複数候補の定義を作る, 2: 同じseedで複数回解決する, 3: 文字列と選択記録が一致することを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_same_seed_gives_same_resolution(self):
        definition = _definition(("red", 1.0), ("blue", 1.0), ("green", 2.0), ("black", 1.0))
        for seed in (0, 1, 42, 12345):
            first = resolve_wildcard_definition(definition, seed)
            for _ in range(5):
                self.assertEqual(resolve_wildcard_definition(definition, seed), first)

    # {
    #   責務: [test_seed_sequence_is_reproducible_across_calls: 連続したseedの並びが毎回同じ結果になることを検証する]
    #   処理: [1: seed 0からの系列を2回解決する, 2: 両方の系列が一致することを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_seed_sequence_is_reproducible_across_calls(self):
        definition = _definition(("a", 1.0), ("b", 3.0), ("c", 1.0))
        first_run = [resolve_wildcard_definition(definition, seed).value for seed in range(50)]
        second_run = [resolve_wildcard_definition(definition, seed).value for seed in range(50)]
        self.assertEqual(first_run, second_run)

    # {
    #   責務: [test_global_random_state_is_not_consumed: グローバル乱数状態を変えないことを検証する]
    #   処理: [1: グローバル乱数を固定する, 2: 解決を実行する, 3: 次のグローバル乱数が変わらないことを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_global_random_state_is_not_consumed(self):
        import random

        definition = _definition(("a", 1.0), ("b", 1.0))
        random.seed(7)
        expected = random.random()
        random.seed(7)
        resolve_wildcard_definition(definition, 99)
        self.assertEqual(random.random(), expected)

    # {
    #   責務: [test_zero_weight_entry_is_never_chosen: 重み0の候補が選ばれないことを検証する]
    #   処理: [1: 重み0の候補を含む定義を作る, 2: 多数のseedで解決する, 3: 重み0の本文が現れないことを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_zero_weight_entry_is_never_chosen(self):
        definition = _definition(("skip", 0.0), ("use", 1.0))
        values = {resolve_wildcard_definition(definition, seed).value for seed in range(200)}
        self.assertEqual(values, {"use"})

    # {
    #   責務: [test_resolution_records_selected_entry: 解決結果に採用した選択の記録が入ることを検証する]
    #   処理: [1: 定義を解決する, 2: 文字列・位置・重み・seed・名前を確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_resolution_records_selected_entry(self):
        definition = _definition(("red", 1.0), ("blue", 2.5))
        result = resolve_wildcard_definition(definition, 3)
        self.assertEqual(result.name, "hair")
        self.assertEqual(result.value, definition.entries[result.entry_index].text)
        self.assertEqual(result.weight, definition.entries[result.entry_index].weight)
        self.assertEqual(result.seed, 3)

    # {
    #   責務: [test_weights_bias_selection: 相対重みに従って選択比率が偏ることを検証する]
    #   処理: [1: 重み1と重み9の定義を作る, 2: 多数のseedで解決する, 3: 重い候補が大半であることを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_weights_bias_selection(self):
        definition = _definition(("light", 1.0), ("heavy", 9.0))
        counts = {"light": 0, "heavy": 0}
        for seed in range(1000):
            counts[resolve_wildcard_definition(definition, seed).value] += 1
        self.assertGreater(counts["heavy"], counts["light"] * 4)

    # {
    #   責務: [test_invalid_definitions_are_rejected: 不正な定義と不正なseedを拒否することを検証する]
    #   処理: [1: 空の候補, 正の重みなし, 負の重み, 空本文を確認する, 2: bool・文字列のseedを確認する]
    #   引数: [self: unittest test instance]
    #   戻り値: []
    # }
    def test_invalid_definitions_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_wildcard_definition(WildcardDefinition(name="x", entries=()))
        with self.assertRaises(ValueError):
            resolve_wildcard_definition(_definition(("a", 0.0), ("b", 0.0)), 1)
        with self.assertRaises(ValueError):
            resolve_wildcard_definition(_definition(("a", -1.0)), 1)
        with self.assertRaises(ValueError):
            resolve_wildcard_definition(_definition(("  ", 1.0)), 1)
        with self.assertRaises(TypeError):
            resolve_wildcard_definition(_definition(("a", 1.0)), True)
        with self.assertRaises(TypeError):
            resolve_wildcard_definition(_definition(("a", 1.0)), "1")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
