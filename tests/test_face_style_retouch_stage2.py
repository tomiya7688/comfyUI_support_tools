from __future__ import annotations

import unittest
from dataclasses import replace

from comfyui_support_tools.shared.face_style_retouch.batch_scope import (
    can_share_style_target,
    normalize_face_scope,
)
from comfyui_support_tools.shared.face_style_retouch.candidate_plan import (
    FAILURE_BOUNDARY_SEAM,
    FAILURE_EXPRESSION_DRIFT,
    FAILURE_HAIR_CHANGED,
    FAILURE_IDENTITY_DRIFT,
    FAILURE_SKIN_TONE_MISMATCH,
    FAILURE_STYLE_TOO_WEAK,
    REPAIR_ROUTES,
    TIER_FAST,
    TIER_OVERNIGHT,
    TIER_QUALITY,
    TIER_STANDARD,
    CandidatePlan,
    plan_candidates,
    route_local_repair,
)
from comfyui_support_tools.shared.face_style_retouch.edit_scope import (
    EDIT_MODE_FULL,
    EDIT_MODE_LINE_ONLY,
    FACE_SELECT_MAIN,
    ResolvedFaceEdit,
    resolve_face_edit,
)
from comfyui_support_tools.shared.face_style_retouch.instruction_plan import (
    build_face_style_instruction,
    verify_face_style_instruction,
)
from comfyui_support_tools.shared.face_style_retouch.style_target import FaceStyleTarget


# {
#   責務: [_line_edit: 線だけモードで標準の保持方針を持つ編集範囲をテスト用に作る]
#   処理: [
#     1: thin_line と強さ 0.5 の顔スタイル対象を作る
#     2: 線だけモード・メイン顔・標準の保持方針で編集範囲を解決する
#   ]
#   引数: [
#     overrides: FaceStyleTarget へ渡す追加の上書き値
#   ]
#   戻り値: [
#     ResolvedFaceEdit: 解決済みの顔編集範囲
#   ]
# }
def _line_edit(**overrides: object) -> ResolvedFaceEdit:
    """線だけのモードで、標準の保持方針の編集範囲を作る（テスト用）。"""
    target = FaceStyleTarget(line_style="thin_line", stylization_strength=0.5, **overrides)
    return resolve_face_edit(target, EDIT_MODE_LINE_ONLY, FACE_SELECT_MAIN, (), (100,))


