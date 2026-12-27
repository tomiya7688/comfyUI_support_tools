"""Tests for the deterministic shape reconstruction core (hole detection, closed outline, candidates)."""

import dataclasses
import unittest

from src.comfyui_support_tools.shared.shape_reconstruction_core import (
    HoleRegion,
    MaskGrid,
    build_reconstruction_candidate,
    fill_holes,
    find_holes,
    is_closed_outline,
)


# {
# 責務: [ _mask_from_rows: テスト用に文字列の行からMaskGridを作る（#が前景、.が背景） ]
# 処理: [ 1: 各行の文字を真偽値に変換する, 2: 幅と高さを行の並びから求める, 3: MaskGridを作る ]
# 引数: [ rows: 同じ幅の文字列の行の列 ]
# 戻り値: [ MaskGrid: 作成したマスク ]
# }
def _mask_from_rows(rows: list[str]) -> MaskGrid:
    cells = tuple(ch == "#" for row in rows for ch in row)
    return MaskGrid(width=len(rows[0]), height=len(rows), cells=cells)


# 5x5の枠。中央3x3が背景の穴になる
_RING_5 = ["#####", "#...#", "#...#", "#...#", "#####"]
# 7x7で枠が画像内に閉じている。中央3x3が穴
_RING_7_CLOSED = [
    ".......",
    ".#####.",
    ".#...#.",
    ".#...#.",
    ".#...#.",
    ".#####.",
    ".......",
]


# {
# 責務: [ FindHolesTests: 穴の検出（find_holes）の振る舞いを検証する ]
# フィールド: [ なし ]
# }
class FindHolesTests(unittest.TestCase):
    # {
    # 責務: [ test_ring_has_one_hole_with_inner_cells: 枠の内側に1つの穴があり、そのセルが正しいことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ring_has_one_hole_with_inner_cells(self) -> None:
        holes = find_holes(_mask_from_rows(_RING_5))
        self.assertEqual(len(holes), 1)
        expected = tuple((x, y) for y in range(1, 4) for x in range(1, 4))
        self.assertEqual(holes[0].cells, expected)

    # {
    # 責務: [ test_open_c_shape_has_no_hole: 外周に繋がる開いたC字の背景は穴にならないことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_open_c_shape_has_no_hole(self) -> None:
        # 背景が右端の外周に繋がっているため穴ではない
        holes = find_holes(_mask_from_rows(["###", "#..", "###"]))
        self.assertEqual(holes, ())

    # {
    # 責務: [ test_multiple_holes_are_returned_in_scan_order: 複数の穴が走査順に返ることを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_multiple_holes_are_returned_in_scan_order(self) -> None:
        rows = [
            "#######",
            "#.#.#.#",
            "#######",
        ]
        holes = find_holes(_mask_from_rows(rows))
        self.assertEqual(
            holes,
            (
                HoleRegion(cells=((1, 1),)),
                HoleRegion(cells=((3, 1),)),
                HoleRegion(cells=((5, 1),)),
            ),
        )

    # {
    # 責務: [ test_empty_mask_has_no_holes: 空マスクに穴が無いことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_mask_has_no_holes(self) -> None:
        mask = _mask_from_rows(["...", "...", "..."])
        self.assertEqual(find_holes(mask), ())

    # {
    # 責務: [ test_full_mask_has_no_holes: 全前景のマスクに穴が無いことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_full_mask_has_no_holes(self) -> None:
        mask = _mask_from_rows(["###", "###", "###"])
        self.assertEqual(find_holes(mask), ())


# {
# 責務: [ ClosedOutlineTests: 外周の閉曲線判定（is_closed_outline）の振る舞いを検証する ]
# フィールド: [ なし ]
# }
class ClosedOutlineTests(unittest.TestCase):
    # {
    # 責務: [ test_enclosed_ring_is_closed: 画像内で閉じた枠が閉曲線と判定されることを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_enclosed_ring_is_closed(self) -> None:
        self.assertTrue(is_closed_outline(_mask_from_rows(_RING_7_CLOSED)))

    # {
    # 責務: [ test_ring_touching_border_is_not_closed: 外周に接する枠が閉曲線と判定されないことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ring_touching_border_is_not_closed(self) -> None:
        self.assertFalse(is_closed_outline(_mask_from_rows(_RING_5)))

    # {
    # 責務: [ test_empty_mask_is_not_closed: 空マスクが閉曲線と判定されないことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_mask_is_not_closed(self) -> None:
        self.assertFalse(is_closed_outline(_mask_from_rows(["...", "..."])))

    # {
    # 責務: [ test_two_separate_shapes_are_not_closed: 2つの離れた前景が1つの閉曲線と判定されないことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_two_separate_shapes_are_not_closed(self) -> None:
        rows = [
            ".......",
            ".#...#.",
            ".#...#.",
            ".......",
        ]
        self.assertFalse(is_closed_outline(_mask_from_rows(rows)))


