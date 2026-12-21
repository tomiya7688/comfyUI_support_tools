import unittest

import numpy as np
from PIL import Image

from image_enhancer import EnhanceSettings, _curve_lut, process_image


# {
# 責務: [ ProcessingTests: 画像補正処理の出力形状・アルファ・合成モードを検査する ]
# フィールド: [ image: 検査用の12x10 RGBA画像 ]
# 処理: [ 1: 恒等変換で画素が変わらないことを確認する, 2: 曲線と調整値で形状とアルファが保たれることを確認する, 3: 全合成モードと繰り返し回数で出力形式を確認する, 4: トーンカーブLUTの端点を確認する ]
# }
class ProcessingTests(unittest.TestCase):
# {
# 責務: [ setUp: 各テストの検査用画像を用意する ]
# 処理: [ 1: 単色のRGBA画像を作る, 2: 1画素だけ別の色にする ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def setUp(self):
        self.image = Image.new("RGBA", (12, 10), (80, 100, 120, 173))
        self.image.putpixel((2, 3), (240, 20, 30, 91))

# {
# 責務: [ test_identity_normal_blend_preserves_image: 既定の調整では画像が変わらないことを検査する ]
# 処理: [ 1: 不透明度100で処理する, 2: 元画像と画素が一致するか比べる ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def test_identity_normal_blend_preserves_image(self):
        out = process_image(self.image, EnhanceSettings(opacity=100))
        self.assertEqual(np.asarray(out).tolist(), np.asarray(self.image).tolist())

# {
# 責務: [ test_curves_and_adjustments_keep_shape_alpha: 曲線と調整値を使っても大きさとアルファが保たれ色は変わることを検査する ]
# 処理: [ 1: 曲線と調整値を設定して処理する, 2: 大きさとアルファが元画像と一致するか確認する, 3: RGBが変わったか確認する ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def test_curves_and_adjustments_keep_shape_alpha(self):
        settings = EnhanceSettings(master_curve=[(0, 0), (.5, .8), (1, 1)], contrast=60,
                                   highlights=-35, shadows=40, detail=50, opacity=75)
        out = process_image(self.image, settings)
        self.assertEqual(out.size, self.image.size)
        self.assertTrue(np.array_equal(np.asarray(out)[..., 3], np.asarray(self.image)[..., 3]))
        self.assertTrue(np.any(np.asarray(out)[..., :3] != np.asarray(self.image)[..., :3]))

# {
# 責務: [ test_all_blend_modes_and_repeated_passes: 全合成モードと3回の繰り返しで出力形式が保たれることを検査する ]
# 処理: [ 1: 6つの合成モードをそれぞれ処理する, 2: RGBAと大きさが一致するか確認する ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def test_all_blend_modes_and_repeated_passes(self):
        for mode in ("Normal", "Darken", "Lighten", "Multiply", "Screen", "Overlay"):
            out = process_image(self.image, EnhanceSettings(blend_mode=mode, opacity=55, passes=3))
            self.assertEqual((out.mode, out.size), ("RGBA", self.image.size))

# {
# 責務: [ test_curve_lut_endpoints: 両端が0と255の直線LUTになることを検査する ]
# 処理: [ 1: 直線の制御点からLUTを作る, 2: 先頭が0・末尾が255か確認する ]
# 引数: [ ]
# 戻り値: [ ]
# }
    def test_curve_lut_endpoints(self):
        lut = _curve_lut([(0, 0), (1, 1)])
        self.assertEqual((int(lut[0]), int(lut[-1])), (0, 255))


if __name__ == "__main__":
    unittest.main()
