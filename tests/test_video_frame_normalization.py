import unittest
from fractions import Fraction

import numpy as np

# 実行時の import 先は PYTHONPATH=src で与える（テストファイル内で sys.path を書き換えない）
from comfyui_support_tools.shared.video_frame_normalization import (
    DECODE_STATUS_CORRUPTED,
    DECODE_STATUS_DECODE_FAILED,
    DECODE_STATUS_INVALID_FRAME,
    DECODE_STATUS_OK,
    DECODE_STATUS_TIMESTAMP_UNRESOLVED,
    ActivePictureRect,
    UnsupportedFrameFormatError,
    build_frame_analysis_input,
    choose_active_picture,
    detect_active_picture,
    find_nearest_frame,
    is_analyzable,
    is_pts_monotonic,
    normalize_luma_plane,
    resolve_pts_seconds,
    rgb_to_luma,
    stabilize_active_picture,
)

# テスト全体で使う小さなフレーム寸法（画素）
WIDTH = 40
HEIGHT = 30


# {
#   責務: [
#     make_letterbox_luma: 上下に黒帯を持つ明るい内容の輝度配列をテスト用に作る
#   ]
#   処理: [
#     1: 全体を中程度の輝度（0.5）で塗る
#     2: 上下それぞれ bar 行を黒（0.0）にする
#   ]
#   引数: [
#     bar: 上下それぞれの黒帯の行数
#   ]
#   戻り値: [高さ×幅の float32 輝度配列]
# }
def make_letterbox_luma(bar: int) -> np.ndarray:
    luma = np.full((HEIGHT, WIDTH), 0.5, dtype=np.float32)
    luma[:bar, :] = 0.0
    luma[HEIGHT - bar :, :] = 0.0
    return luma


# {
#   責務: [
#     make_pillarbox_luma: 左右に黒帯を持つ明るい内容の輝度配列をテスト用に作る
#   ]
#   処理: [
#     1: 全体を中程度の輝度（0.5）で塗る
#     2: 左右それぞれ bar 列を黒（0.0）にする
#   ]
#   引数: [
#     bar: 左右それぞれの黒帯の列数
#   ]
#   戻り値: [高さ×幅の float32 輝度配列]
# }
def make_pillarbox_luma(bar: int) -> np.ndarray:
    luma = np.full((HEIGHT, WIDTH), 0.5, dtype=np.float32)
    luma[:, :bar] = 0.0
    luma[:, WIDTH - bar :] = 0.0
    return luma


# {
#   責務: [
#     make_rect: 同じフレーム寸法の ActivePictureRect をテスト用に作る
#   ]
#   処理: [
#     1: テスト用のフレーム寸法を指定して矩形を生成する
#   ]
#   引数: [
#     top: 実画面の上端
#     bottom: 実画面の下端（含まない）
#     left: 実画面の左端
#     right: 実画面の右端（含まない）
#   ]
#   戻り値: [detected 由来の ActivePictureRect]
# }
def make_rect(top: int, bottom: int, left: int, right: int) -> ActivePictureRect:
    return ActivePictureRect(
        top=top,
        bottom=bottom,
        left=left,
        right=right,
        frame_width=WIDTH,
        frame_height=HEIGHT,
        source="detected",
        reason="test",
    )


