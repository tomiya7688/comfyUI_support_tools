"""Tests for the deterministic sprite sheet frame timing and row assignment (stage 2)."""

import unittest

from src.comfyui_support_tools.shared.sprite_sheet_layout import (
    SpriteSheetSpec,
    compute_sprite_sheet_layout,
)
from src.comfyui_support_tools.shared.sprite_sheet_timing import (
    MAX_ACTION_DURATION_MS,
    MIN_FRAME_DURATION_MS,
    compute_action_timelines,
    distribute_frame_durations,
    expected_row_assignment,
    validate_row_assignment,
    validate_total_duration_ms,
)


# {
# 責務: [ _spec: テスト用に標準的な仕様を作る ]
# 処理: [ 1: 引数からSpriteSheetSpecを作る ]
# 引数: [ direction_count: 方向数, actions: 動作種別の列, frame_count: フレーム数 ]
# 戻り値: [ SpriteSheetSpec: 検証済みの仕様（セルサイズは32×32） ]
# }
def _spec(direction_count=4, actions=("walk",), frame_count=4) -> SpriteSheetSpec:
    return SpriteSheetSpec(
        direction_count=direction_count,
        actions=actions,
        frame_count=frame_count,
        cell_width=32,
        cell_height=32,
    )


# {
# 責務: [ FrameDurationTest: フレームごとの時間配分の合計・差・境界を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 合計が総時間に一致することを確認する, 2: 差が1ms以内で余りが先頭に載ることを確認する, 3: 境界値と不正値を確認する ]
# }
class FrameDurationTest(unittest.TestCase):
    # {
    # 責務: [ test_durations_sum_to_total_and_differ_by_at_most_one: 配分の合計が総時間に一致し各値の差が1ms以内であることを検証する ]
    # 処理: [ 1: 割り切れない組を含む複数の入力を配分する, 2: 合計と最大最小差を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_durations_sum_to_total_and_differ_by_at_most_one(self) -> None:
        for frame_count, total in ((1, 1), (3, 100), (4, 1000), (7, 999), (32, 1234)):
            with self.subTest(frame_count=frame_count, total=total):
                durations = distribute_frame_durations(frame_count, total)
                self.assertEqual(len(durations), frame_count)
                self.assertEqual(sum(durations), total)
                self.assertLessEqual(max(durations) - min(durations), 1)

    # {
    # 責務: [ test_remainder_goes_to_leading_frames: 余りの1msが先頭のフレームから順に加えられることを検証する ]
    # 処理: [ 1: 10msを4フレームへ配分する, 2: 先頭2フレームだけ3msになることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_remainder_goes_to_leading_frames(self) -> None:
        self.assertEqual(distribute_frame_durations(4, 10), (3, 3, 2, 2))

    # {
    # 責務: [ test_exact_division_is_uniform: 割り切れる場合に全フレームが同じ時間になることを検証する ]
    # 処理: [ 1: 400msを4フレームへ配分する, 2: 全て100msであることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_exact_division_is_uniform(self) -> None:
        self.assertEqual(distribute_frame_durations(4, 400), (100, 100, 100, 100))

    # {
    # 責務: [ test_total_bounds_are_enforced: 総時間の最小（フレーム数×最小時間）と最大の境界を検証する ]
    # 処理: [ 1: 最小ちょうどと最大ちょうどを受理する, 2: 最小未満と最大超過を拒否する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_total_bounds_are_enforced(self) -> None:
        validate_total_duration_ms(4 * MIN_FRAME_DURATION_MS, 4)
        validate_total_duration_ms(MAX_ACTION_DURATION_MS, 4)
        with self.assertRaises(ValueError):
            validate_total_duration_ms(4 * MIN_FRAME_DURATION_MS - 1, 4)
        with self.assertRaises(ValueError):
            validate_total_duration_ms(MAX_ACTION_DURATION_MS + 1, 4)

    # {
    # 責務: [ test_bool_and_non_int_total_are_rejected: bool・非整数の総時間がValueErrorになることを検証する ]
    # 処理: [ 1: 不正な型の値を順に検証する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_bool_and_non_int_total_are_rejected(self) -> None:
        for bad in (True, 100.0, "100", None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_total_duration_ms(bad, 4)  # type: ignore[arg-type]

    # {
    # 責務: [ test_invalid_frame_count_is_rejected: フレーム数が範囲外の場合に配分がValueErrorになることを検証する ]
    # 処理: [ 1: フレーム数0と33を順に配分する, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_frame_count_is_rejected(self) -> None:
        for bad in (0, 33):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                distribute_frame_durations(bad, 100)


# {
# 責務: [ ActionTimelineTest: 動作ごとの時間配分と開始時刻、対応表の過不足を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 開始時刻の累計を確認する, 2: 仕様の動作順に並ぶことを確認する, 3: 対応表の過不足を確認する ]
# }
class ActionTimelineTest(unittest.TestCase):
    # {
    # 責務: [ test_start_times_are_cumulative_per_action: 各フレームの開始時刻が先頭からの累計になることを検証する ]
    # 処理: [ 1: walkを100msで4フレームに配分する, 2: 開始時刻と表示時間の対応を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_start_times_are_cumulative_per_action(self) -> None:
        timelines = compute_action_timelines(_spec(actions=("walk",)), {"walk": 100})
        frames = timelines[0].frames
        self.assertEqual([f.start_ms for f in frames], [0, 25, 50, 75])
        self.assertEqual([f.duration_ms for f in frames], [25, 25, 25, 25])
        self.assertEqual(timelines[0].total_ms, 100)

    # {
    # 責務: [ test_timelines_follow_spec_action_order: 結果が仕様の動作順に並び、動作ごとに独立した時間を持つことを検証する ]
    # 処理: [ 1: 2動作を異なる総時間で配分する, 2: 動作順と各総時間の一致を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_timelines_follow_spec_action_order(self) -> None:
        spec = _spec(actions=("attack", "idle"), frame_count=2)
        timelines = compute_action_timelines(spec, {"idle": 500, "attack": 90})
        self.assertEqual([t.action for t in timelines], ["attack", "idle"])
        self.assertEqual([t.total_ms for t in timelines], [90, 500])
        self.assertEqual(sum(f.duration_ms for f in timelines[1].frames), 500)

    # {
    # 責務: [ test_mismatched_action_keys_are_rejected: 対応表の不足と余分な動作がValueErrorになることを検証する ]
    # 処理: [ 1: 不足の対応表を検証する, 2: 余分な動作を含む対応表を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_mismatched_action_keys_are_rejected(self) -> None:
        spec = _spec(actions=("walk", "run"))
        with self.assertRaises(ValueError):
            compute_action_timelines(spec, {"walk": 100})
        with self.assertRaises(ValueError):
            compute_action_timelines(spec, {"walk": 100, "run": 100, "idle": 100})


# {
# 責務: [ RowAssignmentTest: (動作, 方向)から行番号への対応表の生成と検証、およびレイアウトとの整合を検証する ]
# フィールド: [ なし ]
# 処理: [ 1: 正規の対応表が連番になることを確認する, 2: 不正な対応表の拒否を確認する, 3: レイアウトのセルy座標と対応表が一致することを確認する ]
# }
class RowAssignmentTest(unittest.TestCase):
    # {
    # 責務: [ test_expected_assignment_is_sequential_per_action_and_direction: 正規の対応表が動作順・方向順の連番になることを検証する ]
    # 処理: [ 1: 2動作×4方向の対応表を生成する, 2: 先頭と末尾の行番号と件数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_expected_assignment_is_sequential_per_action_and_direction(self) -> None:
        assignment = expected_row_assignment(_spec(actions=("idle", "walk")))
        self.assertEqual(len(assignment), 8)
        self.assertEqual(assignment[("idle", "down")], 0)
        self.assertEqual(assignment[("idle", "up")], 3)
        self.assertEqual(assignment[("walk", "down")], 4)
        self.assertEqual(assignment[("walk", "up")], 7)
        validate_row_assignment(_spec(actions=("idle", "walk")), assignment)

    # {
    # 責務: [ test_valid_eight_direction_assignment_is_accepted: 8方向の正規の対応表が受理されることを検証する ]
    # 処理: [ 1: 8方向の正規の対応表を生成する, 2: 検証が例外なく通ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_valid_eight_direction_assignment_is_accepted(self) -> None:
        spec = _spec(direction_count=8, actions=("walk", "attack"))
        validate_row_assignment(spec, expected_row_assignment(spec))

    # {
    # 責務: [ test_missing_or_extra_pairs_are_rejected: 組の欠落と仕様外の組がValueErrorになることを検証する ]
    # 処理: [ 1: 1組欠けた対応表を検証する, 2: 仕様外の方向を含む対応表を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_missing_or_extra_pairs_are_rejected(self) -> None:
        spec = _spec(actions=("walk",))
        missing = expected_row_assignment(spec)
        del missing[("walk", "up")]
        with self.assertRaises(ValueError):
            validate_row_assignment(spec, missing)
        extra = expected_row_assignment(spec)
        extra[("walk", "down_left")] = 4
        with self.assertRaises(ValueError):
            validate_row_assignment(spec, extra)

    # {
    # 責務: [ test_duplicate_or_gapped_rows_are_rejected: 行番号の重複・欠番・非整数がValueErrorになることを検証する ]
    # 処理: [ 1: 重複する行番号を検証する, 2: 0から始まらない連番を検証する, 3: bool型の行番号を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_duplicate_or_gapped_rows_are_rejected(self) -> None:
        spec = _spec(actions=("walk",))
        duplicated = expected_row_assignment(spec)
        duplicated[("walk", "up")] = duplicated[("walk", "down")]
        with self.assertRaises(ValueError):
            validate_row_assignment(spec, duplicated)
        gapped = {key: row + 1 for key, row in expected_row_assignment(spec).items()}
        with self.assertRaises(ValueError):
            validate_row_assignment(spec, gapped)
        boolean = expected_row_assignment(spec)
        boolean[("walk", "up")] = True  # type: ignore[assignment]
        with self.assertRaises(ValueError):
            validate_row_assignment(spec, boolean)

    # {
    # 責務: [ test_assignment_matches_layout_row_positions: 対応表の行番号がレイアウトのセルy座標と一致することを検証する ]
    # 処理: [ 1: 2動作×8方向の仕様でレイアウトを求める, 2: 各セルのy座標を行番号×高さとして対応表と比較する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_assignment_matches_layout_row_positions(self) -> None:
        spec = _spec(direction_count=8, actions=("walk", "attack"))
        assignment = expected_row_assignment(spec)
        layout = compute_sprite_sheet_layout(spec)
        for cell in layout.cells:
            row = assignment[(cell.action, cell.direction)]
            self.assertEqual(cell.y, row * cell.height)


if __name__ == "__main__":
    unittest.main()
