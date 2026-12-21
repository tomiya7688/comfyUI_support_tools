import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.frame_normalization import (  # noqa: E402
    crop_letterbox,
    detect_letterbox,
    is_variable_frame_rate,
    pts_to_seconds,
)

BLACK = [0, 0, 5, 10]
BRIGHT = [120, 200, 255, 90]


# {
# 責務: [ FrameNormalizationTests: 動画フレーム正規化の純粋関数（黒帯検出・PTS変換・VFR判定）を検証する ]
# 処理: [ 黒帯の上下検出、全黒フレーム、黒帯なし、PTS変換、分母0の例外、VFR判定の両方向を確認する ]
# フィールド: [ なし ]
# 補足: [ 外部ファイルや実動画を使わず、画素値の2次元リストだけで検証する ]
# }
class FrameNormalizationTests(unittest.TestCase):
    # {
    # 責務: [ test_detects_top_and_bottom_letterbox: 上下の黒帯の行数が個別に検出されることを確認する ]
    # 処理: [ 上2行・下3行が黒の画像を作る, detect_letterboxの結果を比較する, crop_letterboxで中央の行だけが残ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_detects_top_and_bottom_letterbox(self):
        rows = [BLACK, BLACK] + [BRIGHT] * 4 + [BLACK] * 3
        self.assertEqual(detect_letterbox(rows), (2, 3))
        self.assertEqual(crop_letterbox(rows), [BRIGHT] * 4)

    # {
    # 責務: [ test_threshold_controls_black_detection: 閾値を超える行は黒帯とみなさないことを確認する ]
    # 処理: [ 最大値17の行は既定の閾値16では黒帯にならず、閾値を上げると黒帯になることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_threshold_controls_black_detection(self):
        rows = [[17, 0, 3], BRIGHT]
        self.assertEqual(detect_letterbox(rows), (0, 0))
        self.assertEqual(detect_letterbox(rows, threshold=17), (1, 0))

    # {
    # 責務: [ test_all_black_frame_keeps_one_row: 全行が黒のフレームでも1行を残すことを確認する ]
    # 処理: [ 全行黒の入力を作る, detect_letterboxの結果を確認する, crop_letterboxが1行だけ返すことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_all_black_frame_keeps_one_row(self):
        rows = [BLACK, BLACK, BLACK]
        self.assertEqual(detect_letterbox(rows), (3, 0))
        cropped = crop_letterbox(rows)
        self.assertEqual(cropped, [BLACK])

    # {
    # 責務: [ test_no_bars_returns_zero: 黒帯が無い場合に (0, 0) を返し、画像を変えないことを確認する ]
    # 処理: [ 明るい行だけの入力を作る, detect_letterboxが (0, 0) を返すことを確認する, crop_letterboxが全行を返すことを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_no_bars_returns_zero(self):
        rows = [BRIGHT, BRIGHT]
        self.assertEqual(detect_letterbox(rows), (0, 0))
        self.assertEqual(crop_letterbox(rows), [BRIGHT, BRIGHT])

    # {
    # 責務: [ test_empty_input: 空の入力で検出は (0, 0)、切り抜きは ValueError になることを確認する ]
    # 処理: [ detect_letterboxに空を渡す, crop_letterboxに空を渡して例外を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_empty_input(self):
        self.assertEqual(detect_letterbox([]), (0, 0))
        with self.assertRaises(ValueError):
            crop_letterbox([])

    # {
    # 責務: [ test_pts_to_seconds: PTSを秒へ正しく変換することを確認する ]
    # 処理: [ 1/90000とtime_base 1/25の例で秒を比較する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_pts_to_seconds(self):
        self.assertAlmostEqual(pts_to_seconds(90000, 1, 90000), 1.0)
        self.assertAlmostEqual(pts_to_seconds(50, 1, 25), 2.0)
        self.assertEqual(pts_to_seconds(0, 1, 25), 0.0)

    # {
    # 責務: [ test_pts_to_seconds_zero_denominator_raises: 分母が0の場合にValueErrorになることを確認する ]
    # 処理: [ time_base_den=0で呼び出し、例外を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_pts_to_seconds_zero_denominator_raises(self):
        with self.assertRaises(ValueError):
            pts_to_seconds(100, 1, 0)
        with self.assertRaises(ValueError):
            pts_to_seconds(100, 1, -1)

    # {
    # 責務: [ test_variable_frame_rate_detection: 等間隔と不等間隔のPTS列を正しく判定することを確認する ]
    # 処理: [ 等間隔列がFalse、不等間隔列がTrue、2個以下はFalseになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_variable_frame_rate_detection(self):
        self.assertFalse(is_variable_frame_rate([0, 3600, 7200, 10800]))
        self.assertTrue(is_variable_frame_rate([0, 3600, 7000, 10800]))
        self.assertFalse(is_variable_frame_rate([0, 3600]))
        self.assertFalse(is_variable_frame_rate([]))

    # {
    # 責務: [ test_vfr_tolerates_millisecond_rounding: ミリ秒丸めの固定fps列が固定扱いになり、可変fps列は可変のままであることを確認する ]
    # 処理: [ 1: 33/34ms交互の丸め列がFalseになることを確認する, 2: 大きくずれた列がTrueになることを確認する, 3: 許容値を超えるずれの列がTrueになることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_vfr_tolerates_millisecond_rounding(self):
        # 約30fpsをミリ秒に丸めたPTS列（差分は33か34）は固定fpsとみなす
        self.assertFalse(is_variable_frame_rate([0, 33, 67, 100, 133, 167, 200]))
        # 差分のばらつきが許容値（既定2）を超えるならば可変fpsとみなす
        self.assertTrue(is_variable_frame_rate([0, 33, 70, 100]))
        self.assertTrue(is_variable_frame_rate([0, 3600, 7000, 10800]))
        # 許容値を引数で変えられることを確認する（ばらつき4は tolerance=4 で固定扱い）
        self.assertFalse(is_variable_frame_rate([0, 33, 70], tolerance=4))
        with self.assertRaises(ValueError):
            is_variable_frame_rate([0, 1, 2], tolerance=-1)


if __name__ == "__main__":
    unittest.main()
