"""Tests for the pure camera director geometry (camera distance, frame fit, and section timing)."""

import math
import unittest

from src.comfyui_support_tools.shared.camera_director_core import (
    FRAMING_CLOSE_UP,
    FRAMING_FACE,
    FRAMING_FULL_BODY,
    FRAMING_GROUP,
    FRAMING_MEDIUM,
    FRAMING_WIDE_STAGE,
    Section,
)
from src.comfyui_support_tools.shared.camera_director_geometry import (
    FRAMING_COVERAGE,
    allocate_section_timing,
    camera_distance_for_framing,
    framing_fits,
    plan_section_distances,
    visible_height,
)

FOV = 40.0
HEIGHT = 1.7


# {
# 責務: [ VisibleHeightTest: 視野の高さ計算の単体テストをまとめる ]
# フィールド: [ なし（unittest.TestCase を継承するテストの集まり） ]
# 処理: [ 1: テストケースをまとめて実行する ]
# }
class VisibleHeightTest(unittest.TestCase):
    # {
    # 責務: [ test_visible_height_matches_tangent_formula: 視野の高さが正接の式と一致することを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_visible_height_matches_tangent_formula(self) -> None:
        # 視野の高さは 2 × 距離 × tan(画角/2) で求まる
        expected = 2.0 * 10.0 * math.tan(math.radians(FOV) / 2.0)
        self.assertAlmostEqual(visible_height(10.0, FOV), expected)

    # {
    # 責務: [ test_visible_height_grows_with_distance: 距離が長いほど視野の高さが大きいことを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_visible_height_grows_with_distance(self) -> None:
        self.assertLess(visible_height(5.0, FOV), visible_height(10.0, FOV))

    # {
    # 責務: [ test_invalid_distance_or_fov_raises: 不正な距離・画角でValueErrorになることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_distance_or_fov_raises(self) -> None:
        for distance, fov in [
            (0, FOV),
            (-1.0, FOV),
            (math.nan, FOV),
            (True, FOV),
            (5.0, 0),
            (5.0, 180),
            (5.0, 90 * 3),
        ]:
            with self.subTest(distance=distance, fov=fov):
                with self.assertRaises(ValueError):
                    visible_height(distance, fov)


# {
# 責務: [ CameraDistanceForFramingTest: 構図ごとのカメラ距離計算の単体テストをまとめる ]
# フィールド: [ なし（unittest.TestCase を継承するテストの集まり） ]
# 処理: [ 1: テストケースをまとめて実行する ]
# }
class CameraDistanceForFramingTest(unittest.TestCase):
    # {
    # 責務: [ test_distance_makes_visible_height_equal_to_coverage: 求めた距離で視野の高さが構図の倍率に一致することを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_distance_makes_visible_height_equal_to_coverage(self) -> None:
        # 求めた距離では、視野の高さがちょうど 被写体の高さ × 倍率 になる
        for framing, coverage in FRAMING_COVERAGE.items():
            with self.subTest(framing=framing):
                distance = camera_distance_for_framing(framing, HEIGHT, FOV)
                self.assertAlmostEqual(visible_height(distance, FOV), HEIGHT * coverage)

    # {
    # 責務: [ test_tighter_framing_is_closer: 近接構図ほど距離が短いことを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_tighter_framing_is_closer(self) -> None:
        # 近接ほど距離が短い
        face = camera_distance_for_framing(FRAMING_FACE, HEIGHT, FOV)
        close = camera_distance_for_framing(FRAMING_CLOSE_UP, HEIGHT, FOV)
        medium = camera_distance_for_framing(FRAMING_MEDIUM, HEIGHT, FOV)
        full = camera_distance_for_framing(FRAMING_FULL_BODY, HEIGHT, FOV)
        wide = camera_distance_for_framing(FRAMING_WIDE_STAGE, HEIGHT, FOV)
        self.assertLess(face, close)
        self.assertLess(close, medium)
        self.assertLess(medium, full)
        self.assertLess(full, wide)

    # {
    # 責務: [ test_distance_scales_with_subject_height: 被写体の高さに比例して距離が変わることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_distance_scales_with_subject_height(self) -> None:
        # 被写体が2倍なら距離も2倍
        base = camera_distance_for_framing(FRAMING_MEDIUM, HEIGHT, FOV)
        doubled = camera_distance_for_framing(FRAMING_MEDIUM, HEIGHT * 2, FOV)
        self.assertAlmostEqual(doubled, base * 2)

    # {
    # 責務: [ test_invalid_arguments_raise: 不正な引数でValueErrorになることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_arguments_raise(self) -> None:
        cases = [
            ("unknown", HEIGHT, FOV),
            (FRAMING_MEDIUM, 0.0, FOV),
            (FRAMING_MEDIUM, math.inf, FOV),
            (FRAMING_MEDIUM, HEIGHT, 0.0),
            (FRAMING_MEDIUM, HEIGHT, 180.0),
        ]
        for framing, height, fov in cases:
            with self.subTest(framing=framing, height=height, fov=fov):
                with self.assertRaises(ValueError):
                    camera_distance_for_framing(framing, height, fov)


