from __future__ import annotations

import unittest

from comfyui_support_tools.shared.face_style_retouch.edit_scope import (
    EDIT_MODE_FULL,
    EDIT_MODE_LINE_ONLY,
    EDIT_MODE_SHADING_ONLY,
    FACE_SELECT_ALL,
    FACE_SELECT_GROUP,
    FACE_SELECT_MAIN,
    FACE_SELECT_SELECTED,
    resolve_face_edit,
)
from comfyui_support_tools.shared.face_style_retouch.evaluation_contract import (
    REJECT_EXPRESSION_DRIFT,
    REJECT_IDENTITY_DRIFT,
    FaceStyleScores,
    evaluate_face_style,
)
from comfyui_support_tools.shared.face_style_retouch.face_region import (
    FaceBox,
    clip_box,
    expand_box,
    is_resolution_sufficient,
)
from comfyui_support_tools.shared.face_style_retouch.style_target import FaceStyleTarget


# {
#   責務: [FaceStyleTargetTests: 描画スタイル目標の語彙と値域の検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class FaceStyleTargetTests(unittest.TestCase):
    # {
    #   責務: [test_specified_axes_follow_axis_order: 指定された軸が固定順で返ることを確認する]
    #   処理: [
    #     1: 媒体と線だけを指定した目標を作る
    #     2: specified_axes が AXIS_NAMES の順（line_style, medium）で返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_specified_axes_follow_axis_order(self) -> None:
        target = FaceStyleTarget(medium="ink_like", line_style="thin_line")
        self.assertEqual(target.specified_axes(), ("line_style", "medium"))

    # {
    #   責務: [test_unknown_axis_value_is_rejected: 語彙外の値を拒否することを確認する]
    #   処理: [
    #     1: 語彙にない線の値で目標を作る
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_axis_value_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            FaceStyleTarget(line_style="wavy_line")

    # {
    #   責務: [test_strength_range_and_bool_are_rejected: 表現の強さの範囲と真偽値の拒否を確認する]
    #   処理: [
    #     1: 範囲外の強さで ValueError になることを確認する
    #     2: 真偽値の強さで ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_strength_range_and_bool_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            FaceStyleTarget(stylization_strength=1.5)
        with self.assertRaises(ValueError):
            FaceStyleTarget(stylization_strength=True)

    # {
    #   責務: [test_non_bool_preserve_flag_is_rejected: 保持フラグが真偽値でない場合を拒否することを確認する]
    #   処理: [
    #     1: preserve_hair に文字列を指定する
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_bool_preserve_flag_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            FaceStyleTarget(preserve_hair="yes")  # type: ignore[arg-type]


