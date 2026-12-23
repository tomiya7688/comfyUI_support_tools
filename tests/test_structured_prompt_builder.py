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


class NormalizeTagsTest(unittest.TestCase):
    def test_strips_drops_empty_and_dedupes_case_insensitively(self):
        self.assertEqual(
            normalize_tags(["  1girl ", "", "   ", "1GIRL", "sky", "sky"]),
            ("1girl", "sky"),
        )

    def test_keeps_input_order(self):
        self.assertEqual(normalize_tags(["b", "a", "c"]), ("b", "a", "c"))


class AssemblePositivePromptTest(unittest.TestCase):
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

    def test_same_input_gives_same_output(self):
        categories = {"character": ["1girl", "blue hair"], "style": ["oil painting"]}
        first = assemble_positive_prompt(categories)
        second = assemble_positive_prompt(dict(reversed(list(categories.items()))))
        self.assertEqual(first, second)

    def test_removes_duplicates_across_categories(self):
        text = assemble_positive_prompt(
            {"quality": ["best quality"], "style": ["Best Quality", "anime"]}
        )
        self.assertEqual(text, "best quality, anime")

    def test_empty_input_gives_empty_string(self):
        self.assertEqual(assemble_positive_prompt({}), "")

    def test_unknown_category_raises(self):
        with self.assertRaises(ValueError):
            assemble_positive_prompt({"background": ["forest"]})


class BuildStructuredPromptTest(unittest.TestCase):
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

    def test_missing_categories_become_empty(self):
        result = build_structured_prompt({"character": ["1girl"]})
        self.assertEqual(result.positive_prompt, "1girl")
        self.assertEqual(result.negative_prompt, "")
        self.assertEqual(result.style, ())

    def test_unknown_category_raises(self):
        with self.assertRaises(ValueError):
            build_structured_prompt({"camera": ["35mm"]})


class StructuredPromptContractTest(unittest.TestCase):
    def test_rejects_non_string_text(self):
        with self.assertRaises(ValueError):
            StructuredPrompt(positive_prompt=None, negative_prompt="")

    def test_rejects_non_tuple_tags(self):
        with self.assertRaises(ValueError):
            StructuredPrompt(positive_prompt="a", negative_prompt="", style=["anime"])

    def test_rejects_non_string_tag(self):
        with self.assertRaises(ValueError):
            StructuredPrompt(positive_prompt="a", negative_prompt="", quality=(1,))


class ValidateStructuredOutputTest(unittest.TestCase):
    def test_valid_output_passes(self):
        result = validate_structured_output(_valid_output())
        self.assertTrue(result.is_valid)
        self.assertEqual(result.warnings, ())

    def test_non_mapping_is_rejected(self):
        self.assertFalse(validate_structured_output("not json object").is_valid)
        self.assertFalse(validate_structured_output(["a"]).is_valid)

    def test_missing_required_keys_are_reported(self):
        data = _valid_output()
        del data["positive_prompt"]
        del data["style"]
        result = validate_structured_output(data)
        self.assertFalse(result.is_valid)
        self.assertIn("positive_promptがありません", result.errors)
        self.assertIn("styleがありません", result.errors)

    def test_empty_positive_prompt_is_rejected(self):
        data = _valid_output()
        data["positive_prompt"] = "   "
        self.assertFalse(validate_structured_output(data).is_valid)

    def test_wrong_types_are_rejected(self):
        data = _valid_output()
        data["negative_prompt"] = None
        data["character"] = "1girl"
        data["quality"] = ["ok", 3]
        result = validate_structured_output(data)
        self.assertEqual(len(result.errors), 3)

    def test_too_many_tags_is_rejected(self):
        data = _valid_output()
        data["style"] = [f"tag{i}" for i in range(MAX_TAGS_PER_CATEGORY + 1)]
        self.assertFalse(validate_structured_output(data).is_valid)

    def test_too_long_tag_is_rejected(self):
        data = _valid_output()
        data["composition"] = ["x" * (MAX_TAG_LENGTH + 1)]
        self.assertFalse(validate_structured_output(data).is_valid)

    def test_unknown_key_is_warning_only(self):
        data = _valid_output()
        data["extra"] = "value"
        result = validate_structured_output(data)
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.warnings), 1)


class StructuredPromptFromOutputTest(unittest.TestCase):
    def test_converts_valid_output(self):
        data = _valid_output()
        data["character"] = [" 1girl ", "1girl", "blue hair"]
        result = structured_prompt_from_output(data)
        self.assertEqual(result.character, ("1girl", "blue hair"))
        self.assertEqual(result.positive_prompt, "masterpiece, 1girl, city, cowboy shot")
        self.assertEqual(result.negative_prompt, "lowres")

    def test_invalid_output_raises_with_reason(self):
        with self.assertRaises(ValueError) as ctx:
            structured_prompt_from_output({"positive_prompt": "a"})
        self.assertIn("negative_promptがありません", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