# {
#   責務: [DetectActivePictureTest: DetectActivePictureTest に含まれる単体テストをまとめる]
#   フィールド: [なし（unittest.TestCase の標準状態のみを使う）]
# }
class DetectActivePictureTest(unittest.TestCase):
    # {
    #   責務: [test_letterbox_bars_are_detected: 上下黒帯（レターボックス）を検出して、実画面の上下端が正しく求まることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_letterbox_bars_are_detected(self):
        rect = detect_active_picture(make_letterbox_luma(bar=5))
        self.assertEqual((rect.top, rect.bottom), (5, HEIGHT - 5))
        self.assertEqual((rect.left, rect.right), (0, WIDTH))
        self.assertEqual(rect.source, "detected")

    # {
    #   責務: [test_pillarbox_bars_are_detected: 左右黒帯（ピラーボックス）を検出して、実画面の左右端が正しく求まることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_pillarbox_bars_are_detected(self):
        rect = detect_active_picture(make_pillarbox_luma(bar=4))
        self.assertEqual((rect.left, rect.right), (4, WIDTH - 4))
        self.assertEqual((rect.top, rect.bottom), (0, HEIGHT))

    # {
    #   責務: [test_no_bars_returns_full_frame: 黒帯が無い映像は全体を実画面とし、決定理由を no_bars にすることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_no_bars_returns_full_frame(self):
        rect = detect_active_picture(np.full((HEIGHT, WIDTH), 0.5, dtype=np.float32))
        self.assertEqual(rect.source, "full_frame")
        self.assertEqual(rect.reason, "no_bars")

    # {
    #   責務: [test_all_black_frame_is_not_cropped: 全面が黒のフレームを、黒帯として切り抜かず全体のまま返すことを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_all_black_frame_is_not_cropped(self):
        rect = detect_active_picture(np.zeros((HEIGHT, WIDTH), dtype=np.float32))
        self.assertEqual((rect.top, rect.bottom, rect.left, rect.right), (0, HEIGHT, 0, WIDTH))
        self.assertEqual(rect.reason, "all_dark")

    # {
    #   責務: [test_dark_scene_is_not_cropped_as_bars: 全体が暗い場面（黒帯と見分けがつかない内容）は、切り抜かず全体を返すことを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_dark_scene_is_not_cropped_as_bars(self):
        luma = np.full((HEIGHT, WIDTH), 0.02, dtype=np.float32)
        luma[:3, :] = 0.0
        rect = detect_active_picture(luma)
        self.assertEqual(rect.source, "full_frame")
        self.assertEqual(rect.reason, "all_dark")

    # {
    #   責務: [test_inner_dark_region_is_not_cropped: 黒帯の内側がほぼ暗い場合は、黒帯の検出後でも切り抜かないことを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_inner_dark_region_is_not_cropped(self):
        luma = np.full((HEIGHT, WIDTH), 0.02, dtype=np.float32)
        # 行15の先頭1画素だけを明るくし、行単位では暗い行と判定されないようにする
        luma[15, 0] = 0.5
        rect = detect_active_picture(luma)
        self.assertEqual(rect.source, "full_frame")
        self.assertEqual(rect.reason, "inner_dark")

    # {
    #   責務: [test_bars_beyond_max_ratio_are_capped: 上限を超える黒帯は切り抜かず、上限までの範囲に収まることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_bars_beyond_max_ratio_are_capped(self):
        luma = np.full((HEIGHT, WIDTH), 0.5, dtype=np.float32)
        luma[:20, :] = 0.0
        rect = detect_active_picture(luma, max_bar_ratio=0.45)
        # 高さ30の45%は13行なので、上端は13行までしか黒帯として数えない
        self.assertEqual(rect.top, int(HEIGHT * 0.45))

    # {
    #   責務: [test_rejects_non_2d_input: 不正な輝度配列（1次元）を拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_rejects_non_2d_input(self):
        with self.assertRaises(ValueError):
            detect_active_picture(np.zeros(10, dtype=np.float32))


# {
#   責務: [StabilizeActivePictureTest: StabilizeActivePictureTest に含まれる単体テストをまとめる]
#   フィールド: [なし（unittest.TestCase の標準状態のみを使う）]
# }
class StabilizeActivePictureTest(unittest.TestCase):
    # {
    #   責務: [test_single_candidate_is_not_enough: 単一フレームの検出だけでは合意にならず、None になることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_single_candidate_is_not_enough(self):
        self.assertIsNone(stabilize_active_picture([make_rect(5, 25, 0, WIDTH)]))

    # {
    #   責務: [test_consistent_candidates_produce_temporal_consensus: 複数フレームが一致する場合は temporal として合意矩形を返すことを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_consistent_candidates_produce_temporal_consensus(self):
        candidates = [make_rect(5, 25, 0, WIDTH)] * 4
        result = stabilize_active_picture(candidates, min_votes=3)
        self.assertIsNotNone(result)
        self.assertEqual(result.source, "temporal")
        self.assertEqual((result.top, result.bottom), (5, 25))

    # {
    #   責務: [test_outlier_candidate_is_ignored: 大きくずれた候補が混じっても、多数の一致を中央値として採用することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_outlier_candidate_is_ignored(self):
        candidates = [make_rect(5, 25, 0, WIDTH)] * 4 + [make_rect(0, 30, 0, WIDTH)]
        result = stabilize_active_picture(candidates, min_votes=3, tolerance_px=2)
        self.assertEqual((result.top, result.bottom), (5, 25))

    # {
    #   責務: [test_mismatched_frame_sizes_are_rejected: 候補の寸法が揃っていない場合は拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_mismatched_frame_sizes_are_rejected(self):
        other = ActivePictureRect(
            top=0,
            bottom=10,
            left=0,
            right=10,
            frame_width=10,
            frame_height=10,
            source="detected",
            reason="t",
        )
        with self.assertRaises(ValueError):
            stabilize_active_picture([make_rect(5, 25, 0, WIDTH), other])