# {
# 責務: [ FillAndCandidateTests: 穴の補完（fill_holes）と候補生成（build_reconstruction_candidate）を検証する ]
# フィールド: [ なし ]
# }
class FillAndCandidateTests(unittest.TestCase):
    # {
    # 責務: [ test_fill_holes_fills_ring_interior: 枠の穴を埋めると内側が前景になることを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_fill_holes_fills_ring_interior(self) -> None:
        filled = fill_holes(_mask_from_rows(_RING_5))
        self.assertEqual(filled.cells, _mask_from_rows(["#####"] * 5).cells)

    # {
    # 責務: [ test_fill_holes_does_not_change_input: 穴の補完が入力マスクを変更しないことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_fill_holes_does_not_change_input(self) -> None:
        mask = _mask_from_rows(_RING_5)
        original = mask.cells
        fill_holes(mask)
        self.assertEqual(mask.cells, original)

    # {
    # 責務: [ test_candidate_for_closed_ring: 閉じた枠の補完候補の穴・閉曲線判定・補完結果を検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_candidate_for_closed_ring(self) -> None:
        candidate = build_reconstruction_candidate(_mask_from_rows(_RING_7_CLOSED))
        self.assertEqual(len(candidate.holes), 1)
        self.assertTrue(candidate.closed_outline)
        self.assertTrue(candidate.mask.is_set(3, 3))

    # {
    # 責務: [ test_same_input_gives_same_candidate: 同じ入力から同じ補完候補が得られることを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_candidate(self) -> None:
        mask = _mask_from_rows(_RING_7_CLOSED)
        first = build_reconstruction_candidate(mask)
        second = build_reconstruction_candidate(mask)
        self.assertEqual(first, second)

    # {
    # 責務: [ test_empty_mask_candidate_is_unchanged: 空マスクの補完候補が変更されないことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_mask_candidate_is_unchanged(self) -> None:
        mask = _mask_from_rows(["...", "...", "..."])
        candidate = build_reconstruction_candidate(mask)
        self.assertEqual(candidate.holes, ())
        self.assertFalse(candidate.closed_outline)
        self.assertEqual(candidate.mask.cells, mask.cells)


# {
# 責務: [ MaskGridValidationTests: MaskGridの入力検証・不変性・is_setの振る舞いを検証する ]
# フィールド: [ なし ]
# }
class MaskGridValidationTests(unittest.TestCase):
    # {
    # 責務: [ test_non_bool_cell_is_rejected: bool以外のセルが拒否されることを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_bool_cell_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            MaskGrid(width=1, height=1, cells=(1,))  # type: ignore[arg-type]

    # {
    # 責務: [ test_wrong_cell_count_is_rejected: セル数が幅×高さと一致しない場合に拒否されることを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_wrong_cell_count_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            MaskGrid(width=2, height=2, cells=(True, False, True))

    # {
    # 責務: [ test_non_positive_size_is_rejected: 0以下の寸法が拒否されることを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_positive_size_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            MaskGrid(width=0, height=1, cells=())

    # {
    # 責務: [ test_mask_is_immutable: マスクの属性が変更できないことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_mask_is_immutable(self) -> None:
        mask = _mask_from_rows(["#"])
        with self.assertRaises(dataclasses.FrozenInstanceError):
            mask.width = 2  # type: ignore[misc]

    # {
    # 責務: [ test_is_set_outside_bounds_is_false: 範囲外の座標でis_setが偽を返すことを検証する ]
    # 処理: [ 1: テスト用のマスクや入力を作る, 2: 結果を期待値と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_is_set_outside_bounds_is_false(self) -> None:
        mask = _mask_from_rows(["#"])
        self.assertTrue(mask.is_set(0, 0))
        self.assertFalse(mask.is_set(-1, 0))
        self.assertFalse(mask.is_set(1, 0))


if __name__ == "__main__":
    unittest.main()
