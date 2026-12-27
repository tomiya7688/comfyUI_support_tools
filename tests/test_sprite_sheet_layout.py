"""Tests for the deterministic sprite sheet layout (direction, action, frame, cell size)."""

import unittest

from src.comfyui_support_tools.shared.sprite_sheet_layout import (
    MAX_FRAME_COUNT,
    SPRITE_ACTIONS,
    SpriteCell,
    SpriteSheetSpec,
    compute_sprite_sheet_layout,
    direction_names,
    validate_action_names,
    validate_direction_count,
    validate_frame_count,
)


# {
# 責務: [ _spec: テスト用に標準的な仕様を作る ]
# 処理: [ 1: 引数からSpriteSheetSpecを作る ]
# 引数: [ direction_count: 方向数, actions: 動作種別の列, frame_count: フレーム数, cell: セルサイズ（幅, 高さ） ]
# 戻り値: [ SpriteSheetSpec: 検証済みの仕様 ]
# }
def _spec(direction_count=4, actions=("walk",), frame_count=4, cell=(32, 32)) -> SpriteSheetSpec:
    return SpriteSheetSpec(
        direction_count=direction_count,
        actions=actions,
        frame_count=frame_count,
        cell_width=cell[0],
        cell_height=cell[1],
    )


# {
# 責務: [ DirectionTest: 方向数の検証と方向名の並びを検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 4・8方向の受理を確認する, 2: 不正な方向数の拒否を確認する, 3: 正規の方向名の並びを確認する ]
# }
class DirectionTest(unittest.TestCase):
    # {
    # 責務: [ test_four_and_eight_directions_are_allowed: 4方向と8方向が受け付けられることを検証する ]
    # 処理: [ 1: 4を検証する, 2: 8を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_four_and_eight_directions_are_allowed(self) -> None:
        validate_direction_count(4)
        validate_direction_count(8)

    # {
    # 責務: [ test_other_direction_counts_are_rejected: 4・8以外の方向数がValueErrorになることを検証する ]
    # 処理: [ 1: 不正な方向数を順に検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_other_direction_counts_are_rejected(self) -> None:
        for bad in (0, 1, 2, 3, 5, 6, 7, 9, 16):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_direction_count(bad)

    # {
    # 責務: [ test_bool_and_non_int_are_rejected: bool・非整数の方向数がValueErrorになることを検証する ]
    # 処理: [ 1: 不正な型の値を順に検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bool_and_non_int_are_rejected(self) -> None:
        for bad in (True, 4.0, "4", None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_direction_count(bad)  # type: ignore[arg-type]

    # {
    # 責務: [ test_direction_names_are_canonical_and_unique: 方向名が正規の順序で重複なく並ぶことを検証する ]
    # 処理: [ 1: 4方向の並びを確認する, 2: 8方向の並びと重複のないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_direction_names_are_canonical_and_unique(self) -> None:
        self.assertEqual(direction_names(4), ("down", "left", "right", "up"))
        self.assertEqual(
            direction_names(8),
            (
                "down",
                "down_left",
                "left",
                "up_left",
                "up",
                "up_right",
                "right",
                "down_right",
            ),
        )
        self.assertEqual(len(set(direction_names(8))), 8)


# {
# 責務: [ ActionTest: 動作種別の検証を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 許容される動作の受理を確認する, 2: 空・未知・重複の拒否を確認する ]
# }
class ActionTest(unittest.TestCase):
    # {
    # 責務: [ test_known_actions_are_accepted: 許容集合の動作が受け付けられることを検証する ]
    # 処理: [ 1: 全動作の並びを検証する, 2: 一部の並びを検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_known_actions_are_accepted(self) -> None:
        validate_action_names(SPRITE_ACTIONS)
        validate_action_names(("walk", "attack"))

    # {
    # 責務: [ test_empty_actions_are_rejected: 空の動作種別がValueErrorになることを検証する ]
    # 処理: [ 1: 空の並びを検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_actions_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            validate_action_names(())

    # {
    # 責務: [ test_unknown_action_is_rejected: 未知の動作種別がValueErrorになることを検証する ]
    # 処理: [ 1: 未知の動作を含む並びを検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_unknown_action_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            validate_action_names(("walk", "dance"))

    # {
    # 責務: [ test_duplicate_actions_are_rejected: 重複した動作種別がValueErrorになることを検証する ]
    # 処理: [ 1: 重複を含む並びを検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_actions_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            validate_action_names(("walk", "walk"))


# {
# 責務: [ FrameCountTest: フレーム数の検証を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 範囲の境界の受理を確認する, 2: 範囲外の拒否を確認する, 3: boolの拒否を確認する ]
# }
class FrameCountTest(unittest.TestCase):
    # {
    # 責務: [ test_range_bounds_are_inclusive: 1と最大値が受け付けられることを検証する ]
    # 処理: [ 1: 下限を検証する, 2: 上限を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_range_bounds_are_inclusive(self) -> None:
        validate_frame_count(1)
        validate_frame_count(MAX_FRAME_COUNT)

    # {
    # 責務: [ test_out_of_range_is_rejected: 範囲外のフレーム数がValueErrorになることを検証する ]
    # 処理: [ 1: 範囲外の値を順に検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_out_of_range_is_rejected(self) -> None:
        for bad in (0, -1, MAX_FRAME_COUNT + 1):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_frame_count(bad)

    # {
    # 責務: [ test_bool_is_rejected: boolのフレーム数がValueErrorになることを検証する ]
    # 処理: [ 1: Trueを検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bool_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            validate_frame_count(True)

    # {
    # 責務: [ test_non_int_frame_count_is_rejected: float・文字列のフレーム数がValueErrorになることを検証する ]
    # 処理: [ 1: float・文字列の値を順に検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_int_frame_count_is_rejected(self) -> None:
        for bad in (4.0, 1.5, "4"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_frame_count(bad)  # type: ignore[arg-type]


# {
# 責務: [ SpecTest: SpriteSheetSpecの生成時検証を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: セルサイズの既存検証の再利用を確認する, 2: 動作種別のtuple化を確認する, 3: 不正な仕様の拒否を確認する ]
# }
class SpecTest(unittest.TestCase):
    # {
    # 責務: [ test_cell_size_uses_shared_grid_validation: セルサイズの範囲外がValueErrorになることを検証する ]
    # 処理: [ 1: 幅が下限未満の場合を確認する, 2: 高さが上限超の場合を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_cell_size_uses_shared_grid_validation(self) -> None:
        # 8未満・256超は既存のvalidate_grid_sizeで拒否される
        with self.assertRaises(ValueError):
            _spec(cell=(4, 32))
        with self.assertRaises(ValueError):
            _spec(cell=(32, 512))

    # {
    # 責務: [ test_spec_normalizes_actions_to_tuple: 動作種別の列がtupleに変換されることを検証する ]
    # 処理: [ 1: リストで仕様を作る, 2: 動作種別がtupleであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_spec_normalizes_actions_to_tuple(self) -> None:
        spec = SpriteSheetSpec(
            direction_count=4,
            actions=["walk", "attack"],  # type: ignore[arg-type]
            frame_count=2,
            cell_width=16,
            cell_height=16,
        )
        self.assertEqual(spec.actions, ("walk", "attack"))

    # {
    # 責務: [ test_invalid_spec_is_rejected_at_construction: 不正な仕様が生成時にValueErrorになることを検証する ]
    # 処理: [ 1: 方向数の不正を確認する, 2: 動作の空を確認する, 3: フレーム数の不正を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_spec_is_rejected_at_construction(self) -> None:
        with self.assertRaises(ValueError):
            _spec(direction_count=6)
        with self.assertRaises(ValueError):
            _spec(actions=())
        with self.assertRaises(ValueError):
            _spec(frame_count=0)

    # {
    # 責務: [ test_non_iterable_actions_are_rejected_as_value_error: 反復不可の動作種別がTypeErrorでなくValueErrorになることを検証する ]
    # 処理: [ 1: Noneと整数の動作種別を順に生成する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_iterable_actions_are_rejected_as_value_error(self) -> None:
        for bad in (None, 5):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _spec(actions=bad)  # type: ignore[arg-type]

    # {
    # 責務: [ test_non_int_frame_count_in_spec_is_rejected: 生成時のfloat・文字列のフレーム数がValueErrorになることを検証する ]
    # 処理: [ 1: float・文字列のフレーム数で仕様を生成する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_non_int_frame_count_in_spec_is_rejected(self) -> None:
        for bad in (4.0, "4"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _spec(frame_count=bad)  # type: ignore[arg-type]


# {
# 責務: [ LayoutTest: セル座標の列とシート全体サイズの計算を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 4方向の座標を確認する, 2: 8方向・複数動作の行番号を確認する, 3: 非重複と全域被覆を確認する, 4: 決定性と動作順序を確認する ]
# }
class LayoutTest(unittest.TestCase):
    # {
    # 責務: [ test_four_direction_walk_layout: 4方向・1動作のシートの座標とサイズを検証する ]
    # 処理: [ 1: シートサイズを確認する, 2: 先頭と2行目のセル座標を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_four_direction_walk_layout(self) -> None:
        layout = compute_sprite_sheet_layout(_spec(4, ("walk",), 3, (16, 24)))
        # 1動作×4方向の4行、3フレームの列
        self.assertEqual(layout.sheet_width, 3 * 16)
        self.assertEqual(layout.sheet_height, 4 * 24)
        self.assertEqual(len(layout.cells), 1 * 4 * 3)
        self.assertEqual(layout.cells[0], SpriteCell("down", "walk", 0, 0, 0, 16, 24))
        self.assertEqual(layout.cells[2], SpriteCell("down", "walk", 2, 32, 0, 16, 24))
        # 2行目は left の先頭フレーム
        self.assertEqual(layout.cells[3], SpriteCell("left", "walk", 0, 0, 24, 16, 24))

    # {
    # 責務: [ test_eight_direction_multi_action_layout: 8方向・複数動作の行番号と座標を検証する ]
    # 処理: [ 1: シートサイズを確認する, 2: attackの先頭行の番号と座標を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_eight_direction_multi_action_layout(self) -> None:
        layout = compute_sprite_sheet_layout(_spec(8, ("idle", "attack"), 2, (8, 8)))
        # 2動作×8方向=16行、2フレーム
        self.assertEqual(layout.sheet_width, 2 * 8)
        self.assertEqual(layout.sheet_height, 16 * 8)
        self.assertEqual(len(layout.cells), 2 * 8 * 2)
        # attack の先頭行は行番号8（idleの8方向の後）
        attack_first = layout.cells[8 * 2]
        self.assertEqual(attack_first.action, "attack")
        self.assertEqual(attack_first.direction, "down")
        self.assertEqual(attack_first.y, 8 * 8)

    # {
    # 責務: [ test_cells_do_not_overlap_and_fill_sheet: セルがシート内に収まり重ならず全域を覆うことを検証する ]
    # 処理: [ 1: 各セルがシート内に収まることを確認する, 2: 左上座標が重複しないことを確認する, 3: セル数が格子数と一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_cells_do_not_overlap_and_fill_sheet(self) -> None:
        layout = compute_sprite_sheet_layout(_spec(8, ("walk", "run", "hurt"), 5, (32, 16)))
        seen = set()
        for cell in layout.cells:
            self.assertGreaterEqual(cell.x, 0)
            self.assertGreaterEqual(cell.y, 0)
            self.assertLessEqual(cell.x + cell.width, layout.sheet_width)
            self.assertLessEqual(cell.y + cell.height, layout.sheet_height)
            key = (cell.x, cell.y)
            self.assertNotIn(key, seen)
            seen.add(key)
        self.assertEqual(len(seen), layout.sheet_width // 32 * (layout.sheet_height // 16))

    # {
    # 責務: [ test_layout_is_deterministic: 同じ仕様から同じ結果が得られることを検証する ]
    # 処理: [ 1: 同じ仕様で2回計算する, 2: 結果が一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_layout_is_deterministic(self) -> None:
        spec = _spec(8, ("walk", "attack"), 6, (48, 48))
        self.assertEqual(compute_sprite_sheet_layout(spec), compute_sprite_sheet_layout(spec))

    # {
    # 責務: [ test_action_order_is_preserved: 指定した動作順が行の順序になることを検証する ]
    # 処理: [ 1: 先頭4行の動作を確認する, 2: 後続4行の動作を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_action_order_is_preserved(self) -> None:
        layout = compute_sprite_sheet_layout(_spec(4, ("attack", "walk"), 1, (8, 8)))
        self.assertEqual([c.action for c in layout.cells[:4]], ["attack"] * 4)
        self.assertEqual([c.action for c in layout.cells[4:]], ["walk"] * 4)


if __name__ == "__main__":
    unittest.main()
