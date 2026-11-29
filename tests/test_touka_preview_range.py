from __future__ import annotations

import unittest

from scripts.backend.touka_preview_range import (
    confirmed_preview_range,
    frame_score,
    initial_preview_range,
    parse_roi,
    representative_window,
    roi_pixel_box,
    video_frame_step,
)


# {
#   責務: [ToukaPreviewRangeTests: 東華のプレビュー範囲の計算を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ToukaPreviewRangeTests(unittest.TestCase):
    # {
    #   責務: [test_initial_range_clamps_to_duration: 初期値が動画長と既定の下限・上限の内に収まることを検証する]
    #   処理: [空欄の既定値、動画長超えの開始、短すぎる長さの3通りを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_initial_range_clamps_to_duration(self):
        self.assertEqual(initial_preview_range("", "", 60.0), (0.0, 5.0))
        self.assertEqual(initial_preview_range("90", "0.1", 60.0), (60.0, 0.5))
        self.assertEqual(initial_preview_range("1", "10", 4.0), (1.0, 4.0))

    # {
    #   責務: [test_initial_range_rejects_non_numbers: 数値でない入力をValueErrorにすることを検証する]
    #   処理: [開始秒に文字列を入れてValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_initial_range_rejects_non_numbers(self):
        with self.assertRaises(ValueError):
            initial_preview_range("abc", "", 10.0)

    # {
    #   責務: [test_confirmed_range_stays_inside_video: 確定した範囲が動画の終わりを越えないことを検証する]
    #   処理: [終端付近の開始と長さの超過を丸め、結果を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_confirmed_range_stays_inside_video(self):
        start, length = confirmed_preview_range(9.95, 5.0, 10.0)
        self.assertAlmostEqual(start, 9.9)
        self.assertAlmostEqual(length, 0.1)
        self.assertEqual(confirmed_preview_range(1.0, 2.0, 10.0), (1.0, 2.0))

    # {
    #   責務: [test_representative_window_centers_best_frame: 代表区間が最良フレームを中心に取り、動画内に収まることを検証する]
    #   処理: [中央付近・先頭付近・末尾付近の3通りで開始と長さを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_representative_window_centers_best_frame(self):
        self.assertEqual(representative_window(300, 10.0, 1000), (27.5, 5.0))
        self.assertEqual(representative_window(0, 10.0, 1000), (0.0, 5.0))
        self.assertEqual(representative_window(990, 10.0, 1000), (95.0, 5.0))

    # {
    #   責務: [test_frame_score_caps_detail: 細部量の上限と動きの重みを検証する]
    #   処理: [上限を超える細部量と動きの加算をスコアで比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_frame_score_caps_detail(self):
        self.assertAlmostEqual(frame_score(5000.0, 0.0), 40.0)
        self.assertAlmostEqual(frame_score(100.0, 2.0), 5.0)

    # {
    #   責務: [test_parse_roi_and_pixel_box: ROI文字列の解析と画素範囲への変換を検証する]
    #   処理: [空・要素数違い・正常の3通りを読み、画素範囲も比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_roi_and_pixel_box(self):
        self.assertIsNone(parse_roi("  "))
        self.assertIsNone(parse_roi("0.1,0.2"))
        roi = parse_roi(" 0.1,0.2,0.5,0.5 ")
        self.assertEqual(roi, (0.1, 0.2, 0.5, 0.5))
        self.assertEqual(roi_pixel_box(roi, 100, 100), (10, 20, 60, 70))

    # {
    #   責務: [test_frame_step_is_at_least_one: 解析の飛ばし幅が最低1になることを検証する]
    #   処理: [fpsが小数・1未満の時の値を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_frame_step_is_at_least_one(self):
        self.assertEqual(video_frame_step(29.97), 29)
        self.assertEqual(video_frame_step(0.5), 1)


if __name__ == "__main__":
    unittest.main()


# {
#   責務: [ToukaRoiDragTests: ドラッグした矩形からROI文字列を作る処理を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ToukaRoiDragTests(unittest.TestCase):
    # {
    #   責務: [test_drag_is_normalized_and_clamped: 逆向きのドラッグと画像外の座標を正規化することを検証する]
    #   処理: [右下から左上へ引いた矩形と、画像外へはみ出した矩形の結果を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_drag_is_normalized_and_clamped(self):
        from scripts.backend.touka_preview_range import roi_from_drag

        self.assertEqual(
            roi_from_drag(50, 25, 10, 5, 100, 100), "0.100000,0.050000,0.400000,0.200000"
        )
        self.assertEqual(
            roi_from_drag(-20, 0, 50, 50, 100, 100), "0.000000,0.000000,0.500000,0.500000"
        )

    # {
    #   責務: [test_small_drag_is_rejected: 4px未満の小さい範囲をNoneにすることを検証する]
    #   処理: [幅が3pxのドラッグでNoneになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_small_drag_is_rejected(self):
        from scripts.backend.touka_preview_range import roi_from_drag

        self.assertIsNone(roi_from_drag(10, 10, 13, 50, 100, 100))
