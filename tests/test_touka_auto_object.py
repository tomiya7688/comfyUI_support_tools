from __future__ import annotations

import unittest

from scripts.backend.touka_auto_object import (
    choose_object_preset,
    grabcut_rect,
    padded_box,
    roi_text,
)


# {
#   責務: [ToukaAutoObjectTests: 自動対象検出の範囲と対象物プリセット判定を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ToukaAutoObjectTests(unittest.TestCase):
    # {
    #   責務: [test_grabcut_rect_uses_margin: 初期矩形が短辺の8%の余白を外周から取ることを検証する]
    #   処理: [1000x500の画像で余白40pxの矩形になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_grabcut_rect_uses_margin(self):
        self.assertEqual(grabcut_rect(1000, 500), (40, 40, 920, 420))

    # {
    #   責務: [test_padded_box_clamps_to_image: 余白付きの範囲が画像の外へ出ないことを検証する]
    #   処理: [画像の左上角に接する矩形で余白を付け、左上が0に丸まることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_padded_box_clamps_to_image(self):
        self.assertEqual(padded_box(0, 0, 100, 50, 400, 300), (0, 0, 106, 56))

    # {
    #   責務: [test_roi_text_is_normalized: ROI文字列が画像サイズで正規化されることを検証する]
    #   処理: [左上(100,50)から幅200高さ100の範囲を400x200の画像で正規化し、文字列を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_roi_text_is_normalized(self):
        self.assertEqual(
            roi_text((100, 50, 300, 150), 400, 200), "0.250000,0.250000,0.500000,0.500000"
        )

    # {
    #   責務: [test_choose_preset_priority: 縦横比と面積率の判定順を検証する]
    #   処理: [細長い範囲・大きな前景・正方形寄り・その他の4通りで判定結果を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_choose_preset_priority(self):
        self.assertEqual(choose_object_preset((0, 0, 300, 50), 100, 1000, 1000), "ribbon")
        self.assertEqual(choose_object_preset((0, 0, 100, 100), 20000, 200, 200), "solid")
        self.assertEqual(choose_object_preset((0, 0, 100, 150), 100, 1000, 1000), "cloth")
        self.assertEqual(choose_object_preset((0, 0, 100, 40), 100, 1000, 1000), "regular")


if __name__ == "__main__":
    unittest.main()