# {
#   責務: [InstructionPlanTests: 指示文の組み立てと保持項目との整合検証を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class InstructionPlanTests(unittest.TestCase):
    # {
    #   責務: [test_build_is_deterministic: 同じ編集範囲からは同じ指示文が作られることを確認する]
    #   処理: [
    #     1: 同じ編集範囲から指示を2回作る
    #     2: 両方が等しく、変更軸が line だけであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_is_deterministic(self) -> None:
        edit = _line_edit()
        first = build_face_style_instruction(edit)
        second = build_face_style_instruction(edit)
        self.assertEqual(first, second)
        self.assertEqual(first.axis_values, (("line_style", "thin_line"),))

    # {
    #   責務: [test_text_names_change_and_keeps: 指示文に変更軸・強さ・保持項目が明記されることを確認する]
    #   処理: [
    #     1: 線だけの編集範囲から指示を作る
    #     2: 変更語句と強さが本文に含まれることを確認する
    #     3: 本人性・表情・顔向き・視線・髪・配色の保持語句が含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_text_names_change_and_keeps(self) -> None:
        instruction = build_face_style_instruction(_line_edit())
        self.assertIn("line: thin line", instruction.text)
        self.assertIn("strength 0.50", instruction.text)
        for phrase in (
            "the same character identity",
            "the same expression",
            "the same head pose",
            "the same gaze",
            "the hair",
            "the original skin and palette tendency",
        ):
            self.assertIn(phrase, instruction.text)

    # {
    #   責務: [test_hair_flag_off_drops_hair_keep: 髪の保持を外すと髪の語句が指示から消えることを確認する]
    #   処理: [
    #     1: preserve_hair を False にした編集範囲から指示を作る
    #     2: kept_items に hair が含まれず、本文にも髪の保持語句がないことを確認する
    #     3: 本人性の保持は残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_hair_flag_off_drops_hair_keep(self) -> None:
        instruction = build_face_style_instruction(_line_edit(preserve_hair=False))
        self.assertNotIn("hair", instruction.kept_items)
        self.assertNotIn("the hair", instruction.text)
        self.assertIn("identity", instruction.kept_items)

    # {
    #   責務: [test_built_instruction_verifies_clean: 組み立てた指示が検証で違反を出さないことを確認する]
    #   処理: [
    #     1: 指示を作る
    #     2: verify の結果が空であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_built_instruction_verifies_clean(self) -> None:
        edit = _line_edit()
        self.assertEqual(
            verify_face_style_instruction(build_face_style_instruction(edit), edit), ()
        )

    # {
    #   責務: [test_verify_reports_axis_problems: 変更軸の欠落・余分・値の不一致を検出することを確認する]
    #   処理: [
    #     1: 欠落、余分な軸、値違いの3つの指示を作る
    #     2: それぞれの違反コードが返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_verify_reports_axis_problems(self) -> None:
        edit = _line_edit()
        good = build_face_style_instruction(edit)
        missing = replace(good, axis_values=())
        self.assertIn("axis_missing:line_style", verify_face_style_instruction(missing, edit))
        unexpected = replace(good, axis_values=good.axis_values + (("medium", "ink_like"),))
        self.assertIn("axis_unexpected:medium", verify_face_style_instruction(unexpected, edit))
        mismatch = replace(good, axis_values=(("line_style", "thick_line"),))
        self.assertIn(
            "axis_value_mismatch:line_style", verify_face_style_instruction(mismatch, edit)
        )

    # {
    #   責務: [test_verify_reports_keep_problems: 保持項目の欠落・本文の語句欠落を検出することを確認する]
    #   処理: [
    #     1: kept_items から表情を外した指示を作る
    #     2: 本文から本人性の語句を消した指示を作る
    #     3: keep_missing と text_missing_keep の違反が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_verify_reports_keep_problems(self) -> None:
        edit = _line_edit()
        good = build_face_style_instruction(edit)
        no_expression = replace(
            good, kept_items=tuple(item for item in good.kept_items if item != "expression")
        )
        issues = verify_face_style_instruction(no_expression, edit)
        self.assertIn("keep_missing:expression", issues)
        no_identity_text = replace(
            good, text=good.text.replace("the same character identity", "the character")
        )
        issues = verify_face_style_instruction(no_identity_text, edit)
        self.assertIn("text_missing_keep:identity", issues)
        self.assertNotIn("keep_missing:identity", issues)

    # {
    #   責務: [test_verify_rejects_handoff_change: 本人性・表情などを変更すると書いた指示を違反にすることを確認する]
    #   処理: [
    #     1: changed_items に表情を入れた指示を作る
    #     2: keep_violation:expression が返ることを確認する
    #     3: 保持対象外の髪を変更項目にしても違反にならないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_verify_rejects_handoff_change(self) -> None:
        edit = _line_edit()
        good = build_face_style_instruction(edit)
        changed = replace(good, changed_items=("expression",))
        self.assertIn("keep_violation:expression", verify_face_style_instruction(changed, edit))
        hair_free_edit = _line_edit(preserve_hair=False)
        hair_changed = replace(
            build_face_style_instruction(hair_free_edit), changed_items=("hair",)
        )
        self.assertEqual(verify_face_style_instruction(hair_changed, hair_free_edit), ())

    # {
    #   責務: [test_build_rejects_empty_axes: 変更軸が空の編集範囲から指示を作らないことを確認する]
    #   処理: [
    #     1: 変更軸を空にした編集範囲を作る
    #     2: build が ValueError を出すことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_build_rejects_empty_axes(self) -> None:
        edit = _line_edit()
        empty = ResolvedFaceEdit(
            mode=EDIT_MODE_FULL,
            target=edit.target,
            changed_axes=(),
            unchanged_axes=edit.unchanged_axes,
            face_indices=edit.face_indices,
        )
        with self.assertRaises(ValueError):
            build_face_style_instruction(empty)


