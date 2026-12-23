"""Tests for the pure candidate validation and selection of the pixel art core (#377 stage 3)."""

import unittest

from src.comfyui_support_tools.shared.pixel_art_candidate import (
    CandidateCheck,
    adopt_candidate,
    select_candidate,
    validate_candidate,
)
from src.comfyui_support_tools.shared.pixel_art_core import PixelGrid
from src.comfyui_support_tools.shared.pixel_art_plan import (
    apply_conversion_plan,
    build_conversion_plan,
)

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


# {
# 責務: [ ValidateCandidateTest: 候補の寸法と色数の検証を確認する ]
# フィールド: [ なし ]
# }
class ValidateCandidateTest(unittest.TestCase):
    # {
    # 責務: [ test_matching_size_and_within_limit_conforms: 寸法と色数が条件内なら適合することを検証する ]
    # 処理: [ 1: 変換計画と候補を作る, 2: 検証結果を取得する, 3: 適合を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_matching_size_and_within_limit_conforms(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        grid = _grid(8, 8, [_R] * 32 + [_G] * 32)
        check = validate_candidate(grid, plan)
        self.assertEqual(check, CandidateCheck(size_ok=True, palette_ok=True, color_count=2))
        self.assertTrue(check.conforms)

    # {
    # 責務: [ test_size_mismatch_does_not_conform: 寸法が一致しない候補が不適合になることを検証する ]
    # 処理: [ 1: 目標と異なる寸法の候補を作る, 2: 検証結果を取得する, 3: 寸法不一致と不適合を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_size_mismatch_does_not_conform(self):
        plan = build_conversion_plan(8, 8)
        grid = _grid(8, 16, [_R] * 128)
        check = validate_candidate(grid, plan)
        self.assertFalse(check.size_ok)
        self.assertFalse(check.conforms)

    # {
    # 責務: [ test_exceeding_palette_limit_does_not_conform: 色数上限を超えた候補が不適合になることを検証する ]
    # 処理: [ 1: 色数超過の候補を作る, 2: 検証結果を取得する, 3: 色数と不適合を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_exceeding_palette_limit_does_not_conform(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        grid = _grid(8, 8, [_R] * 21 + [_G] * 21 + [_B] * 22)
        check = validate_candidate(grid, plan)
        self.assertEqual(check.color_count, 3)
        self.assertFalse(check.palette_ok)
        self.assertFalse(check.conforms)

    # {
    # 責務: [ test_no_limit_accepts_any_color_count: 色数無制限の計画が任意の色数を受け入れることを検証する ]
    # 処理: [ 1: 色数無制限の計画を作る, 2: 64色の候補を検証する, 3: 受け入れと色数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_no_limit_accepts_any_color_count(self):
        plan = build_conversion_plan(8, 8, max_colors=None)
        pixels = [(i, i, i, 255) for i in range(64)]
        check = validate_candidate(_grid(8, 8, pixels), plan)
        self.assertTrue(check.palette_ok)
        self.assertEqual(check.color_count, 64)

    # {
    # 責務: [ test_transparent_pixels_are_not_counted_as_colors: 透明画素が色数に数えられないことを検証する ]
    # 処理: [ 1: 透明画素を含む候補を作る, 2: 検証結果を取得する, 3: 色数と適合を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_transparent_pixels_are_not_counted_as_colors(self):
        plan = build_conversion_plan(8, 8, max_colors=1)
        pixels = [_R] * 32 + [_T] * 16 + [(9, 9, 9, 0)] * 16
        check = validate_candidate(_grid(8, 8, pixels), plan)
        self.assertEqual(check.color_count, 1)
        self.assertTrue(check.conforms)


