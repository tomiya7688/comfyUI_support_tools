from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.inspector_contracts import ScoredLabel
from comfyui_support_tools.shared.tagger_normalization import normalize_tag_scores, tag_names


# {
#   責務: [
#     TaggerNormalizationTest: タグ結果正規化の閾値、重複除去、並び順、検証を単体で確認する
#   ]
#   処理: [
#     1: 閾値境界と同名タグの扱いを確認する
#     2: 決定的な並び順と入力順非依存を確認する
#     3: 不正な閾値、タグ名、信頼度の拒否を確認する
#   ]
#   フィールド: []
# }
class TaggerNormalizationTest(unittest.TestCase):
    # {
    #   責務: [
    #     test_threshold_keeps_scores_at_or_above_limit: 閾値以上の候補だけが残ることを確認する
    #   ]
    #   処理: [
    #     1: 閾値0.5で3件の候補を正規化する
    #     2: 閾値以上の2件だけが残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_threshold_keeps_scores_at_or_above_limit(self) -> None:
        labels = normalize_tag_scores([("a", 0.9), ("b", 0.5), ("c", 0.49)], 0.5)
        self.assertEqual(tag_names(labels), ("a", "b"))

    # {
    #   責務: [
    #     test_duplicates_keep_highest_score: 同名タグが最も高い信頼度の1件に統合されることを確認する
    #   ]
    #   処理: [
    #     1: 同名タグを3件入力する
    #     2: 最高信頼度の1件だけが残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_duplicates_keep_highest_score(self) -> None:
        labels = normalize_tag_scores([("cat", 0.3), ("cat", 0.8), ("cat", 0.6)], 0.0)
        self.assertEqual(labels, (ScoredLabel("cat", 0.8),))

    # {
    #   責務: [
    #     test_order_is_score_descending_then_name_ascending: 並びが信頼度降順、同点は名前昇順になることを確認する
    #   ]
    #   処理: [
    #     1: 同点を含む4件を入力する
    #     2: 信頼度降順、同点は名前昇順の並びを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_order_is_score_descending_then_name_ascending(self) -> None:
        entries = [("z", 0.5), ("b", 0.7), ("a", 0.5), ("c", 0.9)]
        labels = normalize_tag_scores(entries, 0.0)
        self.assertEqual(tag_names(labels), ("c", "b", "a", "z"))

    # {
    #   責務: [
    #     test_output_is_independent_of_input_order: 入力順が変わっても結果が同一になることを確認する
    #   ]
    #   処理: [
    #     1: 同じ候補を順序反転して2回正規化する
    #     2: 2つの結果が一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_output_is_independent_of_input_order(self) -> None:
        forward = [("x", 0.4), ("y", 0.4), ("w", 0.8)]
        backward = list(reversed(forward))
        self.assertEqual(normalize_tag_scores(forward, 0.1), normalize_tag_scores(backward, 0.1))

    # {
    #   責務: [
    #     test_names_are_stripped_before_dedupe: 前後空白を除去してから重複除去されることを確認する
    #   ]
    #   処理: [
    #     1: 空白付きの同名タグと通常の同名タグを入力する
    #     2: 1件に統合され高い信頼度が残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_names_are_stripped_before_dedupe(self) -> None:
        labels = normalize_tag_scores([("  dog ", 0.2), ("dog", 0.7)], 0.0)
        self.assertEqual(labels, (ScoredLabel("dog", 0.7),))

    # {
    #   責務: [
    #     test_boundary_scores_zero_and_one_are_accepted: 信頼度0と1の境界値が受理されることを確認する
    #   ]
    #   処理: [
    #     1: 信頼度0と1の候補を閾値0で正規化する
    #     2: 両方が残り1が先頭になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_boundary_scores_zero_and_one_are_accepted(self) -> None:
        labels = normalize_tag_scores([("low", 0.0), ("high", 1.0)], 0.0)
        self.assertEqual(tag_names(labels), ("high", "low"))

    # {
    #   責務: [
    #     test_empty_input_returns_empty_tuple: 空入力で空タプルが返ることを確認する
    #   ]
    #   処理: [
    #     1: 空の候補列を正規化する
    #     2: 空タプルが返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_input_returns_empty_tuple(self) -> None:
        self.assertEqual(normalize_tag_scores([], 0.5), ())

    # {
    #   責務: [
    #     test_invalid_threshold_is_rejected: 不正な閾値がValueErrorになることを確認する
    #   ]
    #   処理: [
    #     1: 範囲外、NaN、無限大、bool、文字列、Noneの閾値を順に渡す
    #     2: いずれもValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_threshold_is_rejected(self) -> None:
        for threshold in (-0.1, 1.1, float("nan"), float("inf"), True, "0.5", None):
            with self.subTest(threshold=threshold):
                with self.assertRaises(ValueError):
                    normalize_tag_scores([("a", 0.5)], threshold)  # type: ignore[arg-type]

    # {
    #   責務: [
    #     test_invalid_tag_names_are_rejected: 不正なタグ名がValueErrorになることを確認する
    #   ]
    #   処理: [
    #     1: 空、空白のみ、非文字列、None、制御文字、257文字のタグ名を順に渡す
    #     2: いずれもValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_tag_names_are_rejected(self) -> None:
        for name in ("", "   ", 3, None, "bad\nname", "x" * 257):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    normalize_tag_scores([(name, 0.5)], 0.0)

    # {
    #   責務: [
    #     test_invalid_scores_are_rejected: 不正な信頼度がValueErrorになることを確認する
    #   ]
    #   処理: [
    #     1: 範囲外、NaN、無限大、bool、文字列、Noneの信頼度を順に渡す
    #     2: いずれもValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_scores_are_rejected(self) -> None:
        for score in (-0.01, 1.01, float("nan"), float("inf"), True, "0.5", None):
            with self.subTest(score=score):
                with self.assertRaises(ValueError):
                    normalize_tag_scores([("a", score)], 0.0)  # type: ignore[arg-type]

    # {
    #   責務: [
    #     test_integer_scores_are_accepted_as_floats: 整数の信頼度がfloatとして扱われることを確認する
    #   ]
    #   処理: [
    #     1: 整数の1と0を含む候補を正規化する
    #     2: floatの信頼度として返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_integer_scores_are_accepted_as_floats(self) -> None:
        labels = normalize_tag_scores([("one", 1), ("zero", 0)], 0.0)
        self.assertEqual(labels, (ScoredLabel("one", 1.0), ScoredLabel("zero", 0.0)))

    # {
    #   責務: [
    #     test_tag_names_preserves_order: tag_namesが入力の順序を保つことを確認する
    #   ]
    #   処理: [
    #     1: 2件のScoredLabelを用意する
    #     2: タグ名が入力順で取り出されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_tag_names_preserves_order(self) -> None:
        labels = (ScoredLabel("b", 0.9), ScoredLabel("a", 0.1))
        self.assertEqual(tag_names(labels), ("b", "a"))


if __name__ == "__main__":
    unittest.main()
