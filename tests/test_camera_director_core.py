"""Tests for the pure camera director core (section split and framing decision)."""

import math
import unittest
from itertools import pairwise

from src.comfyui_support_tools.shared.camera_director_core import (
    FACE_INTENSITY_THRESHOLD,
    FRAMING_CLOSE_UP,
    FRAMING_FACE,
    FRAMING_FULL_BODY,
    FRAMING_GROUP,
    FRAMING_MEDIUM,
    FRAMING_WIDE_STAGE,
    LOW_INTENSITY_THRESHOLD,
    STYLE_BASE_FRAMING,
    STYLE_CALM,
    STYLE_CINEMATIC,
    STYLE_CLOSE_UP_HEAVY,
    STYLE_CUTE,
    STYLE_DRAMATIC,
    STYLE_ENERGETIC,
    STYLE_IDOL,
    STYLE_STAGE_FIXED,
    STYLE_WIDE_SHOT_HEAVY,
    Section,
    decide_framing,
    split_sections,
)


# {
# 責務: [ _assert_cover: 区間列が0から全長までを隙間なく覆い、長さが範囲内かを検証する ]
# 処理: [ 1: 先頭が0で末尾が全長かを確認する, 2: 隣接区間が連続しているかを確認する, 3: 各区間の長さが範囲内かを確認する ]
# 引数: [ test: テストケース, sections: 検証する区間列, total: 全フレーム数, min_frames: 最小長, max_frames: 最大長 ]
# 戻り値: [ なし ]
# }
def _assert_cover(test, sections, total, min_frames, max_frames):
    test.assertEqual(sections[0].start, 0)
    test.assertEqual(sections[-1].end, total)
    for previous, current in pairwise(sections):
        test.assertEqual(previous.end, current.start)
    for section in sections:
        length = section.end - section.start
        test.assertGreaterEqual(length, min_frames)
        test.assertLessEqual(length, max_frames)


# {
# 責務: [ _pseudo_levels: 決定的な擬似的な動きの強さ列を作る ]
# 処理: [ 1: 正弦波と周期の組み合わせで0以上の値を作る ]
# 引数: [ total: 作成するフレーム数 ]
# 戻り値: [ list[float]: 0以上の決定的な数値列 ]
# }
def _pseudo_levels(total):
    return [abs(math.sin(i * 0.37) + 0.5 * math.sin(i * 0.05)) for i in range(total)]