# {
#   責務: [EditScopeTests: モード・対象顔・保持方針による編集範囲の解決を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class EditScopeTests(unittest.TestCase):
    # {
    #   責務: [test_line_only_accepts_line_axis: 線だけモードで線のみの目標を受理することを確認する]
    #   処理: [
    #     1: 線だけの目標を線だけモードで解決する
    #     2: 変更軸が line_style のみ、保持軸が残りの4軸であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_line_only_accepts_line_axis(self) -> None:
        edit = resolve_face_edit(
            FaceStyleTarget(line_style="thick_line"),
            EDIT_MODE_LINE_ONLY,
            FACE_SELECT_MAIN,
            (),
            (400, 900),
        )
        self.assertEqual(edit.changed_axes, ("line_style",))
        self.assertEqual(
            edit.unchanged_axes,
            ("shading_style", "medium", "era", "detail_density"),
        )
        self.assertEqual(edit.face_indices, (1,))

    # {
    #   責務: [test_line_only_rejects_other_axis: 線だけモードで塗り指定を拒否することを確認する]
    #   処理: [
    #     1: 線と塗りを指定した目標を線だけモードで解決する
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_line_only_rejects_other_axis(self) -> None:
        with self.assertRaises(ValueError):
            resolve_face_edit(
                FaceStyleTarget(line_style="thin_line", shading_style="cel_shading"),
                EDIT_MODE_LINE_ONLY,
                FACE_SELECT_MAIN,
                (),
                (100,),
            )

    # {
    #   責務: [test_no_axis_is_rejected: 変更軸が無い目標を拒否することを確認する]
    #   処理: [
    #     1: 軸を指定しない目標を全体モードで解決する
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_axis_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            resolve_face_edit(FaceStyleTarget(), EDIT_MODE_FULL, FACE_SELECT_MAIN, (), (100,))

    # {
    #   責務: [test_identity_handoff_is_rejected: 本人性の保持を外す指定を別Retouchへの振り分けとして拒否することを確認する]
    #   処理: [
    #     1: preserve_identity=False の目標を全体モードで解決する
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_identity_handoff_is_rejected(self) -> None:
        target = FaceStyleTarget(shading_style="cel_shading", preserve_identity=False)
        with self.assertRaises(ValueError):
            resolve_face_edit(target, EDIT_MODE_FULL, FACE_SELECT_MAIN, (), (100,))

    # {
    #   責務: [test_hair_preserve_may_be_disabled: 髪の保持を外すことは前髪を含めた編集として受理することを確認する]
    #   処理: [
    #     1: preserve_hair=False の塗りだけモードの目標を解決する
    #     2: 受理され、変更軸が shading_style のみであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_hair_preserve_may_be_disabled(self) -> None:
        edit = resolve_face_edit(
            FaceStyleTarget(shading_style="soft_shading", preserve_hair=False),
            EDIT_MODE_SHADING_ONLY,
            FACE_SELECT_MAIN,
            (),
            (100,),
        )
        self.assertEqual(edit.changed_axes, ("shading_style",))

    # {
    #   責務: [test_unknown_mode_is_rejected: 未知の編集モードを拒否することを確認する]
    #   処理: [
    #     1: 未知のモード名で解決する
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_mode_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            resolve_face_edit(
                FaceStyleTarget(line_style="thin_line"), "bogus", FACE_SELECT_MAIN, (), (100,)
            )

    # {
    #   責務: [test_main_selects_largest_face_with_first_tie: 主顔が最大面積で、同面積なら先の顔になることを確認する]
    #   処理: [
    #     1: 面積 [100, 300, 300] で主顔を解決する
    #     2: 番号1が選ばれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_main_selects_largest_face_with_first_tie(self) -> None:
        edit = resolve_face_edit(
            FaceStyleTarget(line_style="thin_line"),
            EDIT_MODE_LINE_ONLY,
            FACE_SELECT_MAIN,
            (),
            (100, 300, 300),
        )
        self.assertEqual(edit.face_indices, (1,))

    # {
    #   責務: [test_all_selects_every_face: 全顔の選択で全番号が昇順に入ることを確認する]
    #   処理: [
    #     1: 3人の顔で全顔を解決する
    #     2: 番号 (0, 1, 2) が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_all_selects_every_face(self) -> None:
        edit = resolve_face_edit(
            FaceStyleTarget(era="retro_anime"),
            EDIT_MODE_FULL,
            FACE_SELECT_ALL,
            (),
            (10, 20, 30),
        )
        self.assertEqual(edit.face_indices, (0, 1, 2))

    # {
    #   責務: [test_selected_and_group_face_rules: 手動選択の人数規則と範囲外・重複の拒否を確認する]
    #   処理: [
    #     1: selected に1人を指定すると受理されることを確認する
    #     2: selected に2人を指定すると拒否されることを確認する
    #     3: selected_group に1人を指定すると拒否されることを確認する
    #     4: selected_group に重複と範囲外を指定すると拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_selected_and_group_face_rules(self) -> None:
        target = FaceStyleTarget(detail_density="simplified")
        edit = resolve_face_edit(target, EDIT_MODE_FULL, FACE_SELECT_SELECTED, (2,), (1, 2, 3))
        self.assertEqual(edit.face_indices, (2,))
        with self.assertRaises(ValueError):
            resolve_face_edit(target, EDIT_MODE_FULL, FACE_SELECT_SELECTED, (0, 1), (1, 2, 3))
        with self.assertRaises(ValueError):
            resolve_face_edit(target, EDIT_MODE_FULL, FACE_SELECT_GROUP, (1,), (1, 2, 3))
        with self.assertRaises(ValueError):
            resolve_face_edit(target, EDIT_MODE_FULL, FACE_SELECT_GROUP, (1, 1), (1, 2, 3))
        with self.assertRaises(ValueError):
            resolve_face_edit(target, EDIT_MODE_FULL, FACE_SELECT_GROUP, (0, 5), (1, 2, 3))

    # {
    #   責務: [test_no_face_and_main_with_ids_are_rejected: 顔が無い場合と主顔に番号を渡した場合の拒否を確認する]
    #   処理: [
    #     1: 顔が0件の場合に ValueError になることを確認する
    #     2: 主顔選択に番号を渡した場合に ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_face_and_main_with_ids_are_rejected(self) -> None:
        target = FaceStyleTarget(line_style="thin_line")
        with self.assertRaises(ValueError):
            resolve_face_edit(target, EDIT_MODE_LINE_ONLY, FACE_SELECT_MAIN, (), ())
        with self.assertRaises(ValueError):
            resolve_face_edit(target, EDIT_MODE_LINE_ONLY, FACE_SELECT_MAIN, (0,), (100,))


