"""Tests for the pure Semantic Erase Retouch core (target, range, mask, match, record)."""

import unittest

from src.comfyui_support_tools.shared.semantic_erase_core import (
    MaskSpec,
    RectRange,
    RegionCandidate,
    build_erase_record,
    build_target,
    decide_residual_action,
    normalize_tag,
    plan_matches,
    validate_target_for_image,
)


# {
# 責務: [ _cand: テスト用に候補を作る ]
# 処理: [ 1: RegionCandidateを作る ]
# 引数: [ cid: 候補ID, rect: 候補の矩形, confidence: 信頼度 ]
# 戻り値: [ RegionCandidate: 作成した候補 ]
# }
def _cand(cid: str, rect: RectRange, confidence: float = 0.9) -> RegionCandidate:
    return RegionCandidate(candidate_id=cid, bbox=rect, confidence=confidence, source="test")


_FACE = RectRange(10, 10, 50, 50)
_FAR = RectRange(200, 200, 220, 220)


# {
# 責務: [ NormalizeTagTest: normalize_tagの正規化と拒否を検証する ]
# フィールド: [ なし ]
# }
class NormalizeTagTest(unittest.TestCase):
    # {
    # 責務: [ test_collapses_space_and_lowercases: 空白と大小文字が正規化されることを検証する ]
    # 処理: [ 1: 連続空白と大文字を含む検索語を正規化する, 2: 期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_collapses_space_and_lowercases(self) -> None:
        self.assertEqual(normalize_tag("  Remove   the Bruise "), "remove the bruise")

    # {
    # 責務: [ test_rejects_empty_and_non_string: 空文字と非文字列が拒否されることを検証する ]
    # 処理: [ 1: 空白のみを拒否できるか確認する, 2: 非文字列を拒否できるか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_empty_and_non_string(self) -> None:
        with self.assertRaises(ValueError):
            normalize_tag("   ")
        with self.assertRaises(ValueError):
            normalize_tag(None)  # type: ignore[arg-type]

    # {
    # 責務: [ test_rejects_too_long: 最大長を超える検索語が拒否されることを検証する ]
    # 処理: [ 1: 最大長を1文字超える検索語で例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_too_long(self) -> None:
        with self.assertRaises(ValueError):
            normalize_tag("a" * 201)


# {
# 責務: [ RectRangeTest: RectRangeの検証と重なり・中心点判定を検証する ]
# フィールド: [ なし ]
# }
class RectRangeTest(unittest.TestCase):
    # {
    # 責務: [ test_rejects_invalid_geometry: 負の座標や幅0の矩形が拒否されることを検証する ]
    # 処理: [ 1: 負の座標を拒否する, 2: 幅0を拒否する, 3: 整数でない値を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_geometry(self) -> None:
        with self.assertRaises(ValueError):
            RectRange(-1, 0, 10, 10)
        with self.assertRaises(ValueError):
            RectRange(5, 0, 5, 10)
        with self.assertRaises(ValueError):
            RectRange(0, 0, 10.5, 10)  # type: ignore[arg-type]

    # {
    # 責務: [ test_intersects_is_half_open: 境界が接するだけの矩形は重ならないと判定されることを検証する ]
    # 処理: [ 1: 辺が接する2矩形を比較する, 2: 1画素重なる2矩形を比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_intersects_is_half_open(self) -> None:
        self.assertFalse(RectRange(0, 0, 10, 10).intersects(RectRange(10, 0, 20, 10)))
        self.assertTrue(RectRange(0, 0, 10, 10).intersects(RectRange(9, 9, 20, 20)))

    # {
    # 責務: [ test_center_inside_uses_center_point: 候補の中心点で範囲の所属を判定することを検証する ]
    # 処理: [ 1: 中心が範囲内で外へはみ出す候補を比較する, 2: 中心が範囲外の候補を比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_center_inside_uses_center_point(self) -> None:
        area = RectRange(0, 0, 100, 100)
        # 中心は(99, 99)で範囲内。矩形は範囲外へはみ出している
        self.assertTrue(RectRange(80, 80, 118, 118).center_inside(area))
        # 中心は(110, 110)で範囲外
        self.assertFalse(RectRange(90, 90, 130, 130).center_inside(area))