# {
#   責務: [ChooseActivePictureTest: ChooseActivePictureTest に含まれる単体テストをまとめる]
#   フィールド: [なし（unittest.TestCase の標準状態のみを使う）]
# }
class ChooseActivePictureTest(unittest.TestCase):
    # {
    #   責務: [test_user_override_wins: ユーザー指定が最優先され、source が user_override になることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_user_override_wins(self):
        full = ActivePictureRect.full_frame(WIDTH, HEIGHT, "no_bars")
        override = make_rect(2, 28, 0, WIDTH)
        result = choose_active_picture(user_override=override, consensus=None, full_frame=full)
        self.assertEqual(result.source, "user_override")
        self.assertEqual((result.top, result.bottom), (2, 28))

    # {
    #   責務: [test_falls_back_to_full_frame_without_consensus: 合意も指定も無い場合は全体を実画面にすることを確認する（単一frameで決めない）]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_falls_back_to_full_frame_without_consensus(self):
        full = ActivePictureRect.full_frame(WIDTH, HEIGHT, "no_bars")
        result = choose_active_picture(user_override=None, consensus=None, full_frame=full)
        self.assertEqual(result.source, "full_frame")

    # {
    #   責務: [test_override_with_other_size_is_rejected: 寸法の違うユーザー指定を拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_override_with_other_size_is_rejected(self):
        full = ActivePictureRect.full_frame(WIDTH, HEIGHT, "no_bars")
        other = ActivePictureRect(
            top=0,
            bottom=5,
            left=0,
            right=5,
            frame_width=5,
            frame_height=5,
            source="detected",
            reason="t",
        )
        with self.assertRaises(ValueError):
            choose_active_picture(user_override=other, consensus=None, full_frame=full)


# {
#   責務: [ActivePictureRectTest: ActivePictureRectTest に含まれる単体テストをまとめる]
#   フィールド: [なし（unittest.TestCase の標準状態のみを使う）]
# }
class ActivePictureRectTest(unittest.TestCase):
    # {
    #   責務: [test_rejects_rect_outside_frame: フレーム外にはみ出す矩形を拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_rejects_rect_outside_frame(self):
        with self.assertRaises(ValueError):
            make_rect(0, HEIGHT + 1, 0, WIDTH)

    # {
    #   責務: [test_rejects_empty_rect: 面積が0の矩形を拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_rejects_empty_rect(self):
        with self.assertRaises(ValueError):
            make_rect(5, 5, 0, WIDTH)