# {
#   責務: [FaceRegionTests: 顔領域の矩形幾何（拡張・切り詰め・重なり・解像度）を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class FaceRegionTests(unittest.TestCase):
    # {
    #   責務: [test_expand_box_rounds_margin_and_clamps: 余白の四捨五入と画像内への切り詰めを確認する]
    #   処理: [
    #     1: 左上隅に近い 100x100 の顔を余白 0.1 で拡張する（余白は10px）
    #     2: 左上は画像内に切り詰められ、幅と高さが 120 になることを確認する
    #     3: 余白 0.005 では 0.5px を切り上げて 1px になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_expand_box_rounds_margin_and_clamps(self) -> None:
        face = FaceBox(x=5, y=5, width=100, height=100)
        region = expand_box(face, 0.1, 1000, 1000)
        self.assertEqual((region.x, region.y, region.width, region.height), (0, 0, 115, 115))
        small = expand_box(FaceBox(x=10, y=10, width=100, height=100), 0.005, 1000, 1000)
        self.assertEqual((small.x, small.y, small.width, small.height), (9, 9, 102, 102))

    # {
    #   責務: [test_clip_outside_image_is_rejected: 画像の外にある矩形を拒否することを確認する]
    #   処理: [
    #     1: 画像の右外にある矩形を切り詰める
    #     2: ValueError になることを確認する
    #     3: 画像内の矩形は同じ大きさのまま返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_clip_outside_image_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            clip_box(FaceBox(x=200, y=0, width=10, height=10), 100, 100)
        inside = clip_box(FaceBox(x=10, y=10, width=20, height=20), 100, 100)
        self.assertEqual(inside, FaceBox(x=10, y=10, width=20, height=20))

    # {
    #   責務: [test_overlap_ratio_is_relative_to_self: 重なり率が自分の面積を基準にすることを確認する]
    #   処理: [
    #     1: 面積 100 の矩形と、半分が重なる矩形の重なり率を求める
    #     2: 0.5 になることを確認する
    #     3: 離れた矩形の重なり率が 0.0 になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_overlap_ratio_is_relative_to_self(self) -> None:
        face = FaceBox(x=0, y=0, width=10, height=10)
        hair = FaceBox(x=5, y=0, width=10, height=10)
        self.assertAlmostEqual(face.overlap_ratio(hair), 0.5)
        far = FaceBox(x=50, y=50, width=5, height=5)
        self.assertEqual(face.overlap_ratio(far), 0.0)

    # {
    #   責務: [test_resolution_uses_short_side: 解像度判定が短い辺で行われることを確認する]
    #   処理: [
    #     1: 短辺が最小画素数未満の顔を判定する
    #     2: False になることを確認する
    #     3: 短辺が最小画素数ちょうどの顔を判定する
    #     4: True になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_resolution_uses_short_side(self) -> None:
        self.assertFalse(is_resolution_sufficient(FaceBox(x=0, y=0, width=200, height=63)))
        self.assertTrue(is_resolution_sufficient(FaceBox(x=0, y=0, width=64, height=200)))


