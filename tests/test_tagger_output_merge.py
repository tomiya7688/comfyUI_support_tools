"""Tests for merging multi-tagger outputs with pure merge rules."""

import unittest

from comfyui_support_tools.shared.contracts.inspector_contracts import ScoredLabel
from comfyui_support_tools.shared.tagger_output_merge import (
    STRATEGY_MAX,
    STRATEGY_MEAN,
    canonical_tag_name,
    merge_tagger_outputs,
)


# {
#   責務: [_pairs: (タグ名, 信頼度)の組の列をScoredLabelのtupleにする]
#   処理: [各組をScoredLabelへ写像し、入力と同じ順序で返す]
#   引数: [pairs: (タグ名, 信頼度)の組の列]
#   戻り値: [tuple[ScoredLabel, ...]: タガー1件分の出力]
# }
def _pairs(pairs: list[tuple[str, float]]) -> tuple[ScoredLabel, ...]:
    return tuple(ScoredLabel(name, score) for name, score in pairs)


# {
#   責務: [_as_pairs: 統合結果を(タグ名, 信頼度)の組の列へ戻す]
#   処理: [各ScoredLabelのnameとscoreを順序を保って取り出す]
#   引数: [labels: 統合結果のScoredLabel列]
#   戻り値: [list[tuple[str, float]]: (タグ名, 信頼度)の組の列]
# }
def _as_pairs(labels: tuple[ScoredLabel, ...]) -> list[tuple[str, float]]:
    return [(label.name, round(label.score, 9)) for label in labels]