# {
# 責務: [ SelectCandidateTest: 適合候補の選択を確認する ]
# フィールド: [ なし ]
# }
class SelectCandidateTest(unittest.TestCase):
    # {
    # 責務: [ test_returns_index_of_first_conforming_candidate: 最初に適合した候補の番号を返すことを検証する ]
    # 処理: [ 1: 不適合と適合の候補を並べる, 2: 候補を選択する, 3: 適合候補の番号を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_returns_index_of_first_conforming_candidate(self):
        plan = build_conversion_plan(8, 8, max_colors=1)
        bad = _grid(8, 8, [_R] * 32 + [_G] * 32)
        good = _grid(8, 8, [_B] * 64)
        self.assertEqual(select_candidate([bad, good, good], plan), 1)

    # {
    # 責務: [ test_returns_none_when_no_candidate_conforms: 適合候補が無い時にNoneを返すことを検証する ]
    # 処理: [ 1: 不適合の候補だけを作る, 2: 候補を選択する, 3: Noneを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_returns_none_when_no_candidate_conforms(self):
        plan = build_conversion_plan(8, 8, max_colors=1)
        bad = _grid(8, 8, [_R] * 32 + [_G] * 32)
        self.assertIsNone(select_candidate([bad], plan))

    # {
    # 責務: [ test_returns_none_for_empty_candidates: 候補が空の時にNoneを返すことを検証する ]
    # 処理: [ 1: 空の候補列で選択する, 2: Noneを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_returns_none_for_empty_candidates(self):
        self.assertIsNone(select_candidate([], build_conversion_plan(8, 8)))


# {
# 責務: [ AdoptCandidateTest: 候補の採用と変換へのフォールバックを確認する ]
# フィールド: [ なし ]
# }
class AdoptCandidateTest(unittest.TestCase):
    # {
    # 責務: [ test_adopts_conforming_candidate_without_change: 適合候補をそのまま採用することを検証する ]
    # 処理: [ 1: 不適合と適合の候補を並べる, 2: 候補を採用する, 3: 適合候補がそのまま返ることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_adopts_conforming_candidate_without_change(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        bad = _grid(8, 8, [_R] * 21 + [_G] * 21 + [_B] * 22)
        good = _grid(8, 8, [_W] * 64)
        self.assertEqual(adopt_candidate([bad, good], plan), good)

    # {
    # 責務: [ test_falls_back_to_converting_first_candidate: 適合候補が無い時に先頭候補を変換して採用することを検証する ]
    # 処理: [ 1: 色数超過の候補を作る, 2: 候補を採用する, 3: 変換結果と適合を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_falls_back_to_converting_first_candidate(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        pixels = [_R] * 16 + [_G] * 16 + [_B] * 16 + [_W] * 16
        bad = _grid(8, 8, pixels)
        adopted = adopt_candidate([bad], plan)
        self.assertEqual(adopted, apply_conversion_plan(bad, plan))
        self.assertTrue(validate_candidate(adopted, plan).conforms)

    # {
    # 責務: [ test_fallback_result_does_not_change_input: フォールバック採用で入力候補が変更されないことを検証する ]
    # 処理: [ 1: 不適合の候補を作る, 2: 候補を採用する, 3: 入力の画素列が変わらないことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_fallback_result_does_not_change_input(self):
        plan = build_conversion_plan(8, 8, max_colors=1)
        pixels = [_R] * 32 + [_G] * 32
        bad = _grid(8, 8, pixels)
        adopt_candidate([bad], plan)
        self.assertEqual(bad.pixels, tuple(pixels))

    # {
    # 責務: [ test_empty_candidates_raise: 候補が空の時に採用処理がValueErrorを送出することを検証する ]
    # 処理: [ 1: 空の候補列で採用を試みる, 2: ValueErrorを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_empty_candidates_raise(self):
        with self.assertRaises(ValueError):
            adopt_candidate([], build_conversion_plan(8, 8))

    # {
    # 責務: [ test_same_input_gives_same_result: 同じ入力から同じ採用結果が得られることを検証する ]
    # 処理: [ 1: 同じ候補と計画を用意する, 2: 採用を2回行う, 3: 結果が等しいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_same_input_gives_same_result(self):
        plan = build_conversion_plan(8, 8, max_colors=2)
        bad = _grid(8, 8, [_R] * 21 + [_G] * 21 + [_B] * 22)
        self.assertEqual(adopt_candidate([bad], plan), adopt_candidate([bad], plan))


if __name__ == "__main__":
    unittest.main()