# {
#   責務: [EvaluationContractTests: スタイル成功と保持の分離・hard reject・合成値を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class EvaluationContractTests(unittest.TestCase):
    # {
    #   責務: [test_total_follows_score_formula: 合成値が定義どおりの加減算になることを確認する]
    #   処理: [
    #     1: 全項目が同じ値の個別スコアを作る
    #     2: 合成値が正の6項目の和から減点2項目を引いた値になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_total_follows_score_formula(self) -> None:
        scores = FaceStyleScores(
            style_match=0.8,
            identity_preservation=0.9,
            expression_preservation=0.9,
            pose_preservation=0.9,
            boundary_quality=0.7,
            general_quality=0.7,
            non_target_change=0.1,
            artifact_penalty=0.2,
        )
        result = evaluate_face_style(scores)
        self.assertAlmostEqual(result.total, 0.8 + 0.9 + 0.9 + 0.9 + 0.7 + 0.7 - 0.1 - 0.2)
        self.assertFalse(result.hard_rejected)
        self.assertEqual(result.reject_reasons, ())

    # {
    #   責務: [test_style_success_is_reported_apart_from_preservation: スタイル成功と保持の指標が別々に出ることを確認する]
    #   処理: [
    #     1: スタイルは高いが本人性と表情が低い個別スコアを評価する
    #     2: style_score が高く、identity_expression_score が低いことを確認する
    #     3: 本人性と表情の両方の下限割れで2つの理由が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_style_success_is_reported_apart_from_preservation(self) -> None:
        scores = FaceStyleScores(
            style_match=0.95,
            identity_preservation=0.3,
            expression_preservation=0.4,
            pose_preservation=0.9,
            boundary_quality=0.9,
            general_quality=0.9,
            non_target_change=0.0,
            artifact_penalty=0.0,
        )
        result = evaluate_face_style(scores)
        self.assertEqual(result.style_score, 0.95)
        self.assertAlmostEqual(result.identity_expression_score, 0.35)
        self.assertTrue(result.hard_rejected)
        self.assertEqual(result.reject_reasons, (REJECT_IDENTITY_DRIFT, REJECT_EXPRESSION_DRIFT))

    # {
    #   責務: [test_out_of_range_score_is_rejected: 範囲外の個別スコアを拒否することを確認する]
    #   処理: [
    #     1: style_match に 1.2 を指定して個別スコアを作る
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_out_of_range_score_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            FaceStyleScores(
                style_match=1.2,
                identity_preservation=0.9,
                expression_preservation=0.9,
                pose_preservation=0.9,
                boundary_quality=0.9,
                general_quality=0.9,
                non_target_change=0.0,
                artifact_penalty=0.0,
            )


