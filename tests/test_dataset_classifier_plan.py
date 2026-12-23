from __future__ import annotations

import unittest

from comfyui_support_tools.shared.dataset_classifier_plan import (
    CLASSIFIER_AXES,
    PlanEntry,
    build_classification_plan,
    build_composite_key,
    validate_axis_combination,
)


# {
#   責務: [
#     DatasetClassifierPlanTests: 分類計画の複合キー・軸検証・決定性を検証する
#   ]
#   フィールド: []
#   処理: [
#     1: 単一軸と複合軸のキー生成を確認する
#     2: 未知・重複・空の軸指定の拒否を確認する
#     3: 計画の順序と同一入力での同一出力を確認する
#   ]
# }
class DatasetClassifierPlanTests(unittest.TestCase):
    # {
    # 責務: [ test_single_axis_key_uses_axis_and_label: 単一軸のキーが「軸=ラベル」になることを確認する ]
    # 処理: [ 1: characterのみでキーを作る, 2: 期待値と比較する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_single_axis_key_uses_axis_and_label(self):
        key = build_composite_key({"character": "alice", "style": "ink"}, ("character",))

        self.assertEqual(key, "character=alice")

    # {
    # 責務: [ test_composite_key_joins_axes_in_canonical_order: 複合キーが指定順に依らず正規順序になることを確認する ]
    # 処理: [ 1: 逆順指定でキーを作る, 2: 正順指定でキーを作る, 3: 両方が同じ期待値になることを比較する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_composite_key_joins_axes_in_canonical_order(self):
        labels = {"character": "alice", "style": "ink", "background": "forest"}

        # 指定順に関係なく正規順序（character, background, style の順）で連結される
        self.assertEqual(
            build_composite_key(labels, ("style", "character")),
            "character=alice+style=ink",
        )
        self.assertEqual(
            build_composite_key(labels, ("character", "style")),
            "character=alice+style=ink",
        )

    # {
    # 責務: [ test_composite_key_ignores_extra_labels_and_strips_whitespace: 余分なラベルの無視と前後空白の除去を確認する ]
    # 処理: [ 1: 余分な軸と空白付きラベルを含む入力を作る, 2: 指定軸のみのキーを比較する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_composite_key_ignores_extra_labels_and_strips_whitespace(self):
        labels = {"character": "  alice ", "situation": "rain"}

        self.assertEqual(build_composite_key(labels, ("character",)), "character=alice")

    # {
    # 責務: [ test_unknown_axis_is_rejected: 未知の軸名が拒否されることを確認する ]
    # 処理: [ 1: 未知の軸を含む組み合わせを検証する, 2: ValueErrorを期待する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_unknown_axis_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown classifier axis"):
            validate_axis_combination(("character", "mood"))

    # {
    # 責務: [ test_duplicate_axis_is_rejected: 重複した軸が拒否されることを確認する ]
    # 処理: [ 1: 同じ軸を2回含む組み合わせを検証する, 2: ValueErrorを期待する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_duplicate_axis_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate classifier axis"):
            validate_axis_combination(("style", "style"))

    # {
    # 責務: [ test_empty_axis_combination_is_rejected: 空の軸指定が拒否されることを確認する ]
    # 処理: [ 1: 空の組み合わせを検証する, 2: ValueErrorを期待する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_empty_axis_combination_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            validate_axis_combination(())

    # {
    # 責務: [ test_missing_or_blank_label_is_rejected: 欠落した軸・空白のみのラベルが拒否されることを確認する ]
    # 処理: [ 1: 必要な軸のラベルが無い入力を試す, 2: 空白のみのラベルを試す, 3: それぞれValueErrorを期待する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_missing_or_blank_label_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing label"):
            build_composite_key({"character": "alice"}, ("character", "style"))
        with self.assertRaisesRegex(ValueError, "empty label"):
            build_composite_key({"character": "   "}, ("character",))

    # {
    # 責務: [ test_label_with_key_separator_is_rejected: 区切り記号を含むラベルが拒否されることを確認する ]
    # 処理: [ 1: 「+」を含むラベルを試す, 2: 「=」を含むラベルを試す, 3: それぞれValueErrorを期待する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_label_with_key_separator_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "reserved key character"):
            build_composite_key({"character": "alice+bob"}, ("character",))
        with self.assertRaisesRegex(ValueError, "reserved key character"):
            build_composite_key({"style": "a=b"}, ("style",))

    # {
    # 責務: [ test_plan_is_sorted_by_path_string: 計画がパスの文字列比較順に並ぶことを確認する ]
    # 処理: [ 1: 順不同の入力を作る, 2: 計画を作る, 3: 文字列比較順の期待値と比較する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_plan_is_sorted_by_path_string(self):
        image_labels = [
            ("dataset/b.png", {"character": "bob"}),
            ("dataset/a.png", {"character": "alice"}),
            ("dataset/10.png", {"character": "carol"}),
        ]

        plan = build_classification_plan(image_labels, ("character",))

        # 文字列比較なので "1" < "a" < "b" の順になる
        self.assertEqual(
            plan,
            (
                PlanEntry("dataset/10.png", "character=carol"),
                PlanEntry("dataset/a.png", "character=alice"),
                PlanEntry("dataset/b.png", "character=bob"),
            ),
        )

    # {
    # 責務: [ test_plan_with_composite_axes: 複合軸の計画が正規順序のキーを持つことを確認する ]
    # 処理: [ 1: 2軸のラベルを持つ1枚を用意する, 2: 逆順指定で計画を作る, 3: 期待のPlanEntryと比較する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_plan_with_composite_axes(self):
        image_labels = [
            ("x.png", {"character": "alice", "style": "ink"}),
        ]

        plan = build_classification_plan(image_labels, ("style", "character"))

        self.assertEqual(plan, (PlanEntry("x.png", "character=alice+style=ink"),))

    # {
    # 責務: [ test_same_input_gives_same_output: 同一入力から同一の計画が得られることを確認する ]
    # 処理: [ 1: 同じ入力で2回計画を作る, 2: 2つの結果を比較する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_same_input_gives_same_output(self):
        image_labels = [
            ("b.png", {"character": "bob", "style": "ink"}),
            ("a.png", {"character": "alice", "style": "flat"}),
        ]

        first = build_classification_plan(image_labels, ("character", "style"))
        second = build_classification_plan(list(image_labels), ("character", "style"))

        self.assertEqual(first, second)

    # {
    # 責務: [ test_input_order_does_not_change_plan_order: 入力順が変わっても計画の順序が変わらないことを確認する ]
    # 処理: [ 1: 正順と逆順の入力を作る, 2: それぞれで計画を作る, 3: 結果を比較する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_input_order_does_not_change_plan_order(self):
        forward = [
            ("a.png", {"character": "alice"}),
            ("b.png", {"character": "bob"}),
        ]
        reverse = list(reversed(forward))

        self.assertEqual(
            build_classification_plan(forward, ("character",)),
            build_classification_plan(reverse, ("character",)),
        )

    # {
    # 責務: [ test_duplicate_path_is_rejected: 同じパスの重複入力が拒否されることを確認する ]
    # 処理: [ 1: 同じパスを2回含む入力を作る, 2: 計画作成でValueErrorを期待する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_duplicate_path_is_rejected(self):
        image_labels = [
            ("a.png", {"character": "alice"}),
            ("a.png", {"character": "bob"}),
        ]

        with self.assertRaisesRegex(ValueError, "duplicate image path"):
            build_classification_plan(image_labels, ("character",))

    # {
    # 責務: [ test_axes_constant_matches_spec: 軸の定数が仕様どおりの4軸・順序であることを確認する ]
    # 処理: [ 1: CLASSIFIER_AXESを取得する, 2: 仕様の順序と比較する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_axes_constant_matches_spec(self):
        self.assertEqual(CLASSIFIER_AXES, ("character", "situation", "background", "style"))


if __name__ == "__main__":
    unittest.main()