# {
# 責務: [ FramingFitsTest: 枠内検証の単体テストをまとめる ]
# フィールド: [ なし（unittest.TestCase を継承するテストの集まり） ]
# 処理: [ 1: テストケースをまとめて実行する ]
# }
class FramingFitsTest(unittest.TestCase):
    # {
    # 責務: [ test_computed_distance_fits_its_framing: 求めた距離がその構図に収まることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_computed_distance_fits_its_framing(self) -> None:
        # 構図用に求めた距離は、その構図に収まる
        for framing in FRAMING_COVERAGE:
            with self.subTest(framing=framing):
                distance = camera_distance_for_framing(framing, HEIGHT, FOV)
                self.assertTrue(framing_fits(distance, HEIGHT, FOV, framing))

    # {
    # 責務: [ test_far_camera_keeps_subject_in_frame_for_close_framing: 遠いカメラでも被写体が枠内に入ることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_far_camera_keeps_subject_in_frame_for_close_framing(self) -> None:
        # 遠いカメラでも被写体は視野に入る（検証は「被写体が収まるか」で、遠すぎる場合は弾かない）
        far = camera_distance_for_framing(FRAMING_WIDE_STAGE, HEIGHT, FOV)
        self.assertTrue(framing_fits(far, HEIGHT, FOV, FRAMING_FACE))

    # {
    # 責務: [ test_too_close_camera_fails_full_body: 近すぎるカメラが全身構図で枠外になることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_too_close_camera_fails_full_body(self) -> None:
        # 顔寄りの距離では、全身に必要な高さが視野に入らず、枠外になる
        close = camera_distance_for_framing(FRAMING_FACE, HEIGHT, FOV)
        self.assertFalse(framing_fits(close, HEIGHT, FOV, FRAMING_FULL_BODY))

    # {
    # 責務: [ test_invalid_arguments_raise: 不正な引数でValueErrorになることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_arguments_raise(self) -> None:
        with self.assertRaises(ValueError):
            framing_fits(5.0, HEIGHT, FOV, "unknown")
        with self.assertRaises(ValueError):
            framing_fits(0.0, HEIGHT, FOV, FRAMING_MEDIUM)
        with self.assertRaises(ValueError):
            framing_fits(5.0, -HEIGHT, FOV, FRAMING_MEDIUM)