# {
#   責務: [TimestampTest: TimestampTest に含まれる単体テストをまとめる]
#   フィールド: [なし（unittest.TestCase の標準状態のみを使う）]
# }
class TimestampTest(unittest.TestCase):
    # {
    #   責務: [test_pts_resolves_to_exact_seconds: PTS と time_base から、丸め誤差の無い秒を求めることを確認する（VFRの1001/30000 系）]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_pts_resolves_to_exact_seconds(self):
        self.assertEqual(resolve_pts_seconds(3003, (1, 30000)), Fraction(3003, 30000))

    # {
    #   責務: [test_missing_pts_is_unresolved: PTS または time_base が無い場合は None になることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_missing_pts_is_unresolved(self):
        self.assertIsNone(resolve_pts_seconds(None, (1, 90000)))
        self.assertIsNone(resolve_pts_seconds(10, None))

    # {
    #   責務: [test_rejects_non_positive_time_base: 正でない time_base を拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_rejects_non_positive_time_base(self):
        with self.assertRaises(ValueError):
            resolve_pts_seconds(10, (1, 0))

    # {
    #   責務: [test_nearest_frame_is_found_by_pts: 要求時刻に最も近いフレームを PTS で選び、差を記録することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_nearest_frame_is_found_by_pts(self):
        timestamps = [Fraction(0), Fraction(1, 30), Fraction(5, 30), Fraction(6, 30)]
        match = find_nearest_frame(timestamps, Fraction(4, 30))
        self.assertEqual(match.index, 2)
        self.assertEqual(match.deviation_seconds, Fraction(1, 30))

    # {
    #   責務: [test_nearest_frame_tie_prefers_earlier_index: 差が同じ場合は番号の小さいフレームを選ぶことを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_nearest_frame_tie_prefers_earlier_index(self):
        timestamps = [Fraction(0), Fraction(2, 10)]
        match = find_nearest_frame(timestamps, Fraction(1, 10))
        self.assertEqual(match.index, 0)

    # {
    #   責務: [test_nearest_frame_none_when_all_unresolved: 解決できないフレームだけでは照合結果が無いことを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_nearest_frame_none_when_all_unresolved(self):
        self.assertIsNone(find_nearest_frame([None, None], Fraction(1)))

    # {
    #   責務: [test_monotonic_check_detects_backward_pts: PTS の減少を単調でないと判定することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_monotonic_check_detects_backward_pts(self):
        self.assertTrue(is_pts_monotonic([Fraction(0), None, Fraction(1)]))
        self.assertFalse(is_pts_monotonic([Fraction(1), Fraction(0)]))


# {
#   責務: [LumaNormalizationTest: LumaNormalizationTest に含まれる単体テストをまとめる]
#   フィールド: [なし（unittest.TestCase の標準状態のみを使う）]
# }
class LumaNormalizationTest(unittest.TestCase):
    # {
    #   責務: [test_limited_range_maps_black_and_white: limited range の黒（16）と白（235）が 0 と 1 に写ることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_limited_range_maps_black_and_white(self):
        plane = np.array([[16, 235]], dtype=np.uint8)
        out = normalize_luma_plane(plane, bit_depth=8, color_range="limited")
        np.testing.assert_allclose(out, [[0.0, 1.0]], atol=1e-6)

    # {
    #   責務: [test_full_range_scales_by_max_code: full range は最大符号値で割って 0〜1 にすることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_full_range_scales_by_max_code(self):
        plane = np.array([[0, 255]], dtype=np.uint8)
        out = normalize_luma_plane(plane, bit_depth=8, color_range="full")
        np.testing.assert_allclose(out, [[0.0, 1.0]], atol=1e-6)

    # {
    #   責務: [test_limited_range_10bit_matches_8bit_scale: 10bit の limited range も、同じ0〜1の輝度へ写ることを確認する（SDR同士の比較を可能にするため）]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_limited_range_10bit_matches_8bit_scale(self):
        plane10 = np.array([[64, 940]], dtype=np.uint16)
        out = normalize_luma_plane(plane10, bit_depth=10, color_range="limited")
        np.testing.assert_allclose(out, [[0.0, 1.0]], atol=1e-6)

    # {
    #   責務: [test_hdr_transfer_is_rejected: HDR 伝達関数（PQ など）を未対応として拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_hdr_transfer_is_rejected(self):
        with self.assertRaises(UnsupportedFrameFormatError):
            normalize_luma_plane(np.zeros((2, 2), dtype=np.uint8), 8, "full", transfer="pq")

    # {
    #   責務: [test_unknown_range_is_rejected: 未対応の色範囲を拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_unknown_range_is_rejected(self):
        with self.assertRaises(UnsupportedFrameFormatError):
            normalize_luma_plane(np.zeros((2, 2), dtype=np.uint8), 8, "studio")

    # {
    #   責務: [test_rgb_white_maps_to_one_for_each_matrix: 色行列ごとの係数で RGB の白が輝度1になることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_rgb_white_maps_to_one_for_each_matrix(self):
        white = np.ones((2, 2, 3), dtype=np.float32)
        for matrix in ("bt601", "bt709", "bt2020"):
            with self.subTest(matrix=matrix):
                np.testing.assert_allclose(rgb_to_luma(white, matrix), 1.0, atol=1e-6)

    # {
    #   責務: [test_unknown_matrix_is_rejected: 未対応の色行列を拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_unknown_matrix_is_rejected(self):
        with self.assertRaises(UnsupportedFrameFormatError):
            rgb_to_luma(np.zeros((2, 2, 3), dtype=np.float32), "bt9999")


