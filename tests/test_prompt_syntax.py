from __future__ import annotations

import dataclasses
import random
import unittest

from comfyui_support_tools.shared.prompt_syntax.expander import (
    MAX_WILDCARD_DEPTH,
    expand_parsed_prompt,
    expand_prompt_text,
)
from comfyui_support_tools.shared.prompt_syntax.nodes import (
    Choice,
    Literal,
    LoraTag,
    ParsedPrompt,
    PromptSyntaxError,
    WildcardReference,
)
from comfyui_support_tools.shared.prompt_syntax.parser import (
    collect_wildcard_names,
    parse_prompt,
)


# {
#   責務: [_first: 常に先頭の選択肢を選ぶ決定的な選択関数]
#   処理: [1: 選択肢の個数を受け取る, 2: 先頭の番号0を返す]
#   引数: [count: 選択肢の個数]
#   戻り値: [int: 常に0]
# }
def _first(count: int) -> int:
    return 0


# {
#   責務: [_last: 常に末尾の選択肢を選ぶ決定的な選択関数]
#   処理: [1: 選択肢の個数を受け取る, 2: 末尾の番号を返す]
#   引数: [count: 選択肢の個数]
#   戻り値: [int: 個数から1を引いた末尾の番号]
# }
def _last(count: int) -> int:
    return count - 1


# {
#   責務: [_no_wildcard: ワイルドカードが解決されないことを確認するための解決関数]
#   処理: [1: 呼ばれたら予期しない解決として失敗させる]
#   引数: [name: 解決しようとしたワイルドカード名]
#   戻り値: [str: 返さない（呼ばれた時点で失敗する）]
#   エラー: [AssertionError: ワイルドカードが解決された場合]
# }
def _no_wildcard(name: str) -> str:
    raise AssertionError(f"予期しないワイルドカード解決: {name}")