# {
# 責務: [ MaskSpecTest: MaskSpecの検証と外接矩形を検証する ]
# フィールド: [ なし ]
# }
class MaskSpecTest(unittest.TestCase):
    # {
    # 責務: [ test_bounding_box_of_foreground: 前景の外接矩形が求まり、空マスクはNoneになることを検証する ]
    # 処理: [ 1: 2画素の前景の外接矩形を確認する, 2: 前景なしのマスクを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bounding_box_of_foreground(self) -> None:
        bits = [False] * 12
        bits[1 * 4 + 2] = True  # (x=2, y=1)
        bits[2 * 4 + 0] = True  # (x=0, y=2)
        mask = MaskSpec(width=4, height=3, bits=bits)
        self.assertEqual(mask.bounding_box(), RectRange(0, 1, 3, 3))
        empty = MaskSpec(width=2, height=2, bits=[False] * 4)
        self.assertIsNone(empty.bounding_box())

    # {
    # 責務: [ test_rejects_length_mismatch: 画素数と寸法の不一致が拒否されることを検証する ]
    # 処理: [ 1: 画素数が幅×高さと違う場合を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_length_mismatch(self) -> None:
        with self.assertRaises(ValueError):
            MaskSpec(width=2, height=2, bits=[True] * 3)

    # {
    # 責務: [ test_rejects_non_iterable_bits: 反復できない画素列がTypeErrorではなくValueErrorで拒否されることを検証する ]
    # 処理: [ 1: bitsにNoneを渡して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_non_iterable_bits(self) -> None:
        with self.assertRaises(ValueError):
            MaskSpec(width=2, height=2, bits=None)


# {
# 責務: [ BuildTargetTest: build_targetと SemanticEraseTarget の仕様検証を検証する ]
# フィールド: [ なし ]
# }
class BuildTargetTest(unittest.TestCase):
    # {
    # 責務: [ test_tag_only_target_uses_defaults: タグだけの指定で既定値が入ることを検証する ]
    # 処理: [ 1: タグのみで消去対象を作る, 2: 正規化済みタグと既定の補完方針を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_tag_only_target_uses_defaults(self) -> None:
        target = build_target("Bruise", target_type="attribute", match_policy="remove_all")
        self.assertEqual(target.normalized_tag, "bruise")
        self.assertEqual(target.fill_policy, "auto")
        self.assertIsNone(target.range_constraint)
        self.assertEqual(target.preserve_rules, ())

    # {
    # 責務: [ test_custom_prompt_requires_text: custom_promptで補完指示が空の場合に拒否されることを検証する ]
    # 処理: [ 1: 補完指示なしで例外を確認する, 2: 空白のみの指示で例外を確認する, 3: 指示ありで生成できることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_custom_prompt_requires_text(self) -> None:
        kwargs = {"target_type": "artifact", "match_policy": "remove_all"}
        with self.assertRaises(ValueError):
            build_target("logo", fill_policy="custom_prompt", **kwargs)
        with self.assertRaises(ValueError):
            build_target("logo", fill_policy="custom_prompt", fill_prompt="  ", **kwargs)
        target = build_target(
            "logo", fill_policy="custom_prompt", fill_prompt="continue the wall texture", **kwargs
        )
        self.assertEqual(target.fill_prompt, "continue the wall texture")

    # {
    # 責務: [ test_rejects_non_iterable_preserve_rules: 反復できない保護項目がValueErrorで拒否されることを検証する ]
    # 処理: [ 1: preserve_rulesにNoneを渡して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_non_iterable_preserve_rules(self) -> None:
        with self.assertRaises(ValueError):
            build_target(
                "dirt", target_type="artifact", match_policy="remove_all", preserve_rules=None
            )

    # {
    # 責務: [ test_rejects_unknown_values: 種別・方針・保護項目・信頼度の仕様外の値が拒否されることを検証する ]
    # 処理: [ 1: 未知の種別を拒否する, 2: 未知の選択方針を拒否する, 3: 未知の保護項目と重複を拒否する, 4: 信頼度の範囲外を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_unknown_values(self) -> None:
        base = {"target_type": "object", "match_policy": "remove_all"}
        with self.assertRaises(ValueError):
            build_target("glasses", **{**base, "target_type": "person"})
        with self.assertRaises(ValueError):
            build_target("glasses", **{**base, "match_policy": "remove_in_range"})
        with self.assertRaises(ValueError):
            build_target("glasses", **base, preserve_rules=["eyes"])
        with self.assertRaises(ValueError):
            build_target("glasses", **base, preserve_rules=["identity", "identity"])
        with self.assertRaises(ValueError):
            build_target("glasses", **base, confidence_threshold=1.5)

    # {
    # 責務: [ test_rejects_mismatched_normalized_tag: 正規化済みタグが検索語と食い違う場合に拒否されることを検証する ]
    # 処理: [ 1: 直接生成で正規化済みタグを改ざんして例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_mismatched_normalized_tag(self) -> None:
        from src.comfyui_support_tools.shared.semantic_erase_core import SemanticEraseTarget

        with self.assertRaises(ValueError):
            SemanticEraseTarget(
                query="Blood",
                normalized_tag="tear",
                target_type="state",
                match_policy="remove_all",
            )