# {
#   責務: [CandidatePlanTests: 品質ティアの候補計画と局所repair経路の表を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class CandidatePlanTests(unittest.TestCase):
    # {
    #   責務: [test_tiers_grow_in_order: ティアが上がるほど候補数と repair 回数が増えることを確認する]
    #   処理: [
    #     1: Fast から Overnight までの計画を取り出す
    #     2: 候補の総数と repair 回数が単調に増えることを確認する
    #     3: Fast は backend を1つだけ使い、repair を行わないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_tiers_grow_in_order(self) -> None:
        plans = [
            plan_candidates(t) for t in (TIER_FAST, TIER_STANDARD, TIER_QUALITY, TIER_OVERNIGHT)
        ]
        totals = [plan.total_candidates for plan in plans]
        repairs = [plan.repair_rounds for plan in plans]
        self.assertEqual(totals, sorted(totals))
        self.assertEqual(repairs, sorted(repairs))
        self.assertEqual(plans[0].backend_count, 1)
        self.assertEqual(plans[0].repair_rounds, 0)
        self.assertTrue(plans[-1].global_rerank)
        self.assertFalse(plans[0].compare_backends)

    # {
    #   責務: [test_top_k_within_candidates: どのティアでも Top-K が候補数以下であることを確認する]
    #   処理: [
    #     1: 各ティアの計画を取り出す
    #     2: top_k が total_candidates 以下であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_top_k_within_candidates(self) -> None:
        for tier in (TIER_FAST, TIER_STANDARD, TIER_QUALITY, TIER_OVERNIGHT):
            plan = plan_candidates(tier)
            self.assertLessEqual(plan.top_k, plan.total_candidates)

    # {
    #   責務: [test_unknown_tier_rejected: 未知のティアを拒否することを確認する]
    #   処理: [
    #     1: 未知のティア名で plan_candidates を呼ぶ
    #     2: ValueError が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_unknown_tier_rejected(self) -> None:
        with self.assertRaises(ValueError):
            plan_candidates("ultra")

    # {
    #   責務: [test_invalid_plan_values_rejected: 候補計画の不正な数値（Top-K 超過・範囲外）を拒否することを確認する]
    #   処理: [
    #     1: Top-K が候補総数を超える計画を作る
    #     2: backend 数が0の計画を作る
    #     3: どちらも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_plan_values_rejected(self) -> None:
        base = plan_candidates(TIER_FAST)
        with self.assertRaises(ValueError):
            CandidatePlan(**{**base.__dict__, "top_k": 2})
        with self.assertRaises(ValueError):
            CandidatePlan(**{**base.__dict__, "backend_count": 0})

    # {
    #   責務: [test_every_failure_has_repair_route: 失敗理由ごとに局所repair経路があり、顔だけ直す経路であることを確認する]
    #   処理: [
    #     1: 6つの失敗理由で route_local_repair を呼ぶ
    #     2: 経路名が表と一致し、空でないことを確認する
    #     3: 未知の失敗理由は ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_every_failure_has_repair_route(self) -> None:
        failures = (
            FAILURE_IDENTITY_DRIFT,
            FAILURE_EXPRESSION_DRIFT,
            FAILURE_HAIR_CHANGED,
            FAILURE_BOUNDARY_SEAM,
            FAILURE_SKIN_TONE_MISMATCH,
            FAILURE_STYLE_TOO_WEAK,
        )
        self.assertEqual(set(REPAIR_ROUTES), set(failures))
        for failure in failures:
            self.assertEqual(route_local_repair(failure), REPAIR_ROUTES[failure])
            self.assertTrue(route_local_repair(failure))
        with self.assertRaises(ValueError):
            route_local_repair("unknown")


# {
#   責務: [BatchScopeTests: 複数顔の適用範囲の正規化と、目標の共有判定を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class BatchScopeTests(unittest.TestCase):
    # {
    #   責務: [test_normalize_merges_sorts_and_dedupes: 複数の選択元を重複なし・昇順にまとめることを確認する]
    #   処理: [
    #     1: 2つの選択元（重複を含む）を正規化する
    #     2: 和集合が昇順・重複なしで返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_merges_sorts_and_dedupes(self) -> None:
        self.assertEqual(normalize_face_scope([(2, 0), (0, 1)], 3), (0, 1, 2))

    # {
    #   責務: [test_normalize_rejects_bad_scope: 範囲外・空・不正な型の顔番号を拒否することを確認する]
    #   処理: [
    #     1: 範囲外の番号、対象が空、bool の番号、顔の数0 をそれぞれ渡す
    #     2: どれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_normalize_rejects_bad_scope(self) -> None:
        with self.assertRaises(ValueError):
            normalize_face_scope([(3,)], 3)
        with self.assertRaises(ValueError):
            normalize_face_scope([()], 2)
        with self.assertRaises(ValueError):
            normalize_face_scope([(True,)], 2)
        with self.assertRaises(ValueError):
            normalize_face_scope([(0,)], 0)

    # {
    #   責務: [test_share_requires_same_mode_and_target: 目標とモードが同じ時だけ共有できることを確認する]
    #   処理: [
    #     1: 同じ編集範囲どうしは共有できることを確認する
    #     2: 強さが違う編集範囲は共有できないことを確認する
    #     3: モードが違う編集範囲は共有できないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_share_requires_same_mode_and_target(self) -> None:
        first = _line_edit()
        self.assertTrue(can_share_style_target(first, _line_edit()))
        stronger = resolve_face_edit(
            FaceStyleTarget(line_style="thin_line", stylization_strength=0.9),
            EDIT_MODE_LINE_ONLY,
            FACE_SELECT_MAIN,
            (),
            (100,),
        )
        self.assertFalse(can_share_style_target(first, stronger))
        other_mode = replace(first, mode=EDIT_MODE_FULL)
        self.assertFalse(can_share_style_target(first, other_mode))


if __name__ == "__main__":
    unittest.main()