# {
# 責務: [ SplitSectionsTest: split_sectionsの区間分割と入力検証を確認する ]
# フィールド: [ なし ]
# }
class SplitSectionsTest(unittest.TestCase):
    # {
    # 責務: [ test_step_change_is_cut_at_the_step: 強度が急に変わる位置で境界が1つ入ることを確認する ]
    # 処理: [ 1: 0の区間と1の区間からなる入力を分割する, 2: 段差の位置で2区間になることを確認する, 3: 各区間の平均値を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_step_change_is_cut_at_the_step(self):
        levels = [0.0] * 30 + [1.0] * 30
        sections = split_sections(levels, min_frames=5, max_frames=100, change_threshold=0.5)
        self.assertEqual(
            sections,
            [
                Section(start=0, end=30, mean_level=0.0),
                Section(start=30, end=60, mean_level=1.0),
            ],
        )

    # {
    # 責務: [ test_constant_input_is_split_only_by_max_length: 変化が無い入力は最大長による等分だけで分けられることを確認する ]
    # 処理: [ 1: 一定値の入力を分割する, 2: 全長40・最大長20で2区間になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_constant_input_is_split_only_by_max_length(self):
        sections = split_sections([0.7] * 40, min_frames=4, max_frames=20, change_threshold=0.1)
        self.assertEqual([(s.start, s.end) for s in sections], [(0, 20), (20, 40)])
        _assert_cover(self, sections, 40, 4, 20)

    # {
    # 責務: [ test_sections_respect_min_and_max_for_varied_input: 変化の多い入力でも全区間が最小長と最大長を満たすことを確認する ]
    # 処理: [ 1: 擬似的な入力を複数の条件で分割する, 2: 各結果が連続して全長を覆うことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_sections_respect_min_and_max_for_varied_input(self):
        levels = _pseudo_levels(500)
        for min_frames, max_frames, threshold in ((8, 40, 0.0), (5, 12, 0.2), (10, 25, 0.05)):
            with self.subTest(min_frames=min_frames, max_frames=max_frames, threshold=threshold):
                sections = split_sections(levels, min_frames, max_frames, threshold)
                _assert_cover(self, sections, len(levels), min_frames, max_frames)

    # {
    # 責務: [ test_same_input_gives_same_result: 同じ入力から常に同じ区間が得られることを確認する ]
    # 処理: [ 1: 同じ入力を2回分割する, 2: 結果が一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_result(self):
        levels = _pseudo_levels(300)
        first = split_sections(levels, 6, 30, 0.1)
        second = split_sections(levels, 6, 30, 0.1)
        self.assertEqual(first, second)

    # {
    # 責務: [ test_empty_input_returns_no_sections: 空の入力には区間が無いことを確認する ]
    # 処理: [ 1: 空リストを分割する, 2: 空リストが返ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_input_returns_no_sections(self):
        self.assertEqual(split_sections([], 4, 20, 0.1), [])

    # {
    # 責務: [ test_input_shorter_than_min_is_one_section: 全長が最小長未満なら1区間にまとめられることを確認する ]
    # 処理: [ 1: 短い入力を分割する, 2: 全長の1区間になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_input_shorter_than_min_is_one_section(self):
        sections = split_sections(
            [0.1, 0.9, 0.2], min_frames=8, max_frames=20, change_threshold=0.0
        )
        self.assertEqual(len(sections), 1)
        self.assertEqual((sections[0].start, sections[0].end), (0, 3))
        self.assertAlmostEqual(sections[0].mean_level, 0.4)

    # {
    # 責務: [ test_invalid_arguments_are_rejected: 不正な引数が ValueError になることを確認する ]
    # 処理: [ 1: 各不正入力を分割して例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_arguments_are_rejected(self):
        cases = [
            ([0.1, -0.2], 2, 4, 0.0),
            ([0.1, float("nan")], 2, 4, 0.0),
            ([0.1, True], 2, 4, 0.0),
            ([0.1] * 10, 0, 4, 0.0),
            ([0.1] * 10, 2.0, 4, 0.0),
            ([0.1] * 10, 3, 5, 0.0),
            ([0.1] * 10, 2, 4, -1.0),
            ([0.1] * 10, 2, 4, float("inf")),
        ]
        for levels, min_frames, max_frames, threshold in cases:
            with self.subTest(levels=levels, min_frames=min_frames, max_frames=max_frames):
                with self.assertRaises(ValueError):
                    split_sections(levels, min_frames, max_frames, threshold)

    # {
    # 責務: [ test_huge_int_is_rejected_as_value_error: float変換できない巨大な整数がOverflowErrorではなくValueErrorになることを確認する ]
    # 処理: [ 1: 巨大な整数の入力値で分割して ValueError を確認する, 2: 巨大な整数の変化閾値で分割して ValueError を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_huge_int_is_rejected_as_value_error(self):
        with self.assertRaises(ValueError):
            split_sections([10**400] * 10, 2, 4, 0.0)
        with self.assertRaises(ValueError):
            split_sections([0.1] * 10, 2, 4, 10**400)

    # {
    # 責務: [ test_cumulative_overflow_is_rejected: 有限な入力でも累積和が有限に収まらない場合にValueErrorになることを確認する ]
    # 処理: [ 1: 有限だが合計が浮動小数点数の範囲を超える入力で分割して ValueError を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_cumulative_overflow_is_rejected(self):
        with self.assertRaises(ValueError):
            split_sections([1e308] * 4, 2, 4, 0.0)