# {
# 責務: [ ValidateTargetForImageTest: 対象画像に対する範囲とマスクの寸法検証を検証する ]
# フィールド: [ なし ]
# }
class ValidateTargetForImageTest(unittest.TestCase):
    # {
    # 責務: [ test_range_must_fit_image: 範囲が画像外に出る場合に拒否されることを検証する ]
    # 処理: [ 1: 画像内の範囲を受け付ける, 2: 画像外へ出る範囲を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_range_must_fit_image(self) -> None:
        inside = build_target(
            "blood",
            target_type="state",
            match_policy="remove_all",
            range_constraint=RectRange(0, 0, 64, 64),
        )
        validate_target_for_image(inside, 64, 64)
        with self.assertRaises(ValueError):
            validate_target_for_image(inside, 63, 64)

    # {
    # 責務: [ test_mask_must_match_image_size: マスク寸法が画像と違う場合に拒否されることを検証する ]
    # 処理: [ 1: 寸法が一致するマスクを受け付ける, 2: 寸法が違うマスクを拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_mask_must_match_image_size(self) -> None:
        mask = MaskSpec(width=4, height=4, bits=[False] * 16)
        target = build_target("scratch", target_type="mark", match_policy="remove_all", mask=mask)
        validate_target_for_image(target, 4, 4)
        with self.assertRaises(ValueError):
            validate_target_for_image(target, 8, 4)


# {
# 責務: [ PlanMatchesTest: 候補への信頼度・範囲・保護・選択方針の適用を検証する ]
# フィールド: [ なし ]
# }
class PlanMatchesTest(unittest.TestCase):
    # {
    # 責務: [ test_remove_all_erases_eligible_only: remove_allが適格候補だけを消去し、低信頼度と保護領域を除外することを検証する ]
    # 処理: [ 1: 低信頼度・範囲外・保護領域と適格候補を混ぜる, 2: remove_all の計画を作る, 3: 消去と除外の理由を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_remove_all_erases_eligible_only(self) -> None:
        target = build_target(
            "mole",
            target_type="object",
            match_policy="remove_all",
            range_constraint=RectRange(0, 0, 100, 100),
            confidence_threshold=0.5,
        )
        candidates = [
            _cand("a", RectRange(20, 20, 30, 30)),
            _cand("b", RectRange(60, 60, 70, 70), confidence=0.2),
            _cand("c", _FAR),
            _cand("d", RectRange(35, 35, 45, 45)),
        ]
        protected = [RectRange(40, 40, 60, 60)]
        plan = plan_matches(candidates, target, protected_regions=protected)
        self.assertEqual([c.candidate_id for c in plan.erase], ["a"])
        self.assertEqual(
            plan.excluded,
            (("b", "low_confidence"), ("c", "out_of_range"), ("d", "protected")),
        )

    # {
    # 責務: [ test_remove_selected_and_except: 選択系の方針が選択IDを基準に分けることを検証する ]
    # 処理: [ 1: remove_selected で選択候補だけを消す, 2: remove_all_except_selected で選択以外を消す, 3: 選択IDが無い場合に拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_remove_selected_and_except(self) -> None:
        candidates = [_cand("x", RectRange(0, 0, 5, 5)), _cand("y", RectRange(10, 10, 15, 15))]
        selected = build_target("sweat", target_type="attribute", match_policy="remove_selected")
        plan = plan_matches(candidates, selected, selected_id="y")
        self.assertEqual([c.candidate_id for c in plan.erase], ["y"])
        except_sel = build_target(
            "sweat", target_type="attribute", match_policy="remove_all_except_selected"
        )
        plan = plan_matches(candidates, except_sel, selected_id="y")
        self.assertEqual([c.candidate_id for c in plan.erase], ["x"])
        with self.assertRaises(ValueError):
            plan_matches(candidates, selected)

    # {
    # 責務: [ test_review_before_erase_erases_nothing: review_before_erase が消去せず確認待ちにすることを検証する ]
    # 処理: [ 1: 適格候補を含む計画を作る, 2: 消去が空で確認待ちに入ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_review_before_erase_erases_nothing(self) -> None:
        target = build_target("tear", target_type="state", match_policy="review_before_erase")
        plan = plan_matches([_cand("t", _FACE)], target)
        self.assertEqual(plan.erase, ())
        self.assertEqual([c.candidate_id for c in plan.review], ["t"])

    # {
    # 責務: [ test_rejects_duplicate_ids: 候補IDの重複が拒否されることを検証する ]
    # 処理: [ 1: 同じIDの候補を2つ渡して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_duplicate_ids(self) -> None:
        target = build_target("dirt", target_type="artifact", match_policy="remove_all")
        with self.assertRaises(ValueError):
            plan_matches([_cand("same", _FACE), _cand("same", _FAR)], target)

    # {
    # 責務: [ test_rejects_non_region_candidate: RegionCandidate以外の候補がAttributeErrorではなくValueErrorで拒否されることを検証する ]
    # 処理: [ 1: 辞書の候補を渡して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_non_region_candidate(self) -> None:
        target = build_target("dirt", target_type="artifact", match_policy="remove_all")
        with self.assertRaises(ValueError):
            plan_matches([{"candidate_id": "a"}], target)


