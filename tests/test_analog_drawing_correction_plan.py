"""紙に描いた絵の補正計画（補正項目と強さの列）を検証するテスト。"""

import math
import unittest

from comfyui_support_tools.shared.analog_drawing.correction_plan import (
    CORRECTION_ITEMS,
    INPUT_TYPES,
    CorrectionOptions,
    build_correction_plan,
)


# {
#   責務: [AnalogDrawingCorrectionPlanTests: 補正計画の決定性・入力種別別の既定・設定の反映・入力検証を検証する]
#   フィールド: []
#   処理: [
#     1: 同じ入力で同じ計画が返ることを確認する
#     2: 入力種別ごとに既定の補正項目が変わることを確認する
#     3: 設定で項目が除外されることを確認する
#     4: 不正な入力が ValueError になることを確認する
#   ]
# }
class AnalogDrawingCorrectionPlanTests(unittest.TestCase):
    # {
    #   責務: [test_same_input_gives_same_plan: 同じ入力から同じ計画が作られることを確認する]
    #   処理: [1: 同じ引数で2回作る, 2: 結果が等しいことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_gives_same_plan(self):
        first = build_correction_plan("book", 0.7)
        second = build_correction_plan("book", 0.7)
        self.assertEqual(first, second)
        self.assertEqual(first.to_dict(), second.to_dict())

    # {
    #   責務: [test_steps_follow_fixed_pipeline_order: 手順が固定の実行順で連番になることを確認する]
    #   処理: [1: auto の計画を作る, 2: 項目順と order の連番を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_steps_follow_fixed_pipeline_order(self):
        plan = build_correction_plan("auto", 1.0)
        items = [s.item for s in plan.steps]
        self.assertEqual(items, [i for i in CORRECTION_ITEMS if i in items])
        self.assertEqual([s.order for s in plan.steps], list(range(1, len(plan.steps) + 1)))

    # {
    #   責務: [test_paper_has_no_curvature_or_line_removal: 紙入力では湾曲補正と罫線除去が含まれないことを確認する]
    #   処理: [1: paper の計画を作る, 2: 該当項目が無いことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_paper_has_no_curvature_or_line_removal(self):
        items = [s.item for s in build_correction_plan("paper", 1.0).steps]
        self.assertNotIn("page_curvature", items)
        self.assertNotIn("notebook_line_removal", items)
        self.assertIn("rotation", items)
        self.assertIn("perspective", items)

    # {
    #   責務: [test_notebook_includes_line_removal: ノート入力で罫線除去が含まれることを確認する]
    #   処理: [1: notebook の計画を作る, 2: 罫線除去が強さ 1.0 で入ることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_notebook_includes_line_removal(self):
        steps = {s.item: s for s in build_correction_plan("notebook", 1.0).steps}
        self.assertIn("notebook_line_removal", steps)
        self.assertEqual(steps["notebook_line_removal"].strength, 1.0)
        self.assertNotIn("page_curvature", steps)

    # {
    #   責務: [test_book_and_manga_include_curvature: 本・漫画ページ入力で湾曲補正が入ることを確認する]
    #   処理: [1: book と manga_page の計画を作る, 2: 湾曲補正が含まれ罫線除去が無いことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_book_and_manga_include_curvature(self):
        for kind in ("book", "manga_page"):
            with self.subTest(kind=kind):
                items = [s.item for s in build_correction_plan(kind, 1.0).steps]
                self.assertIn("page_curvature", items)
                self.assertNotIn("notebook_line_removal", items)

    # {
    #   責務: [test_strength_scales_base_values: 全体の強さが基準強さへ掛け算で反映されることを確認する]
    #   処理: [1: paper の強さ 0.5 の計画を作る, 2: shadow_removal が 0.8 × 0.5 = 0.4 になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_strength_scales_base_values(self):
        steps = {s.item: s for s in build_correction_plan("paper", 0.5).steps}
        self.assertAlmostEqual(steps["shadow_removal"].strength, 0.4)
        self.assertAlmostEqual(steps["rotation"].strength, 0.5)

    # {
    #   責務: [test_zero_strength_gives_empty_plan: 強さ 0.0 では補正手順が空になることを確認する]
    #   処理: [1: 強さ 0.0 の計画を作る, 2: 手順が空であることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_zero_strength_gives_empty_plan(self):
        plan = build_correction_plan("notebook", 0.0)
        self.assertEqual(plan.steps, ())

    # {
    #   責務: [test_options_disable_items: 利用者の設定で湾曲・影・罫線を除外できることを確認する]
    #   処理: [
    #     1: 3つの設定をすべて OFF にした計画を作る
    #     2: 対象の3項目が含まれないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_options_disable_items(self):
        options = CorrectionOptions(
            page_curvature=False,
            shadow_removal=False,
            notebook_line_removal=False,
        )
        items = [s.item for s in build_correction_plan("auto", 1.0, options).steps]
        self.assertNotIn("page_curvature", items)
        self.assertNotIn("shadow_removal", items)
        self.assertNotIn("notebook_line_removal", items)
        self.assertIn("rotation", items)

    # {
    #   責務: [test_default_options_match_none: 設定省略時が既定の設定と同じ結果になることを確認する]
    #   処理: [1: 省略と既定の CorrectionOptions で計画を作る, 2: 結果が等しいことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_default_options_match_none(self):
        self.assertEqual(
            build_correction_plan("book", 0.6),
            build_correction_plan("book", 0.6, CorrectionOptions()),
        )

    # {
    #   責務: [test_to_dict_is_plain_data: 辞書変換が入力種別・強さ・手順を平易な値で持つことを確認する]
    #   処理: [1: 計画を辞書にする, 2: 入力種別・強さ・先頭手順の値を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_to_dict_is_plain_data(self):
        data = build_correction_plan("paper", 1.0).to_dict()
        self.assertEqual(data["input_type"], "paper")
        self.assertEqual(data["correction_strength"], 1.0)
        self.assertEqual(data["steps"][0], {"order": 1, "item": "rotation", "strength": 1.0})

    # {
    #   責務: [test_all_input_types_are_accepted: 受け付ける全入力種別で計画が作れることを確認する]
    #   処理: [1: INPUT_TYPES を順に計画化する, 2: 例外が出ないことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_all_input_types_are_accepted(self):
        for kind in INPUT_TYPES:
            with self.subTest(kind=kind):
                self.assertEqual(build_correction_plan(kind, 0.5).input_type, kind)

    # {
    #   責務: [test_invalid_input_type_is_rejected: 未知の入力種別が ValueError になることを確認する]
    #   処理: [1: 未知の入力種別で計画を作る, 2: ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_input_type_is_rejected(self):
        with self.assertRaises(ValueError):
            build_correction_plan("photo", 0.5)
        with self.assertRaises(ValueError):
            build_correction_plan(None, 0.5)

    # {
    #   責務: [test_invalid_strength_is_rejected: 範囲外・非数・非有限の強さが ValueError になることを確認する]
    #   処理: [1: 不正な強さ値を順に渡す, 2: 各々で ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_strength_is_rejected(self):
        for value in (-0.1, 1.01, math.nan, math.inf, True, "0.5", None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    build_correction_plan("paper", value)


if __name__ == "__main__":
    unittest.main()
