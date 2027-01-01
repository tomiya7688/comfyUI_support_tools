from __future__ import annotations

import unittest
from typing import Any

from comfyui_support_tools.shared.part_regions import (
    BoundaryWarning,
    check_part_hierarchy,
    check_replacement_boundaries,
    plan_editable_parts,
)


# {
#   責務: [_part: テスト用のパーツ辞書の1要素を作る]
#   処理: [1: id・親id・接合境界の頂点数を持つ辞書を返す]
#   引数: [
#     part_id: パーツid
#     parent_id: 親パーツid。根はNone
#     boundary: 接合境界の頂点数。未定義はNone
#   ]
#   戻り値: [dict[str, Any]: パーツ辞書の1要素]
# }
def _part(part_id: str, parent_id: str | None, boundary: int | None) -> dict[str, Any]:
    return {
        "id": part_id,
        "parent_id": parent_id,
        "transform": None,
        "boundary_vertex_count": boundary,
    }


# {
#   責務: [PartRegionsTests: パーツの親子検査・ロック計画・交換時の接合整合を純粋関数として確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PartRegionsTests(unittest.TestCase):
    # {
    #   責務: [_tree: 髪・顔・衣装を持つ正しい親子関係のパーツ辞書を返す]
    #   処理: [1: body を根に、head・hair・coat を子に持つ辞書を作る]
    #   引数: []
    #   戻り値: [dict[str, Any]: 正しい親子関係のパーツ辞書]
    # }
    def _tree(self) -> dict[str, Any]:
        return {
            "body": _part("body", None, None),
            "head": _part("head", "body", 12),
            "hair": _part("hair", "head", 8),
            "coat": _part("coat", "body", 20),
        }

    # {
    #   責務: [test_valid_tree_has_no_issues: 正しい親子関係では欠落も循環も報告されないことを確認する]
    #   処理: [
    #     1: 正しい親子関係のパーツ辞書を用意する
    #     2: check_part_hierarchyを呼ぶ
    #     3: 欠落・循環が空で、is_validがTrueになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_valid_tree_has_no_issues(self) -> None:
        report = check_part_hierarchy(self._tree())
        self.assertTrue(report.is_valid)
        self.assertEqual(report.missing_parents, ())
        self.assertEqual(report.cycles, ())

    # {
    #   責務: [test_missing_parent_is_reported: 辞書に無い親を持つ子が欠落として報告されることを確認する]
    #   処理: [
    #     1: 存在しない親ghostを持つパーツを追加する
    #     2: check_part_hierarchyを呼ぶ
    #     3: 欠落の組に(子, 親)が含まれ、is_validがFalseになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_missing_parent_is_reported(self) -> None:
        parts = self._tree()
        parts["ornament"] = _part("ornament", "ghost", 4)
        report = check_part_hierarchy(parts)
        self.assertEqual(report.missing_parents, (("ornament", "ghost"),))
        self.assertEqual(report.cycles, ())
        self.assertFalse(report.is_valid)

    # {
    #   責務: [test_self_parent_is_cycle: 自分自身を親にしたパーツが長さ1の循環として報告されることを確認する]
    #   処理: [
    #     1: 自分自身を親にするパーツを含む辞書を用意する
    #     2: check_part_hierarchyを呼ぶ
    #     3: 循環にそのidだけの組が含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_self_parent_is_cycle(self) -> None:
        parts = {"a": _part("a", "a", None)}
        report = check_part_hierarchy(parts)
        self.assertEqual(report.cycles, (("a",),))
        self.assertFalse(report.is_valid)

    # {
    #   責務: [test_cycle_with_tail_reports_only_cycle_members: 循環に繋がる末尾のパーツは循環に含めず、循環は1回だけ報告されることを確認する]
    #   処理: [
    #     1: x→y→z→x の3つ巡回と、その循環を親に持つtailを用意する
    #     2: check_part_hierarchyを呼ぶ
    #     3: 循環が(x, y, z)の1件だけで、tailが含まれないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_cycle_with_tail_reports_only_cycle_members(self) -> None:
        parts = {
            "z": _part("z", "y", None),
            "y": _part("y", "x", None),
            "x": _part("x", "z", None),
            "tail": _part("tail", "y", None),
        }
        report = check_part_hierarchy(parts)
        self.assertEqual(report.cycles, (("x", "z", "y"),))
        self.assertEqual(report.missing_parents, ())

    # {
    #   責務: [test_result_does_not_depend_on_input_order: 辞書の挿入順を変えても検査結果が同じになることを確認する]
    #   処理: [
    #     1: 同じパーツを逆順に入れた辞書を作る
    #     2: 両方でcheck_part_hierarchyを呼ぶ
    #     3: 結果が等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_result_does_not_depend_on_input_order(self) -> None:
        parts = {
            "p": _part("p", "q", None),
            "q": _part("q", "p", None),
            "r": _part("r", "nope", None),
        }
        reversed_parts = dict(reversed(list(parts.items())))
        self.assertEqual(check_part_hierarchy(parts), check_part_hierarchy(reversed_parts))

    # {
    #   責務: [test_plan_excludes_locked_parts: ロックされたパーツが編集対象から除かれることを確認する]
    #   処理: [
    #     1: headをロックし、全パーツを対象にして計画を作る
    #     2: 編集対象にheadが含まれないことを確認する
    #     3: 除いたロック対象としてheadが記録されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_excludes_locked_parts(self) -> None:
        plan = plan_editable_parts(self._tree(), locked_ids={"head"})
        self.assertNotIn("head", plan.editable_ids)
        self.assertEqual(plan.skipped_locked_ids, ("head",))
        self.assertEqual(plan.editable_ids, ("body", "coat", "hair"))

    # {
    #   責務: [test_plan_limits_to_requested_ids: 対象idを指定した時に、その範囲だけで計画されることを確認する]
    #   処理: [
    #     1: hairとcoatを対象、coatをロックして計画を作る
    #     2: 編集対象がhairだけになることを確認する
    #     3: 対象外のheadやbodyは除いたロック対象にも入らないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_limits_to_requested_ids(self) -> None:
        plan = plan_editable_parts(
            self._tree(), locked_ids={"coat"}, requested_ids={"hair", "coat"}
        )
        self.assertEqual(plan.editable_ids, ("hair",))
        self.assertEqual(plan.skipped_locked_ids, ("coat",))

    # {
    #   責務: [test_plan_rejects_unknown_ids: 辞書に無いロックid・対象idを拒否することを確認する]
    #   処理: [
    #     1: 存在しないidをロックした場合にValueErrorになることを確認する
    #     2: 存在しないidを対象にした場合にValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_rejects_unknown_ids(self) -> None:
        with self.assertRaises(ValueError):
            plan_editable_parts(self._tree(), locked_ids={"ghost"})
        with self.assertRaises(ValueError):
            plan_editable_parts(self._tree(), locked_ids=set(), requested_ids={"ghost"})

    # {
    #   責務: [test_plan_rejects_broken_hierarchy: 親子関係が不正な辞書では計画を作らないことを確認する]
    #   処理: [
    #     1: 循環を含む辞書でplan_editable_partsを呼ぶ
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_rejects_broken_hierarchy(self) -> None:
        parts = {"a": _part("a", "b", None), "b": _part("b", "a", None)}
        with self.assertRaises(ValueError):
            plan_editable_parts(parts, locked_ids=set())

    # {
    #   責務: [test_replacement_mismatch_warns: 交換候補の境界頂点数が既存と違う時だけ警告されることを確認する]
    #   処理: [
    #     1: hairの境界8に対して候補9を、headの境界12に対して候補12を指定する
    #     2: check_replacement_boundariesを呼ぶ
    #     3: 不一致のhairだけ警告され、期待値と候補値が記録されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_replacement_mismatch_warns(self) -> None:
        warnings = check_replacement_boundaries(self._tree(), {"hair": 9, "head": 12})
        self.assertEqual(
            warnings,
            (BoundaryWarning(part_id="hair", expected_vertex_count=8, candidate_vertex_count=9),),
        )

    # {
    #   責務: [test_replacement_none_on_both_sides_is_skipped: 両方が未定義の境界は検査対象外になることを確認する]
    #   処理: [
    #     1: 境界が未定義の根bodyに、候補もNoneを指定する
    #     2: check_replacement_boundariesを呼ぶ
    #     3: 警告が空であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_replacement_none_on_both_sides_is_skipped(self) -> None:
        self.assertEqual(check_replacement_boundaries(self._tree(), {"body": None}), ())

    # {
    #   責務: [test_replacement_none_candidate_warns_when_expected_is_known: 既存境界があるのに候補が未定義の時は警告することを確認する]
    #   処理: [
    #     1: coatの境界20に対して候補Noneを指定する
    #     2: check_replacement_boundariesを呼ぶ
    #     3: 候補側がNoneの警告が1件出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_replacement_none_candidate_warns_when_expected_is_known(self) -> None:
        warnings = check_replacement_boundaries(self._tree(), {"coat": None})
        self.assertEqual(
            warnings,
            (
                BoundaryWarning(
                    part_id="coat", expected_vertex_count=20, candidate_vertex_count=None
                ),
            ),
        )

    # {
    #   責務: [test_replacement_rejects_unknown_part: 辞書に無いパーツを交換対象にした時に拒否することを確認する]
    #   処理: [
    #     1: 存在しないidを交換対象にしてcheck_replacement_boundariesを呼ぶ
    #     2: ValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_replacement_rejects_unknown_part(self) -> None:
        with self.assertRaises(ValueError):
            check_replacement_boundaries(self._tree(), {"ghost": 3})

    # {
    #   責務: [test_invalid_part_values_are_rejected: 必要キーの欠落や値の型・範囲の不正を拒否することを確認する]
    #   処理: [
    #     1: 必要キーが無いパーツ、idと辞書キーが不一致のパーツ、負の頂点数、bool型の頂点数をそれぞれ用意する
    #     2: check_part_hierarchyを呼ぶ
    #     3: いずれもValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_part_values_are_rejected(self) -> None:
        bad_inputs: list[dict[str, Any]] = [
            {"a": {"id": "a", "parent_id": None}},
            {"a": _part("b", None, None)},
            {"a": _part("a", None, -1)},
            {"a": _part("a", None, True)},
            {"a": _part("a", "", None)},
        ]
        for parts in bad_inputs:
            with self.subTest(parts=parts):
                with self.assertRaises(ValueError):
                    check_part_hierarchy(parts)


if __name__ == "__main__":
    unittest.main()