# {
#   責務: [PromptParserTests: Prompt構文の解析結果と構文エラーの位置を確認する]
#   フィールド: [なし: 各testは独立して解析する]
# }
class PromptParserTests(unittest.TestCase):
    # {
    #   責務: [test_plain_text_becomes_single_literal: 記法の無い文字列が1つの通常文字列になることを確認する]
    #   処理: [1: 通常の文字列を解析する, 2: 単一のLiteralになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_plain_text_becomes_single_literal(self) -> None:
        parsed = parse_prompt("1girl, smile")
        self.assertEqual(parsed.nodes, (Literal("1girl, smile"),))

    # {
    #   責務: [test_choice_and_wildcard_nodes: 選択肢とワイルドカード参照が正しいノードになることを確認する]
    #   処理: [1: {red|blue} と __pose__ を含む文字列を解析する, 2: 選択肢の中身と参照名を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_choice_and_wildcard_nodes(self) -> None:
        parsed = parse_prompt("{red|blue} hair, __pose__")
        self.assertEqual(
            parsed.nodes,
            (
                Choice(((Literal("red"),), (Literal("blue"),))),
                Literal(" hair, "),
                WildcardReference("pose"),
            ),
        )

    # {
    #   責務: [test_lora_tag_node: LoRAタグが山括弧付きのLoraTagになることを確認する]
    #   処理: [1: <lora:...> を解析する, 2: LoraTagの中身が lora: で始まることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_lora_tag_node(self) -> None:
        parsed = parse_prompt("<lora:detail:0.7>")
        self.assertEqual(parsed.nodes, (LoraTag((Literal("lora:detail:0.7"),)),))

    # {
    #   責務: [test_unclosed_choice_reports_opening_position: 閉じていない{が開き位置付きで報告されることを確認する]
    #   処理: [1: 2行目で閉じていない { を含む文字列を解析する, 2: 位置・行・列と例外種別を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_unclosed_choice_reports_opening_position(self) -> None:
        with self.assertRaises(PromptSyntaxError) as context:
            parse_prompt("first line\n{a|b")
        error = context.exception
        self.assertIsInstance(error, ValueError)
        self.assertEqual(error.position, 11)
        self.assertEqual(error.line, 2)
        self.assertEqual(error.column, 1)
        self.assertIn("2行1列", str(error))

    # {
    #   責務: [test_stray_closing_brace_is_error: 対応する {が無い}が位置付きの誤りになることを確認する]
    #   処理: [1: a}b を解析する, 2: 誤りの位置が } の位置（1）であることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_stray_closing_brace_is_error(self) -> None:
        with self.assertRaises(PromptSyntaxError) as context:
            parse_prompt("a}b")
        self.assertEqual(context.exception.position, 1)
        self.assertEqual(context.exception.column, 2)

    # {
    #   責務: [test_empty_choice_is_error: 中身の無い{}が誤りとして報告されることを確認する]
    #   処理: [1: {} を解析する, 2: 空の選択肢の誤りになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_choice_is_error(self) -> None:
        with self.assertRaisesRegex(PromptSyntaxError, "選択肢が空です"):
            parse_prompt("{}")

    # {
    #   責務: [test_empty_alternative_is_allowed: 空の選択肢を含む{a|}は有効であることを確認する]
    #   処理: [1: {a|} を解析する, 2: 選択肢が2つで2つ目が空であることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_alternative_is_allowed(self) -> None:
        parsed = parse_prompt("{a|}")
        self.assertEqual(parsed.nodes, (Choice(((Literal("a"),), ())),))

    # {
    #   責務: [test_unclosed_wildcard_and_lora_stay_literal: 閉じていない__と<lora:は通常の文字になることを確認する]
    #   処理: [1: __x と <lora:a を解析する, 2: 例外にならず通常の文字として残ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_unclosed_wildcard_and_lora_stay_literal(self) -> None:
        parsed = parse_prompt("__x and <lora:a")
        self.assertEqual(parsed.nodes, (Literal("__x and <lora:a"),))

    # {
    #   責務: [test_wildcard_with_blank_or_forbidden_name_is_literal: 空名や禁止文字を含む__は参照にならないことを確認する]
    #   処理: [1: 空白だけの名前と波括弧を含む名前を解析する, 2: 参照ノードが無いことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_wildcard_with_blank_or_forbidden_name_is_literal(self) -> None:
        for text in ("__ __", "__a{b}__"):
            with self.subTest(text=text):
                parsed = parse_prompt(text)
                self.assertFalse(any(isinstance(node, WildcardReference) for node in parsed.nodes))

    # {
    #   責務: [test_non_string_input_is_rejected: 文字列以外の入力が拒否されることを確認する]
    #   処理: [1: 数値を解析させる, 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_string_input_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_prompt(123)  # type: ignore[arg-type]

    # {
    #   責務: [test_nodes_are_immutable: 解析結果のノードが書き換えられないことを確認する]
    #   処理: [1: 解析結果のテキストへ代入を試みる, 2: FrozenInstanceErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_nodes_are_immutable(self) -> None:
        literal = Literal("a")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            literal.text = "b"  # type: ignore[misc]

    # {
    #   責務: [test_collect_wildcard_names_in_order: ワイルドカード名を出現順・重複なしで列挙することを確認する]
    #   処理: [1: 選択肢の中・LoRA外の参照を含む文字列を解析する, 2: LoRA内の__は含まれないことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_collect_wildcard_names_in_order(self) -> None:
        parsed = parse_prompt("__a__, {x|__b__}, __a__, <lora:__c__:0.5>")
        self.assertEqual(collect_wildcard_names(parsed), ("a", "b"))

    # {
    #   責務: [test_wildcard_inside_lora_choice_stays_literal: LoRA内の選択肢の中の__が参照にならないことを確認する]
    #   処理: [1: <lora:{__model__|fallback}:0.5> を解析する, 2: __model__ が通常の文字として残り、名前収集に現れないことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_wildcard_inside_lora_choice_stays_literal(self) -> None:
        parsed = parse_prompt("<lora:{__model__|fallback}:0.5>")
        self.assertEqual(
            parsed.nodes,
            (
                LoraTag(
                    (
                        Literal("lora:"),
                        Choice(
                            (
                                (Literal("__model__"),),
                                (Literal("fallback"),),
                            )
                        ),
                        Literal(":0.5"),
                    )
                ),
            ),
        )
        self.assertEqual(collect_wildcard_names(parsed), ())