# {
# 責務: [ AllocateSectionTimingTest: 秒単位の時間配分の単体テストをまとめる ]
# フィールド: [ なし（unittest.TestCase を継承するテストの集まり） ]
# 処理: [ 1: テストケースをまとめて実行する ]
# }
class AllocateSectionTimingTest(unittest.TestCase):
    # {
    # 責務: [ test_converts_frames_to_seconds: フレーム区間が秒へ正しく変換されることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_converts_frames_to_seconds(self) -> None:
        sections = [Section(0, 60, 0.1), Section(60, 150, 0.5), Section(150, 300, 0.9)]
        timings = allocate_section_timing(sections, fps=30.0, total_frames=300)
        self.assertEqual(len(timings), 3)
        self.assertAlmostEqual(timings[0].start_sec, 0.0)
        self.assertAlmostEqual(timings[0].end_sec, 2.0)
        self.assertAlmostEqual(timings[1].start_sec, 2.0)
        self.assertAlmostEqual(timings[1].end_sec, 5.0)
        self.assertAlmostEqual(timings[2].duration_sec, 5.0)

    # {
    # 責務: [ test_durations_sum_to_total_time: 区間長の合計が全長の秒数と一致することを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_durations_sum_to_total_time(self) -> None:
        # 隣接区間の合計は全長と一致する
        sections = [Section(0, 7, 0.0), Section(7, 20, 0.0), Section(20, 21, 0.0)]
        timings = allocate_section_timing(sections, fps=24.0, total_frames=21)
        self.assertAlmostEqual(sum(t.duration_sec for t in timings), 21 / 24.0)
        for previous, current in zip(timings, timings[1:], strict=False):
            self.assertAlmostEqual(previous.end_sec, current.start_sec)

    # {
    # 責務: [ test_empty_sections_return_empty_list: 空の区間列では空の結果になることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_sections_return_empty_list(self) -> None:
        self.assertEqual(allocate_section_timing([], fps=30.0, total_frames=0), [])

    # {
    # 責務: [ test_rejects_gap_overlap_and_wrong_total: 隙間・重なり・全長不一致を拒否することを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_gap_overlap_and_wrong_total(self) -> None:
        cases = [
            ([Section(1, 10, 0.0)], 10),  # 先頭が0から始まらない
            ([Section(0, 5, 0.0), Section(6, 10, 0.0)], 10),  # 隙間
            ([Section(0, 6, 0.0), Section(5, 10, 0.0)], 10),  # 重なり
            ([Section(0, 10, 0.0)], 12),  # 全長不一致
            ([Section(0, 0, 0.0)], 0),  # 空区間
            ([], 5),  # 空なのに全長が0以外
        ]
        for sections, total in cases:
            with self.subTest(sections=sections, total=total):
                with self.assertRaises(ValueError):
                    allocate_section_timing(sections, fps=30.0, total_frames=total)

    # {
    # 責務: [ test_rejects_invalid_fps_and_total: 不正なfpsと全フレーム数を拒否することを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rejects_invalid_fps_and_total(self) -> None:
        sections = [Section(0, 10, 0.0)]
        with self.assertRaises(ValueError):
            allocate_section_timing(sections, fps=0.0, total_frames=10)
        with self.assertRaises(ValueError):
            allocate_section_timing(sections, fps=30.0, total_frames=True)
        with self.assertRaises(ValueError):
            allocate_section_timing(sections, fps=30.0, total_frames=-1)


# {
# 責務: [ PlanSectionDistancesTest: 区間ごとのカメラ距離計算の単体テストをまとめる ]
# フィールド: [ なし（unittest.TestCase を継承するテストの集まり） ]
# 処理: [ 1: テストケースをまとめて実行する ]
# }
class PlanSectionDistancesTest(unittest.TestCase):
    # {
    # 責務: [ test_distances_follow_section_order: 区間の順序どおりに距離が並ぶことを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_distances_follow_section_order(self) -> None:
        sections = [Section(0, 10, 0.2), Section(10, 20, 0.9)]
        framings = [FRAMING_FULL_BODY, FRAMING_FACE]
        distances = plan_section_distances(sections, framings, HEIGHT, FOV)
        self.assertEqual(
            distances,
            [
                camera_distance_for_framing(FRAMING_FULL_BODY, HEIGHT, FOV),
                camera_distance_for_framing(FRAMING_FACE, HEIGHT, FOV),
            ],
        )

    # {
    # 責務: [ test_group_framing_is_accepted: 群れ構図を距離計算で扱えることを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_group_framing_is_accepted(self) -> None:
        sections = [Section(0, 10, 0.5)]
        distances = plan_section_distances(sections, [FRAMING_GROUP], HEIGHT, FOV)
        self.assertEqual(len(distances), 1)
        self.assertGreater(distances[0], 0)

    # {
    # 責務: [ test_mismatched_counts_and_bad_types_raise: 区間数の不一致や不正な型を拒否することを確認する ]
    # 処理: [ 1: テスト対象を準備する, 2: 期待する結果と照合する ]
    # 引数: [ self: 検証対象のテストケース ]
    # 戻り値: [ なし ]
    # }
    def test_mismatched_counts_and_bad_types_raise(self) -> None:
        sections = [Section(0, 10, 0.5)]
        with self.assertRaises(ValueError):
            plan_section_distances(sections, [FRAMING_MEDIUM, FRAMING_MEDIUM], HEIGHT, FOV)
        with self.assertRaises(ValueError):
            plan_section_distances([(0, 10)], [FRAMING_MEDIUM], HEIGHT, FOV)
        with self.assertRaises(ValueError):
            plan_section_distances(sections, ["unknown"], HEIGHT, FOV)


if __name__ == "__main__":
    unittest.main()