# {
# 責務: [ EraseRecordTest: 履歴レコードの状態決定と非破壊の不変条件を検証する ]
# フィールド: [ なし ]
# }
class EraseRecordTest(unittest.TestCase):
    # {
    # 責務: [ test_status_follows_plan: 計画の内容に応じて状態が決まることを検証する ]
    # 処理: [ 1: 消去ありで applied を確認する, 2: 除外のみで rejected を確認する, 3: 候補なしで no_match を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_status_follows_plan(self) -> None:
        target = build_target("scar", target_type="mark", match_policy="remove_all")
        applied = build_erase_record(1, target, plan_matches([_cand("s", _FACE)], target))
        self.assertEqual(applied.status, "applied")
        self.assertEqual(applied.erased_ids, ("s",))
        low = [_cand("s", _FACE, confidence=0.1)]
        rejected = build_erase_record(2, target, plan_matches(low, target))
        self.assertEqual(rejected.status, "rejected")
        none = build_erase_record(3, target, plan_matches([], target), residual_score=0.1)
        self.assertEqual(none.status, "no_match")
        self.assertEqual(none.residual_score, 0.1)

    # {
    # 責務: [ test_original_must_be_kept: 元画像を保持しない記録が拒否されることを検証する ]
    # 処理: [ 1: original_kept を偽にして例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_original_must_be_kept(self) -> None:
        from src.comfyui_support_tools.shared.semantic_erase_core import EraseRecord

        with self.assertRaises(ValueError):
            EraseRecord(
                operation_index=1,
                normalized_tag="bruise",
                target_type="attribute",
                status="applied",
                erased_ids=("a",),
                review_ids=(),
                excluded=(),
                original_kept=False,
            )


# {
# 責務: [ ResidualActionTest: 残存確認後の次の行動の決定を検証する ]
# フィールド: [ なし ]
# }
class ResidualActionTest(unittest.TestCase):
    # {
    # 責務: [ test_residual_decision_table: 閾値と試行回数に応じた行動が決まることを検証する ]
    # 処理: [ 1: 閾値未満で accept を確認する, 2: 閾値以上で試行残りがあれば拡張再試行を確認する, 3: 上限到達で報告を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_residual_decision_table(self) -> None:
        self.assertEqual(decide_residual_action(0.2, 0.5, 1, 3), "accept")
        self.assertEqual(decide_residual_action(0.5, 0.5, 1, 3), "expand_mask_retry")
        self.assertEqual(decide_residual_action(0.9, 0.5, 3, 3), "report_residual")

    # {
    # 責務: [ test_rejects_bad_inputs: 残存判定の入力が仕様外の場合に拒否されることを検証する ]
    # 処理: [ 1: 範囲外の信頼度を拒否する, 2: 試行回数0を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_bad_inputs(self) -> None:
        with self.assertRaises(ValueError):
            decide_residual_action(1.2, 0.5, 1, 3)
        with self.assertRaises(ValueError):
            decide_residual_action(0.1, 0.5, 0, 3)


if __name__ == "__main__":
    unittest.main()
