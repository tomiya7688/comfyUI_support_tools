"""Tests for the deterministic LoRA recommended prompt append (Issue #240, phase 1)."""

import dataclasses
import unittest

from src.comfyui_support_tools.shared.lora_recommended_prompt import (
    LoraRecommendedPrompt,
    PromptAppendResult,
    append_recommended_prompt,
    normalize_tag,
)


# {
# 責務: [ _recommendation: テスト用にLoRA推奨データを作る ]
# 処理: [ 1: トリガー語をtupleにする, 2: LoraRecommendedPromptを作る ]
# 引数: [ *words: 推奨トリガー語 ]
# 戻り値: [ LoraRecommendedPrompt: テスト用の推奨データ ]
# }
def _recommendation(*words: str) -> LoraRecommendedPrompt:
    return LoraRecommendedPrompt(lora_name="test_lora", trigger_words=tuple(words))


# {
# 責務: [ NormalizeTagTest: normalize_tagの表記ゆれ吸収を検証する ]
# フィールド: [ なし ]
# }
class NormalizeTagTest(unittest.TestCase):
    # {
    # 責務: [ test_underscore_space_and_case_are_unified: アンダースコア・空白・大小文字の違いを同一視することを検証する ]
    # 処理: [ 1: 表記ゆれのタグを正規化する, 2: 同じキーになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_underscore_space_and_case_are_unified(self) -> None:
        self.assertEqual(normalize_tag("Red_Hair"), normalize_tag("red hair"))

    # {
    # 責務: [ test_weight_and_wrap_are_removed: 重み記法と囲み記号を除いて同一視することを検証する ]
    # 処理: [ 1: 重み付きタグを正規化する, 2: 素のタグと同じキーになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_weight_and_wrap_are_removed(self) -> None:
        self.assertEqual(normalize_tag("(sakura:1.2)"), "sakura")
        self.assertEqual(normalize_tag("[ sakura ]"), "sakura")

    # {
    # 責務: [ test_empty_tag_becomes_empty_key: 空のタグが空キーになることを検証する ]
    # 処理: [ 1: 空白のみのタグを正規化する, 2: 空文字になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_tag_becomes_empty_key(self) -> None:
        self.assertEqual(normalize_tag("   "), "")


