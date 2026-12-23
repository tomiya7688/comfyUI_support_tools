"""Tests for the deterministic structured prompt builder (Issue #239 stage 1)."""

import unittest

from src.comfyui_support_tools.shared.contracts.structured_prompt import (
    MAX_TAG_LENGTH,
    MAX_TAGS_PER_CATEGORY,
    StructuredPrompt,
)
from src.comfyui_support_tools.shared.structured_prompt_builder import (
    assemble_positive_prompt,
    build_structured_prompt,
    normalize_tags,
    structured_prompt_from_output,
    validate_structured_output,
)


# {
#   責務: [_valid_output: 有効な構造化出力の辞書を作る]
#   処理: [全必須項目を埋めた辞書を返す]
#   引数: []
#   戻り値: [dict: テスト用の有効な出力]
# }
def _valid_output() -> dict:
    return {
        "positive_prompt": "masterpiece, 1girl, city, cowboy shot",
        "negative_prompt": "lowres",
        "character": ["1girl"],
        "style": ["anime"],
        "composition": ["cowboy shot"],
        "quality": ["masterpiece"],
    }


# {
#   責務: [NormalizeTagsTest: normalize_tags の正規化と順序保持を検証する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [テストクラスとしてテストを集約する]
# }
class NormalizeTagsTest(unittest.TestCase):
    # {
    #   責務: [test_strips_drops_empty_and_dedupes_case_insensitively: 空白・空要素の除去と大文字小文字を無視した重複除去を確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_strips_drops_empty_and_dedupes_case_insensitively(self):
        self.assertEqual(
            normalize_tags(["  1girl ", "", "   ", "1GIRL", "sky", "sky"]),
            ("1girl", "sky"),
        )

    # {
    #   責務: [test_keeps_input_order: 正規化後も入力順が保たれることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_keeps_input_order(self):
        self.assertEqual(normalize_tags(["b", "a", "c"]), ("b", "a", "c"))


# {
#   責務: [AssemblePositivePromptTest: assemble_positive_prompt の組み立て規則を検証する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [テストクラスとしてテストを集約する]
# }
class AssemblePositivePromptTest(unittest.TestCase):
    # {
    #   責務: [test_assembles_in_fixed_category_order: カテゴリが固定順序で連結されることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_assembles_in_fixed_category_order(self):
        text = assemble_positive_prompt(
            {
                "style": ["anime"],
                "composition": ["upper body"],
                "character": ["1girl"],
                "quality": ["masterpiece"],
            }
        )
        self.assertEqual(text, "masterpiece, 1girl, upper body, anime")

    # {
    #   責務: [test_same_input_gives_same_output: 同じ入力から同じ肯定プロンプトが得られることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_same_input_gives_same_output(self):
        categories = {"character": ["1girl", "blue hair"], "style": ["oil painting"]}
        first = assemble_positive_prompt(categories)
        second = assemble_positive_prompt(dict(reversed(list(categories.items()))))
        self.assertEqual(first, second)

    # {
    #   責務: [test_removes_duplicates_across_categories: カテゴリをまたぐ重複が除かれることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_removes_duplicates_across_categories(self):
        text = assemble_positive_prompt(
            {"quality": ["best quality"], "style": ["Best Quality", "anime"]}
        )
        self.assertEqual(text, "best quality, anime")

    # {
    #   責務: [test_empty_input_gives_empty_string: 空入力で空文字が返ることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_empty_input_gives_empty_string(self):
        self.assertEqual(assemble_positive_prompt({}), "")

    # {
    #   責務: [test_unknown_category_raises: 未知のカテゴリで例外になることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_unknown_category_raises(self):
        with self.assertRaises(ValueError):
            assemble_positive_prompt({"background": ["forest"]})


# {
#   責務: [BuildStructuredPromptTest: build_structured_prompt の組み立て結果を検証する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [テストクラスとしてテストを集約する]
# }
class BuildStructuredPromptTest(unittest.TestCase):
    # {
    #   責務: [test_builds_all_fields: 全項目が期待どおりに組み立てられることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_builds_all_fields(self):
        result = build_structured_prompt(
            {
                "character": [" 1girl ", ""],
                "style": ["anime"],
                "composition": ["cowboy shot"],
                "quality": ["masterpiece", "masterpiece"],
            },
            negative_tags=["lowres", " ", "lowres", "bad hands"],
        )
        self.assertEqual(
            result,
            StructuredPrompt(
                positive_prompt="masterpiece, 1girl, cowboy shot, anime",
                negative_prompt="lowres, bad hands",
                character=("1girl",),
                style=("anime",),
                composition=("cowboy shot",),
                quality=("masterpiece",),
            ),
        )

    # {
    #   責務: [test_missing_categories_become_empty: 未指定のカテゴリが空になることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_missing_categories_become_empty(self):
        result = build_structured_prompt({"character": ["1girl"]})
        self.assertEqual(result.positive_prompt, "1girl")
        self.assertEqual(result.negative_prompt, "")
        self.assertEqual(result.style, ())

    # {
    #   責務: [test_unknown_category_raises: 未知のカテゴリで例外になることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_unknown_category_raises(self):
        with self.assertRaises(ValueError):
            build_structured_prompt({"camera": ["35mm"]})