# {
# 責務: [ DecideFramingTest: decide_framingの構図決定規則を確認する ]
# フィールド: [ なし ]
# }
class DecideFramingTest(unittest.TestCase):
    # {
    # 責務: [ test_base_framing_for_regular_section: 重要でない単独被写体の区間が各スタイルの基本構図になることを確認する ]
    # 処理: [ 1: 中程度の強度で各スタイルを判定する, 2: 基本構図対応表と一致することを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_base_framing_for_regular_section(self):
        for style, expected in STYLE_BASE_FRAMING.items():
            with self.subTest(style=style):
                self.assertEqual(decide_framing(style, 0.5, 1, False), expected)
        self.assertEqual(STYLE_BASE_FRAMING[STYLE_IDOL], FRAMING_MEDIUM)
        self.assertEqual(STYLE_BASE_FRAMING[STYLE_ENERGETIC], FRAMING_FULL_BODY)
        self.assertEqual(STYLE_BASE_FRAMING[STYLE_DRAMATIC], FRAMING_CLOSE_UP)

    # {
    # 責務: [ test_stage_fixed_is_always_wide: 固定カメラは人数・重要度によらず広域構図になることを確認する ]
    # 処理: [ 1: 人数・重要度を変えて判定する, 2: 常に広域構図になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_stage_fixed_is_always_wide(self):
        for count, is_key in ((1, False), (1, True), (2, True), (4, False)):
            with self.subTest(count=count, is_key=is_key):
                self.assertEqual(
                    decide_framing(STYLE_STAGE_FIXED, 0.9, count, is_key),
                    FRAMING_WIDE_STAGE,
                )

    # {
    # 責務: [ test_many_subjects_use_group: 3人以上の区間が群れ構図になることを確認する ]
    # 処理: [ 1: 人数3で重要・非重要の両方を判定する, 2: 群れ構図になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_many_subjects_use_group(self):
        self.assertEqual(decide_framing(STYLE_CLOSE_UP_HEAVY, 0.9, 3, False), FRAMING_GROUP)
        self.assertEqual(decide_framing(STYLE_CLOSE_UP_HEAVY, 0.9, 3, True), FRAMING_GROUP)

    # {
    # 責務: [ test_key_section_promotes_to_closer_framing: 重要区間が近接構図へ上がることを確認する ]
    # 処理: [ 1: 単独被写体の高強度・中強度の重要区間を判定する, 2: 広域スタイルの重要区間を判定する, 3: 2人の重要区間を判定する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_key_section_promotes_to_closer_framing(self):
        self.assertEqual(decide_framing(STYLE_IDOL, 0.9, 1, True), FRAMING_FACE)
        self.assertEqual(decide_framing(STYLE_IDOL, 0.5, 1, True), FRAMING_CLOSE_UP)
        self.assertEqual(decide_framing(STYLE_WIDE_SHOT_HEAVY, 0.5, 1, True), FRAMING_FULL_BODY)
        self.assertEqual(decide_framing(STYLE_CALM, 0.5, 2, True), FRAMING_MEDIUM)

    # {
    # 責務: [ test_regular_close_up_is_lowered_for_pairs_and_weak_motion: 重要でない近接構図が中景へ下がる条件を確認する ]
    # 処理: [ 1: 2人の近接スタイルを判定する, 2: 弱い動きの近接スタイルを判定する, 3: 十分な強度の単独近接は維持されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_regular_close_up_is_lowered_for_pairs_and_weak_motion(self):
        self.assertEqual(decide_framing(STYLE_DRAMATIC, 0.5, 2, False), FRAMING_MEDIUM)
        self.assertEqual(decide_framing(STYLE_DRAMATIC, 0.1, 1, False), FRAMING_MEDIUM)
        self.assertEqual(decide_framing(STYLE_DRAMATIC, 0.5, 1, False), FRAMING_CLOSE_UP)

    # {
    # 責務: [ test_intensity_boundaries: 強度の境界値（0.3と0.8）の前後で構図が切り替わることを確認する ]
    # 処理: [ 1: 重要な単独被写体で0.8と、その直前の値を判定する, 2: 重要でない近接構図で0.3と、その直前の値を判定する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_intensity_boundaries(self):
        below_face = math.nextafter(FACE_INTENSITY_THRESHOLD, 0)
        self.assertEqual(
            decide_framing(STYLE_IDOL, FACE_INTENSITY_THRESHOLD, 1, True), FRAMING_FACE
        )
        self.assertEqual(decide_framing(STYLE_IDOL, below_face, 1, True), FRAMING_CLOSE_UP)
        below_low = math.nextafter(LOW_INTENSITY_THRESHOLD, 0)
        self.assertEqual(
            decide_framing(STYLE_DRAMATIC, LOW_INTENSITY_THRESHOLD, 1, False), FRAMING_CLOSE_UP
        )
        self.assertEqual(decide_framing(STYLE_DRAMATIC, below_low, 1, False), FRAMING_MEDIUM)

    # {
    # 責務: [ test_invalid_arguments_are_rejected: 不正な引数が ValueError になることを確認する ]
    # 処理: [ 1: 未知のスタイル、範囲外の強度、不正な人数、boolでない重要度を判定して例外を確認する, 2: 巨大な整数の強度と閾値が ValueError になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_invalid_arguments_are_rejected(self):
        cases = [
            ("unknown", 0.5, 1, False),
            (STYLE_CINEMATIC, 1.5, 1, False),
            (STYLE_CINEMATIC, -0.1, 1, False),
            (STYLE_CINEMATIC, float("nan"), 1, False),
            (STYLE_CINEMATIC, 0.5, 0, False),
            (STYLE_CINEMATIC, 0.5, True, False),
            (STYLE_CUTE, 0.5, 1, 1),
            (STYLE_CUTE, 0.5, 1, None),
            (STYLE_CUTE, 10**400, 1, False),
        ]
        for style, intensity, count, is_key in cases:
            with self.subTest(style=style, intensity=intensity, count=count, is_key=is_key):
                with self.assertRaises(ValueError):
                    decide_framing(style, intensity, count, is_key)


if __name__ == "__main__":
    unittest.main()