# {
# 責務: [ AppendRecommendedPromptTest: append_recommended_promptの追記・重複回避・決定性を検証する ]
# フィールド: [ なし ]
# }
class AppendRecommendedPromptTest(unittest.TestCase):
    # {
    # 責務: [ test_existing_tag_is_not_duplicated: 既存タグと同じ推奨語を追加しないことを検証する ]
    # 処理: [ 1: 既存タグと一部重複する推奨語で追記する, 2: 重複語が除かれ新規語だけ追加されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_existing_tag_is_not_duplicated(self) -> None:
        result = append_recommended_prompt(
            "1girl, Red_Hair", _recommendation("red hair", "blue eyes")
        )
        self.assertEqual(result.added_terms, ("blue eyes",))
        self.assertEqual(result.prompt, "1girl, Red_Hair, blue eyes")

    # {
    # 責務: [ test_weighted_existing_tag_counts_as_duplicate: 重み付きの既存タグを重複として扱うことを検証する ]
    # 処理: [ 1: 重み付きの既存タグと同じ語で追記する, 2: 追加されないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_weighted_existing_tag_counts_as_duplicate(self) -> None:
        result = append_recommended_prompt("(sakura:1.2), 1girl", _recommendation("sakura"))
        self.assertEqual(result.added_terms, ())
        self.assertEqual(result.prompt, "(sakura:1.2), 1girl")

    # {
    # 責務: [ test_duplicate_inside_recommendation_is_added_once: 推奨語の中の重複が1回だけ追加されることを検証する ]
    # 処理: [ 1: 大小文字だけが違う同じ語を含む推奨で追記する, 2: 最初の1件だけ追加されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_inside_recommendation_is_added_once(self) -> None:
        result = append_recommended_prompt("", _recommendation("Foo", "foo", "bar"))
        self.assertEqual(result.added_terms, ("Foo", "bar"))
        self.assertEqual(result.prompt, "Foo, bar")

    # {
    # 責務: [ test_empty_recommendation_returns_prompt_unchanged: 推奨トリガー語が空なら入力を変えないことを検証する ]
    # 処理: [ 1: 空の推奨で追記する, 2: プロンプトが同一文字列のまま返ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_recommendation_returns_prompt_unchanged(self) -> None:
        result = append_recommended_prompt("1girl,  ", _recommendation())
        self.assertEqual(result.prompt, "1girl,  ")
        self.assertEqual(result.added_terms, ())

    # {
    # 責務: [ test_blank_trigger_words_are_ignored: 空白だけの推奨語を無視することを検証する ]
    # 処理: [ 1: 空文字と空白のみの語で追記する, 2: 追加も変更も起きないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_blank_trigger_words_are_ignored(self) -> None:
        result = append_recommended_prompt("1girl", _recommendation("", "   "))
        self.assertEqual(result.prompt, "1girl")
        self.assertEqual(result.added_terms, ())

    # {
    # 責務: [ test_append_to_empty_prompt: 空の既存プロンプトに区切りなしで追加されることを検証する ]
    # 処理: [ 1: 空のプロンプトへ2語を追記する, 2: カンマ区切りの先頭に区切りが付かないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_append_to_empty_prompt(self) -> None:
        result = append_recommended_prompt("", _recommendation("alpha", "beta"))
        self.assertEqual(result.prompt, "alpha, beta")
        self.assertEqual(result.added_terms, ("alpha", "beta"))

    # {
    # 責務: [ test_trailing_separator_is_normalized: 既存末尾の区切りを整えて追記することを検証する ]
    # 処理: [ 1: 末尾にカンマと空白がある既存プロンプトへ追記する, 2: 区切りが重複しないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_trailing_separator_is_normalized(self) -> None:
        result = append_recommended_prompt("1girl,, ", _recommendation("alpha"))
        self.assertEqual(result.prompt, "1girl, alpha")

    # {
    # 責務: [ test_same_input_gives_same_result: 同じ入力から同じ結果が得られることを検証する ]
    # 処理: [ 1: 同じ入力で2回追記する, 2: 結果が等しいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_result(self) -> None:
        recommendation = _recommendation("alpha", "beta", "alpha")
        first = append_recommended_prompt("1girl, beta", recommendation)
        second = append_recommended_prompt("1girl, beta", recommendation)
        self.assertEqual(first, second)
        self.assertIsInstance(first, PromptAppendResult)

    # {
    # 責務: [ test_comma_in_trigger_word_is_rejected: カンマを含むトリガー語を拒否することを検証する ]
    # 処理: [ 1: カンマ入りの推奨語で追記する, 2: ValueErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # エラー: [ AssertionError: 例外が発生しない場合 ]
    # }
    def test_comma_in_trigger_word_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            append_recommended_prompt("1girl", _recommendation("a, b"))

    # {
    # 責務: [ test_invalid_types_are_rejected: 型が不正な引数を拒否することを検証する ]
    # 処理: [ 1: 既存プロンプトに非文字列を渡す, 2: 推奨語に非文字列を渡す, 3: TypeErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # エラー: [ AssertionError: 例外が発生しない場合 ]
    # }
    def test_invalid_types_are_rejected(self) -> None:
        with self.assertRaises(TypeError):
            append_recommended_prompt(None, _recommendation("a"))  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            append_recommended_prompt("1girl", _recommendation(1))  # type: ignore[arg-type]


# {
# 責務: [ LoraRecommendedPromptDataTest: 推奨データ型が不変であることを検証する ]
# フィールド: [ なし ]
# }
class LoraRecommendedPromptDataTest(unittest.TestCase):
    # {
    # 責務: [ test_recommendation_is_frozen: 推奨データへの代入が禁止されていることを検証する ]
    # 処理: [ 1: 推奨データの属性へ代入する, 2: FrozenInstanceErrorになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # エラー: [ AssertionError: 代入が成功した場合 ]
    # }
    def test_recommendation_is_frozen(self) -> None:
        recommendation = _recommendation("alpha")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            recommendation.lora_name = "other"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