# {
#   責務: [StructuredPromptContractTest: StructuredPrompt の型検証を確認する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [テストクラスとしてテストを集約する]
# }
class StructuredPromptContractTest(unittest.TestCase):
    # {
    #   責務: [test_rejects_non_string_text: 文字列項目に非文字列を渡すと例外になることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_non_string_text(self):
        with self.assertRaises(ValueError):
            StructuredPrompt(positive_prompt=None, negative_prompt="")

    # {
    #   責務: [test_rejects_non_tuple_tags: タグ項目がtupleでないと例外になることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_non_tuple_tags(self):
        with self.assertRaises(ValueError):
            StructuredPrompt(positive_prompt="a", negative_prompt="", style=["anime"])

    # {
    #   責務: [test_rejects_non_string_tag: タグに非文字列が含まれると例外になることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_rejects_non_string_tag(self):
        with self.assertRaises(ValueError):
            StructuredPrompt(positive_prompt="a", negative_prompt="", quality=(1,))


# {
#   責務: [ValidateStructuredOutputTest: validate_structured_output の検証規則を確認する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [テストクラスとしてテストを集約する]
# }
class ValidateStructuredOutputTest(unittest.TestCase):
    # {
    #   責務: [test_valid_output_passes: 有効な出力が検証を通ることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_valid_output_passes(self):
        result = validate_structured_output(_valid_output())
        self.assertTrue(result.is_valid)
        self.assertEqual(result.warnings, ())

    # {
    #   責務: [test_non_mapping_is_rejected: object以外の出力が拒否されることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_non_mapping_is_rejected(self):
        self.assertFalse(validate_structured_output("not json object").is_valid)
        self.assertFalse(validate_structured_output(["a"]).is_valid)

    # {
    #   責務: [test_missing_required_keys_are_reported: 必須項目の欠落が理由つきで報告されることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_missing_required_keys_are_reported(self):
        data = _valid_output()
        del data["positive_prompt"]
        del data["style"]
        result = validate_structured_output(data)
        self.assertFalse(result.is_valid)
        self.assertIn("positive_promptがありません", result.errors)
        self.assertIn("styleがありません", result.errors)

    # {
    #   責務: [test_empty_positive_prompt_is_rejected: 空の肯定プロンプトが拒否されることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_empty_positive_prompt_is_rejected(self):
        data = _valid_output()
        data["positive_prompt"] = "   "
        self.assertFalse(validate_structured_output(data).is_valid)

    # {
    #   責務: [test_wrong_types_are_rejected: 型の誤りが項目ごとに報告されることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_wrong_types_are_rejected(self):
        data = _valid_output()
        data["negative_prompt"] = None
        data["character"] = "1girl"
        data["quality"] = ["ok", 3]
        result = validate_structured_output(data)
        self.assertEqual(len(result.errors), 3)

    # {
    #   責務: [test_too_many_tags_is_rejected: タグ数の上限超過が拒否されることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_too_many_tags_is_rejected(self):
        data = _valid_output()
        data["style"] = [f"tag{i}" for i in range(MAX_TAGS_PER_CATEGORY + 1)]
        self.assertFalse(validate_structured_output(data).is_valid)

    # {
    #   責務: [test_too_long_tag_is_rejected: タグ文字数の上限超過が拒否されることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_too_long_tag_is_rejected(self):
        data = _valid_output()
        data["composition"] = ["x" * (MAX_TAG_LENGTH + 1)]
        self.assertFalse(validate_structured_output(data).is_valid)

    # {
    #   責務: [test_unknown_key_is_warning_only: 未知のキーが警告のみになることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_unknown_key_is_warning_only(self):
        data = _valid_output()
        data["extra"] = "value"
        result = validate_structured_output(data)
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.warnings), 1)


# {
#   責務: [StructuredPromptFromOutputTest: structured_prompt_from_output の変換と失敗を確認する]
#   フィールド: [unittest.TestCaseのassertion機能]
#   処理: [テストクラスとしてテストを集約する]
# }
class StructuredPromptFromOutputTest(unittest.TestCase):
    # {
    #   責務: [test_converts_valid_output: 有効な出力がタグ正規化つきで変換されることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_converts_valid_output(self):
        data = _valid_output()
        data["character"] = [" 1girl ", "1girl", "blue hair"]
        result = structured_prompt_from_output(data)
        self.assertEqual(result.character, ("1girl", "blue hair"))
        self.assertEqual(result.positive_prompt, "masterpiece, 1girl, city, cowboy shot")
        self.assertEqual(result.negative_prompt, "lowres")

    # {
    #   責務: [test_invalid_output_raises_with_reason: 無効な出力で理由つきの例外になることを確認する]
    #   処理: [入力を与えて期待値と比較する]
    #   引数: [self: テストケース]
    #   戻り値: []
    # }
    def test_invalid_output_raises_with_reason(self):
        with self.assertRaises(ValueError) as ctx:
            structured_prompt_from_output({"positive_prompt": "a"})
        self.assertIn("negative_promptがありません", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
