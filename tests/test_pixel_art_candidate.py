"""Tests for the pure candidate validation and selection of the pixel art core (#377 stage 3)."""

import unittest

from src.comfyui_support_tools.shared.pixel_art_candidate import (
    CandidateCheck,
    adopt_candidate,
    select_candidate,
    validate_candidate,
)
from src.comfyui_support_tools.shared.pixel_art_core import PixelGrid
from src.comfyui_support_tools.shared.pixel_art_plan import apply_conversion_plan, build_conversion_plan

_R = (255, 0, 0, 255)
_G = (0, 255, 0, 255)
_B = (0, 0, 255, 255)
_W = (255, 255, 255, 255)
_T = (0, 0, 0, 0)


# {
# 責務: [ _grid: テスト用に幅・高さ・画素列からPixelGridを作る ]
# 処理: [ 1: 画素列をtupleにする, 2: PixelGridを作る ]
# 引数: [ width: 横幅, height: 縦幅, pixels: 行優先のRGBA画素列 ]
# 戻り値: [ PixelGrid: 作成したグリッド ]
# }
def _grid(width: int, height: int, pixels: list) -> PixelGrid:
    return PixelGrid(width=width, height=height, pixels=tuple(pixels))


class ValidateCandidateTest(unittest.TestCase):
    def test_matching_size_and_within_limit_conforms(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        grid = _grid(8, 8, [_R] * 32 + [_G] * 32)
        check = validate_candidate(grid, plan)
        self.assertEqual(check, CandidateCheck(size_ok=True, palette_ok=True, color_count=2))
        self.assertTrue(check.conforms)

    def test_size_mismatch_does_not_conform(self):
        plan = build_conversion_plan(8, 8)
        grid = _grid(8, 16, [_R] * 128)
        check = validate_candidate(grid, plan)
        self.assertFalse(check.size_ok)
        self.assertFalse(check.conforms)

    def test_exceeding_palette_limit_does_not_conform(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        grid = _grid(8, 8, [_R] * 21 + [_G] * 21 + [_B] * 22)
        check = validate_candidate(grid, plan)
        self.assertEqual(check.color_count, 3)
        self.assertFalse(check.palette_ok)
        self.assertFalse(check.conforms)

    def test_no_limit_accepts_any_color_count(self):
        plan = build_conversion_plan(8, 8, max_colors=None)
        pixels = [(i, i, i, 255) for i in range(64)]
        check = validate_candidate(_grid(8, 8, pixels), plan)
        self.assertTrue(check.palette_ok)
        self.assertEqual(check.color_count, 64)

    def test_transparent_pixels_are_not_counted_as_colors(self):
        plan = build_conversion_plan(8, 8, max_colors=1)
        pixels = [_R] * 32 + [_T] * 16 + [(9, 9, 9, 0)] * 16
        check = validate_candidate(_grid(8, 8, pixels), plan)
        self.assertEqual(check.color_count, 1)
        self.assertTrue(check.conforms)


class SelectCandidateTest(unittest.TestCase):
    def test_returns_index_of_first_conforming_candidate(self):
        plan = build_conversion_plan(8, 8, max_colors=1)
        bad = _grid(8, 8, [_R] * 32 + [_G] * 32)
        good = _grid(8, 8, [_B] * 64)
        self.assertEqual(select_candidate([bad, good, good], plan), 1)

    def test_returns_none_when_no_candidate_conforms(self):
        plan = build_conversion_plan(8, 8, max_colors=1)
        bad = _grid(8, 8, [_R] * 32 + [_G] * 32)
        self.assertIsNone(select_candidate([bad], plan))

    def test_returns_none_for_empty_candidates(self):
        self.assertIsNone(select_candidate([], build_conversion_plan(8, 8)))


class AdoptCandidateTest(unittest.TestCase):
    def test_adopts_conforming_candidate_without_change(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        bad = _grid(8, 8, [_R] * 21 + [_G] * 21 + [_B] * 22)
        good = _grid(8, 8, [_W] * 64)
        self.assertEqual(adopt_candidate([bad, good], plan), good)

    def test_falls_back_to_converting_first_candidate(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        pixels = [_R] * 16 + [_G] * 16 + [_B] * 16 + [_W] * 16
        bad = _grid(8, 8, pixels)
        adopted = adopt_candidate([bad], plan)
        self.assertEqual(adopted, apply_conversion_plan(bad, plan))
        self.assertTrue(validate_candidate(adopted, plan).conforms)

    def test_fallback_result_does_not_change_input(self):
        plan = build_conversion_plan(8, 8, max_colors=1)
        pixels = [_R] * 32 + [_G] * 32
        bad = _grid(8, 8, pixels)
        adopt_candidate([bad], plan)
        self.assertEqual(bad.pixels, tuple(pixels))

    def test_empty_candidates_raise(self):
        with self.assertRaises(ValueError):
            adopt_candidate([], build_conversion_plan(8, 8))

    def test_same_input_gives_same_result(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        bad = _grid(8, 8, [_R] * 21 + [_G] * 21 + [_B] * 22)
        self.assertEqual(adopt_candidate([bad], plan), adopt_candidate([bad], plan))


if __name__ == "__main__":
    unittest.main()