# {
#   責務: [FrameAnalysisInputTest: FrameAnalysisInputTest に含まれる単体テストをまとめる]
#   フィールド: [なし（unittest.TestCase の標準状態のみを使う）]
# }
class FrameAnalysisInputTest(unittest.TestCase):
    # {
    #   責務: [test_ok_frame_with_pts_is_analyzable: 解析用輝度と PTS が揃った ok フレームは解析対象になることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_ok_frame_with_pts_is_analyzable(self):
        frame = build_frame_analysis_input(
            decode_status=DECODE_STATUS_OK,
            width=WIDTH,
            height=HEIGHT,
            pixel_format="yuv420p",
            luminance=np.full((HEIGHT, WIDTH), 0.5, dtype=np.float32),
            pts=900,
            time_base=(1, 90000),
            requested_timestamp_s=Fraction(1, 100),
        )
        self.assertTrue(is_analyzable(frame))
        self.assertEqual(frame.actual_timestamp_s, Fraction(900, 90000))
        self.assertEqual(frame.requested_timestamp_s, Fraction(1, 100))

    # {
    #   責務: [test_decode_failure_is_not_analyzable: decode失敗のフレームは輝度を持たず、解析対象外（低情報に分類されない）になることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_decode_failure_is_not_analyzable(self):
        for status in (DECODE_STATUS_DECODE_FAILED, DECODE_STATUS_CORRUPTED):
            with self.subTest(status=status):
                frame = build_frame_analysis_input(
                    decode_status=status,
                    width=WIDTH,
                    height=HEIGHT,
                    pixel_format="yuv420p",
                    luminance=np.zeros((HEIGHT, WIDTH), dtype=np.float32),
                    pts=0,
                    time_base=(1, 25),
                )
                self.assertEqual(frame.decode_status, status)
                self.assertIsNone(frame.luminance)
                self.assertFalse(is_analyzable(frame))

    # {
    #   責務: [test_missing_pts_marks_timestamp_unresolved: PTS が無い ok フレームは timestamp_unresolved になり、解析対象外になることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_missing_pts_marks_timestamp_unresolved(self):
        frame = build_frame_analysis_input(
            decode_status=DECODE_STATUS_OK,
            width=WIDTH,
            height=HEIGHT,
            pixel_format="yuv420p",
            luminance=np.full((HEIGHT, WIDTH), 0.5, dtype=np.float32),
        )
        self.assertEqual(frame.decode_status, DECODE_STATUS_TIMESTAMP_UNRESOLVED)
        self.assertFalse(is_analyzable(frame))

    # {
    #   責務: [test_wrong_shape_is_invalid_frame: 形状が幅・高さと合わない輝度は invalid_frame になることを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_wrong_shape_is_invalid_frame(self):
        frame = build_frame_analysis_input(
            decode_status=DECODE_STATUS_OK,
            width=WIDTH,
            height=HEIGHT,
            pixel_format="yuv420p",
            luminance=np.zeros((HEIGHT + 1, WIDTH), dtype=np.float32),
            pts=0,
            time_base=(1, 25),
        )
        self.assertEqual(frame.decode_status, DECODE_STATUS_INVALID_FRAME)
        self.assertIsNone(frame.luminance)

    # {
    #   責務: [test_unknown_status_is_rejected: 未知の decode_status を拒否することを確認する]
    #   処理: [
    #     1: テスト用の入力を組み立てる
    #     2: 期待する結果と実際の結果を照合する
    #   ]
    #   引数: [self: unittest.TestCase のテストケース]
    #   戻り値: [なし（アサーションが失敗した場合は例外で報告する）]
    # }
    def test_unknown_status_is_rejected(self):
        with self.assertRaises(ValueError):
            build_frame_analysis_input(
                decode_status="maybe", width=WIDTH, height=HEIGHT, pixel_format="rgb24"
            )


if __name__ == "__main__":
    unittest.main()