# {
#   責務: [InputValidationTests: 不正な型・保持の外し方・範囲外の値・顔指定の不正を ValueError で拒否することを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class InputValidationTests(unittest.TestCase):
    # {
    #   責務: [test_non_hashable_axis_value_is_value_error: 非文字列の軸値が TypeError でなく ValueError になることを確認する]
    #   処理: [
    #     1: 線の値に list を指定して目標を作る
    #     2: ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_hashable_axis_value_is_value_error(self) -> None:
        with self.assertRaises(ValueError):
            FaceStyleTarget(line_style=["thin_line"])  # type: ignore[arg-type]

    # {
    #   責務: [test_non_hashable_mode_and_selection_are_value_error: 非ハッシュのモード・選択方式・番号が ValueError になることを確認する]
    #   処理: [
    #     1: モードに list を渡すと ValueError になることを確認する
    #     2: 選択方式に list を渡すと ValueError になることを確認する
    #     3: 手動番号の要素に list を渡すと ValueError になることを確認する
    #     4: 番号の容器に int を渡すと ValueError になることを確認する
    #     5: target に FaceStyleTarget 以外を渡すと ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_non_hashable_mode_and_selection_are_value_error(self) -> None:
        target = FaceStyleTarget(line_style="thin_line")
        with self.assertRaises(ValueError):
            resolve_face_edit(target, [], FACE_SELECT_MAIN, (), (100,))  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            resolve_face_edit(target, EDIT_MODE_LINE_ONLY, [], (), (100,))  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            resolve_face_edit(target, EDIT_MODE_LINE_ONLY, FACE_SELECT_SELECTED, ([0],), (100, 200))
        with self.assertRaises(ValueError):
            resolve_face_edit(
                target,
                EDIT_MODE_LINE_ONLY,
                FACE_SELECT_SELECTED,
                0,  # type: ignore[arg-type]
                (100, 200),
            )
        with self.assertRaises(ValueError):
            resolve_face_edit(
                "thin_line",  # type: ignore[arg-type]
                EDIT_MODE_LINE_ONLY,
                FACE_SELECT_MAIN,
                (),
                (100,),
            )

    # {
    #   責務: [test_handoff_flags_false_are_rejected: 表情・顔向き・視線の保持を外す指定を拒否することを確認する]
    #   処理: [
    #     1: preserve_expression, preserve_pose, preserve_gaze のそれぞれを False にした目標を作る
    #     2: 全体モードで解決すると ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_handoff_flags_false_are_rejected(self) -> None:
        for flag in ("preserve_expression", "preserve_pose", "preserve_gaze"):
            with self.subTest(flag=flag):
                target = FaceStyleTarget(shading_style="cel_shading", **{flag: False})
                with self.assertRaises(ValueError):
                    resolve_face_edit(target, EDIT_MODE_FULL, FACE_SELECT_MAIN, (), (100,))

    # {
    #   責務: [test_expand_box_rejects_bad_margin: 余白の範囲外・非有限・非数値を拒否することを確認する]
    #   処理: [
    #     1: 余白 -0.1 と 1.1 で ValueError になることを確認する
    #     2: 余白 NaN と無限大で ValueError になることを確認する
    #     3: 余白に真偽値と文字列を渡すと ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_expand_box_rejects_bad_margin(self) -> None:
        face = FaceBox(x=10, y=10, width=50, height=50)
        for margin in (-0.1, 1.1, float("nan"), float("inf"), True, "0.1"):
            with self.subTest(margin=margin):
                with self.assertRaises(ValueError):
                    expand_box(face, margin, 200, 200)  # type: ignore[arg-type]

    # {
    #   責務: [test_face_box_rejects_invalid_values: FaceBox の範囲外・型不正な座標と寸法を拒否することを確認する]
    #   処理: [
    #     1: 負の座標と0以下の寸法で ValueError になることを確認する
    #     2: 浮動小数・真偽値の座標と寸法で ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_face_box_rejects_invalid_values(self) -> None:
        invalid_cases = (
            {"x": -1, "y": 0, "width": 10, "height": 10},
            {"x": 0, "y": -1, "width": 10, "height": 10},
            {"x": 0, "y": 0, "width": 0, "height": 10},
            {"x": 0, "y": 0, "width": 10, "height": -5},
            {"x": 1.0, "y": 0, "width": 10, "height": 10},
            {"x": 0, "y": 0, "width": True, "height": 10},
        )
        for case in invalid_cases:
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    FaceBox(**case)  # type: ignore[arg-type]

    # {
    #   責務: [test_all_rejects_manual_face_ids: 全顔の選択に手動番号を渡すと拒否することを確認する]
    #   処理: [
    #     1: 2人の顔で全顔の選択に番号 (0,) を渡すと ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_all_rejects_manual_face_ids(self) -> None:
        with self.assertRaises(ValueError):
            resolve_face_edit(
                FaceStyleTarget(era="retro_anime"),
                EDIT_MODE_FULL,
                FACE_SELECT_ALL,
                (0,),
                (10, 20),
            )


if __name__ == "__main__":
    unittest.main()
