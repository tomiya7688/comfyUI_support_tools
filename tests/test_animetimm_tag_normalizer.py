from __future__ import annotations

import unittest

from comfyui_support_tools.shared.animetimm_tag_normalizer import (
    CATEGORY_CHARACTER,
    CATEGORY_GENERAL,
    CATEGORY_RATING,
    MAX_LABEL_CHARS,
    MAX_LABELS_PER_CATEGORY,
    ScoredTag,
    TagThresholds,
    normalize_label,
    normalize_tagger_output,
    select_labels,
)


# {
#   責務: [AnimeTimmTagNormalizerTest: AnimeTimm系正規化ロジックの単体テストを束ねる]
#   フィールド: []
#   引数: []
#   戻り値: []
# }
class AnimeTimmTagNormalizerTest(unittest.TestCase):
    # {
    #   責務: [test_normalize_label_replaces_underscore_collapses_space_and_lowercases: アンダースコア置換・空白集約・小文字化を確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_label_replaces_underscore_collapses_space_and_lowercases(self) -> None:
        self.assertEqual(normalize_label("  Blue_Sky\t  Cloud "), "blue sky cloud")

    # {
    #   責務: [test_normalize_label_rejects_empty_control_and_non_string: 空・制御文字・非文字列のラベルを拒否することを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_label_rejects_empty_control_and_non_string(self) -> None:
        for raw in ("", "   ", "_", "a\x00b", "a\x7fb", 1, None):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    normalize_label(raw)

    # {
    #   責務: [test_normalize_label_rejects_too_long_label: 上限超えのラベルを拒否することを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_label_rejects_too_long_label(self) -> None:
        with self.assertRaises(ValueError):
            normalize_label("a" * (MAX_LABEL_CHARS + 1))

    # {
    #   責務: [test_select_labels_applies_threshold_inclusively: 閾値ちょうどのラベルを採用することを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_select_labels_applies_threshold_inclusively(self) -> None:
        tags = select_labels(
            [("1girl", 0.35), ("sky", 0.34), ("tree", 0.9)], CATEGORY_GENERAL, 0.35
        )
        self.assertEqual([tag.name for tag in tags], ["tree", "1girl"])

    # {
    #   責務: [test_select_labels_dedupes_by_normalized_name_keeping_highest_score: 正規化後の重複で高い信頼度を残すことを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_select_labels_dedupes_by_normalized_name_keeping_highest_score(self) -> None:
        tags = select_labels(
            [("Blue_Sky", 0.4), ("blue sky", 0.8), ("BLUE SKY", 0.6)],
            CATEGORY_GENERAL,
            0.0,
        )
        self.assertEqual(tags, (ScoredTag(CATEGORY_GENERAL, "blue sky", 0.8),))

    # {
    #   責務: [test_select_labels_orders_by_score_desc_then_name_asc: 信頼度の降順・同点は名前の昇順になることを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_select_labels_orders_by_score_desc_then_name_asc(self) -> None:
        tags = select_labels(
            [("beta", 0.5), ("alpha", 0.5), ("gamma", 0.9)],
            CATEGORY_GENERAL,
            0.0,
        )
        self.assertEqual([tag.name for tag in tags], ["gamma", "alpha", "beta"])

    # {
    #   責務: [test_select_labels_is_deterministic_regardless_of_input_order: 入力順に依らず同じ結果になることを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_select_labels_is_deterministic_regardless_of_input_order(self) -> None:
        first = [("b", 0.5), ("a", 0.5), ("c", 0.7)]
        second = list(reversed(first))
        self.assertEqual(
            select_labels(first, CATEGORY_CHARACTER, 0.0),
            select_labels(second, CATEGORY_CHARACTER, 0.0),
        )

    # {
    #   責務: [test_select_labels_rejects_invalid_scores_and_entries: 不正な信頼度と要素の形を拒否することを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_select_labels_rejects_invalid_scores_and_entries(self) -> None:
        invalid_entries = [
            [("a", True)],
            [("a", float("nan"))],
            [("a", float("inf"))],
            [("a", -0.1)],
            [("a", 1.1)],
            [("a", "0.5")],
            [("a",)],
            ["a"],
        ]
        for entries in invalid_entries:
            with self.subTest(entries=entries):
                with self.assertRaises(ValueError):
                    select_labels(entries, CATEGORY_GENERAL, 0.0)

    # {
    #   責務: [test_select_labels_rejects_unknown_category_and_invalid_threshold: 未知のカテゴリと不正な閾値を拒否することを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_select_labels_rejects_unknown_category_and_invalid_threshold(self) -> None:
        with self.assertRaises(ValueError):
            select_labels([("a", 0.5)], "unknown", 0.0)
        with self.assertRaises(ValueError):
            select_labels([("a", 0.5)], CATEGORY_GENERAL, 1.5)

    # {
    #   責務: [test_select_labels_rejects_too_many_labels: 件数上限超過を拒否することを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_select_labels_rejects_too_many_labels(self) -> None:
        entries = [(f"tag{index}", 0.5) for index in range(MAX_LABELS_PER_CATEGORY + 1)]
        with self.assertRaises(ValueError):
            select_labels(entries, CATEGORY_GENERAL, 0.0)

    # {
    #   責務: [test_scored_tag_rejects_unnormalized_name_and_unknown_category: 未正規化の名前と未知のカテゴリを拒否することを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_scored_tag_rejects_unnormalized_name_and_unknown_category(self) -> None:
        with self.assertRaises(ValueError):
            ScoredTag(CATEGORY_GENERAL, "Blue_Sky", 0.5)
        with self.assertRaises(ValueError):
            ScoredTag("unknown", "sky", 0.5)

    # {
    #   責務: [test_tag_thresholds_default_and_validation: 閾値の既定値と範囲検証を確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_tag_thresholds_default_and_validation(self) -> None:
        defaults = TagThresholds()
        self.assertEqual((defaults.general, defaults.character, defaults.rating), (0.35, 0.85, 0.0))
        with self.assertRaises(ValueError):
            TagThresholds(general=float("nan"))
        with self.assertRaises(ValueError):
            TagThresholds(character=-0.1)

    # {
    #   責務: [test_normalize_tagger_output_orders_categories_and_applies_per_category_thresholds: カテゴリ順とカテゴリ別閾値の適用を確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_tagger_output_orders_categories_and_applies_per_category_thresholds(
        self,
    ) -> None:
        tags = normalize_tagger_output(
            {
                CATEGORY_RATING: [("safe", 0.99), ("explicit", 0.01)],
                CATEGORY_CHARACTER: [("sample_character", 0.9), ("weak", 0.5)],
                CATEGORY_GENERAL: [("blue_sky", 0.4), ("1girl", 0.95)],
            },
            TagThresholds(general=0.35, character=0.85, rating=0.05),
        )
        self.assertEqual(
            [(tag.category, tag.name) for tag in tags],
            [
                (CATEGORY_GENERAL, "1girl"),
                (CATEGORY_GENERAL, "blue sky"),
                (CATEGORY_CHARACTER, "sample character"),
                (CATEGORY_RATING, "safe"),
            ],
        )

    # {
    #   責務: [test_normalize_tagger_output_uses_default_thresholds_when_omitted: 閾値省略時に既定値が使われることを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_tagger_output_uses_default_thresholds_when_omitted(self) -> None:
        tags = normalize_tagger_output(
            {CATEGORY_GENERAL: [("low", 0.2), ("high", 0.5)], CATEGORY_CHARACTER: [("hero", 0.8)]}
        )
        self.assertEqual([tag.name for tag in tags], ["high"])

    # {
    #   責務: [test_normalize_tagger_output_accepts_missing_categories_and_empty_input: 欠けたカテゴリと空入力を受け付けることを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_tagger_output_accepts_missing_categories_and_empty_input(self) -> None:
        self.assertEqual(normalize_tagger_output({}), ())
        self.assertEqual(normalize_tagger_output({CATEGORY_RATING: []}), ())

    # {
    #   責務: [test_normalize_tagger_output_rejects_unknown_category: 未知のカテゴリを拒否することを確認する]
    #   処理: [ 1: 対象の関数を呼び、期待値と比較する ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_tagger_output_rejects_unknown_category(self) -> None:
        with self.assertRaises(ValueError):
            normalize_tagger_output({"artist": [("someone", 0.9)]})


if __name__ == "__main__":
    unittest.main()