# {
#   責務: [PromptExpanderTests: 解析済みPromptの展開結果と選択・入れ子の規則を確認する]
#   フィールド: [なし: 各testは独立して展開する]
# }
class PromptExpanderTests(unittest.TestCase):
    # {
    #   責務: [test_legacy_compatible_expansion: 従来の主要記法と同じ結果になることを確認する]
    #   処理: [1: 通常タグ・選択肢・ワイルドカード・LoRAを含むPromptを先頭選択で展開する, 2: 従来と同じ文字列になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_legacy_compatible_expansion(self) -> None:
        result = expand_prompt_text(
            "1girl, {red|blue} hair, __pose__, <lora:detail:0.7>",
            {"pose": "sitting"}.__getitem__,
            _first,
        )
        self.assertEqual(result, "1girl, red hair, sitting, <lora:detail:0.7>")

    # {
    #   責務: [test_last_choice_selects_last_option: 選択関数が末尾を選んだ時に末尾の選択肢が使われることを確認する]
    #   処理: [1: {red|blue} を末尾選択で展開する, 2: blueになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_last_choice_selects_last_option(self) -> None:
        self.assertEqual(expand_prompt_text("{red|blue}", _no_wildcard, _last), "blue")

    # {
    #   責務: [test_nested_choice_expands_chosen_branch: 入れ子の選択肢で選んだ枝の中だけが展開されることを確認する]
    #   処理: [1: {x|{a|b}} を外側2番目、内側先頭で展開する, 2: aになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_nested_choice_expands_chosen_branch(self) -> None:
        choices = iter([1, 0])
        result = expand_prompt_text("{x|{a|b}}", _no_wildcard, lambda count: next(choices))
        self.assertEqual(result, "a")

    # {
    #   責務: [test_lora_choice_is_expanded_but_wildcard_is_not: LoRA内の選択肢は展開し、ワイルドカードは展開しないことを確認する]
    #   処理: [1: <lora:{a|b}:0.5> と <lora:__x__> を展開する, 2: 選択肢だけ展開され__x__は残ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_lora_choice_is_expanded_but_wildcard_is_not(self) -> None:
        self.assertEqual(
            expand_prompt_text("<lora:{a|b}:0.5>", _no_wildcard, _last),
            "<lora:b:0.5>",
        )
        self.assertEqual(
            expand_prompt_text("<lora:__x__:0.5>", _no_wildcard, _first),
            "<lora:__x__:0.5>",
        )

    # {
    #   責務: [test_wildcard_in_lora_choice_is_not_resolved: LoRA内の選択肢で先頭が選ばれても__が展開されないことを確認する]
    #   処理: [1: <lora:{__model__|fallback}:0.5> を先頭選択で展開する, 2: resolverを呼ばず__model__が残ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_wildcard_in_lora_choice_is_not_resolved(self) -> None:
        self.assertEqual(
            expand_prompt_text("<lora:{__model__|fallback}:0.5>", _no_wildcard, _first),
            "<lora:__model__:0.5>",
        )

    # {
    #   責務: [test_wildcard_result_is_parsed_recursively: ワイルドカードの本文に含まれる構文が再帰的に展開されることを確認する]
    #   処理: [1: __outfit__ の本文に選択肢と別の参照を含めて展開する, 2: 入れ子の結果が連結されることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_wildcard_result_is_parsed_recursively(self) -> None:
        values = {"outfit": "{shirt|coat} with __color__", "color": "red"}
        result = expand_prompt_text("__outfit__", values.__getitem__, _first)
        self.assertEqual(result, "shirt with red")

    # {
    #   責務: [test_wildcard_depth_limit: ワイルドカードの無限入れ子が上限で拒否されることを確認する]
    #   処理: [1: 自分自身を参照するワイルドカードを展開する, 2: 入れ子上限のValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_wildcard_depth_limit(self) -> None:
        with self.assertRaisesRegex(ValueError, str(MAX_WILDCARD_DEPTH)):
            expand_prompt_text("__loop__", lambda name: "__loop__", _first)

    # {
    #   責務: [test_out_of_range_choice_is_rejected: 選択関数が範囲外の番号を返した時に拒否されることを確認する]
    #   処理: [1: 2択の選択肢に範囲外の番号を返す関数を渡す, 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_out_of_range_choice_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "範囲外"):
            expand_prompt_text("{a|b}", _no_wildcard, lambda count: count)

    # {
    #   責務: [test_non_string_wildcard_result_is_rejected: 文字列以外のワイルドカード本文が拒否されることを確認する]
    #   処理: [1: 数値を返す解決関数で展開する, 2: ValueErrorになることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_string_wildcard_result_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "文字列"):
            expand_prompt_text("__x__", lambda name: 1, _first)  # type: ignore[arg-type, return-value]

    # {
    #   責務: [test_seeded_random_expansion_is_deterministic: 乱数を渡すと同じ種で同じ結果になることを確認する]
    #   処理: [1: 同じ種の乱数を2組作って同じPromptを展開する, 2: 2回の結果が一致し、候補のいずれかであることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_seeded_random_expansion_is_deterministic(self) -> None:
        first = expand_prompt_text("{a|b|c}", _no_wildcard, random.Random(7).randrange)
        second = expand_prompt_text("{a|b|c}", _no_wildcard, random.Random(7).randrange)
        self.assertEqual(first, second)
        self.assertIn(first, {"a", "b", "c"})

    # {
    #   責務: [test_expand_parsed_prompt_matches_text_entry: 解析済みの入力と文字列の入力で結果が一致することを確認する]
    #   処理: [1: 同じPromptを解析済みと文字列で展開する, 2: 結果が一致することを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_expand_parsed_prompt_matches_text_entry(self) -> None:
        text = "{a|b}, __w__"
        parsed: ParsedPrompt = parse_prompt(text)
        resolver = {"w": "tail"}.__getitem__
        self.assertEqual(
            expand_parsed_prompt(parsed, resolver, _last),
            expand_prompt_text(text, resolver, _last),
        )


if __name__ == "__main__":
    unittest.main()