# {
#   責務: [MergeTaggerOutputsTest: merge_tagger_outputsの統合規則と検証を単体で確認する]
#   処理: [
#     1: 同義タグの正規化と重複除去を確認する
#     2: 最大・平均の信頼度統合を確認する
#     3: 閾値フィルタの境界を確認する
#     4: 並び順と入力順序への非依存を確認する
#     5: 不正な入力の拒否を確認する
#   ]
#   フィールド: []
#   戻り値: []
#   エラー: [AssertionError: 統合規則が期待と異なる場合]
# }
class MergeTaggerOutputsTest(unittest.TestCase):
    # {
    #   責務: [test_canonical_tag_name_unifies_case_and_spaces: 大文字小文字と空白の違いを同義として正規化することを確認する]
    #   処理: [同義とみなす表記を正規形へ変換し、結果が一致することを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: 正規形が期待と異なる場合]
    # }
    def test_canonical_tag_name_unifies_case_and_spaces(self) -> None:
        self.assertEqual(canonical_tag_name(" Blue Hair "), "blue_hair")
        self.assertEqual(canonical_tag_name("blue_hair"), "blue_hair")
        self.assertEqual(canonical_tag_name("1Girl"), "1girl")

    # {
    #   責務: [test_canonical_tag_name_rejects_invalid: 空・非文字列・制御文字を含むタグ名を拒否することを確認する]
    #   処理: [不正な値を1件ずつ渡し、いずれもValueErrorになることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: タグ名が不正な場合]
    # }
    def test_canonical_tag_name_rejects_invalid(self) -> None:
        for bad in ("", "   ", 3, "tag\nname"):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    canonical_tag_name(bad)

    # {
    #   責務: [test_duplicate_within_one_tagger_counts_once: 1タガー内の同義タグを1票にまとめることを確認する]
    #   処理: [同じタグを2回含む出力を統合し、最大値の1件だけになることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: 重複が残る、または信頼度が期待と異なる場合]
    # }
    def test_duplicate_within_one_tagger_counts_once(self) -> None:
        output = _pairs([("smile", 0.4), ("Smile", 0.9)])
        result = merge_tagger_outputs([output], strategy=STRATEGY_MEAN)
        self.assertEqual(_as_pairs(result), [("smile", 0.9)])

    # {
    #   責務: [test_max_strategy_across_taggers: 複数タガーの同じタグを最大信頼度で統合することを確認する]
    #   処理: [2タガーが同じタグを報告する入力を最大方式で統合し、高い方の値になることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: 統合結果が最大値と異なる場合]
    # }
    def test_max_strategy_across_taggers(self) -> None:
        first = _pairs([("1girl", 0.9)])
        second = _pairs([("1girl", 0.7)])
        result = merge_tagger_outputs([first, second], strategy=STRATEGY_MAX)
        self.assertEqual(_as_pairs(result), [("1girl", 0.9)])

    # {
    #   責務: [test_mean_strategy_averages_reporting_taggers: 平均方式が同じタグを報告したタガーだけで平均することを確認する]
    #   処理: [両方が報告するタグは平均し、一方だけが報告するタグはその値をそのまま残す]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: 平均の値が期待と異なる場合]
    # }
    def test_mean_strategy_averages_reporting_taggers(self) -> None:
        first = _pairs([("1girl", 0.9), ("solo", 0.6)])
        second = _pairs([("1girl", 0.5)])
        result = merge_tagger_outputs([first, second], strategy=STRATEGY_MEAN)
        self.assertEqual(_as_pairs(result), [("1girl", 0.7), ("solo", 0.6)])

    # {
    #   責務: [test_synonyms_merge_into_representative: 同義語表で別名を代表名へ寄せて統合することを確認する]
    #   処理: [別名と代表名の両方を含む出力を同義語表付きで統合し、1件に統合されることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: 代表名への統合が行われない場合]
    # }
    def test_synonyms_merge_into_representative(self) -> None:
        first = _pairs([("blonde", 0.8)])
        second = _pairs([("blonde_hair", 0.6)])
        result = merge_tagger_outputs(
            [first, second], strategy=STRATEGY_MAX, synonyms={"blonde": "blonde_hair"}
        )
        self.assertEqual(_as_pairs(result), [("blonde_hair", 0.8)])

    # {
    #   責務: [test_threshold_boundary_is_inclusive: 閾値未満を除き閾値ちょうどは残すことを確認する]
    #   処理: [閾値0.5で0.4・0.5・0.6のタグを統合し、0.4だけ除かれることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: 閾値の境界判定が期待と異なる場合]
    # }
    def test_threshold_boundary_is_inclusive(self) -> None:
        output = _pairs([("low", 0.4), ("edge", 0.5), ("high", 0.6)])
        result = merge_tagger_outputs([output], threshold=0.5)
        self.assertEqual(_as_pairs(result), [("high", 0.6), ("edge", 0.5)])

    # {
    #   責務: [test_order_is_score_descending_then_name: 信頼度の降順で並べ、同順位はタグ名の昇順にすることを確認する]
    #   処理: [同じ信頼度のタグを含む出力を統合し、決定的な順序になることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: 並び順が期待と異なる場合]
    # }
    def test_order_is_score_descending_then_name(self) -> None:
        output = _pairs([("solo", 0.5), ("smile", 0.9), ("1girl", 0.5)])
        result = merge_tagger_outputs([output])
        self.assertEqual(
            _as_pairs(result), [("smile", 0.9), ("1girl", 0.5), ("solo", 0.5)]
        )

    # {
    #   責務: [test_result_independent_of_tagger_order: タガーの並び順を変えても統合結果が同じになることを確認する]
    #   処理: [同じ出力を逆順に渡して統合し、平均方式を含めて結果が一致することを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: 入力順序で結果が変わる場合]
    # }
    def test_result_independent_of_tagger_order(self) -> None:
        outputs = [
            _pairs([("a", 0.1), ("b", 0.7)]),
            _pairs([("a", 0.2), ("c", 0.3)]),
            _pairs([("a", 0.3)]),
        ]
        for method in (STRATEGY_MAX, STRATEGY_MEAN):
            with self.subTest(strategy=method):
                forward = merge_tagger_outputs(outputs, strategy=method)
                backward = merge_tagger_outputs(list(reversed(outputs)), strategy=method)
                self.assertEqual(forward, backward)

    # {
    #   責務: [test_empty_input_returns_empty_tuple: 入力が空のとき空のtupleを返すことを確認する]
    #   処理: [タガー出力なしと空の出力だけを渡し、いずれも空のtupleになることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [AssertionError: 空入力の結果が空でない場合]
    # }
    def test_empty_input_returns_empty_tuple(self) -> None:
        self.assertEqual(merge_tagger_outputs([]), ())
        self.assertEqual(merge_tagger_outputs([()]), ())

    # {
    #   責務: [test_rejects_invalid_arguments: 不正な閾値・統合方式・同義語表・信頼度・出力型を拒否することを確認する]
    #   処理: [不正な引数を1件ずつ渡し、いずれもValueErrorになることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 引数が不正な場合]
    # }
    def test_rejects_invalid_arguments(self) -> None:
        valid = _pairs([("a", 0.5)])
        cases = [
            {"threshold": float("nan")},
            {"threshold": float("inf")},
            {"threshold": -0.01},
            {"threshold": 1.01},
            {"threshold": True},
            {"threshold": "0.5"},
            {"strategy": "median"},
            {"synonyms": ["blonde"]},
            {"synonyms": {"Foo": "a", "foo": "b"}},
        ]
        for kwargs in cases:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    merge_tagger_outputs([valid], **kwargs)

    # {
    #   責務: [test_rejects_invalid_labels: 信頼度が範囲外・非数・真偽値のラベルと文字列の出力を拒否することを確認する]
    #   処理: [不正なScoredLabelや文字列の出力を1件ずつ渡し、いずれもValueErrorになることを確かめる]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 出力が不正な場合]
    # }
    def test_rejects_invalid_labels(self) -> None:
        bad_outputs = [
            _pairs([("a", float("nan"))]),
            _pairs([("a", 1.5)]),
            _pairs([("a", -0.1)]),
            _pairs([("a", True)]),
            _pairs([("", 0.5)]),
            "a,b",
        ]
        for output in bad_outputs:
            with self.subTest(output=output):
                with self.assertRaises(ValueError):
                    merge_tagger_outputs([output])


if __name__ == "__main__":
    unittest.main()
