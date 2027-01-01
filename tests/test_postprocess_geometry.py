from __future__ import annotations

import unittest

from comfyui_support_tools.shared.postprocess_geometry import (
    Rect,
    Size,
    compute_cover_crop,
    compute_fit_size,
    compute_letterbox_rect,
)


# {
#   責務: [PostprocessGeometryTests: 標準Post Processorの矩形計算（縮小・切り抜き・余白）が決定的な整数を返すことを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PostprocessGeometryTests(unittest.TestCase):
    # {
    #   責務: [test_size_and_rect_reject_invalid_values: 寸法と矩形に不正な値（0・負数・小数・bool）を拒否することを確認する]
    #   処理: [
    #     1: 寸法の0、負数、小数、boolを生成しValueErrorになることを確認する
    #     2: 矩形の負の座標と0の寸法を生成しValueErrorになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_size_and_rect_reject_invalid_values(self) -> None:
        for bad in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                Size(width=bad, height=10)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            Rect(x=-1, y=0, width=1, height=1)
        with self.assertRaises(ValueError):
            Rect(x=0, y=0, width=0, height=1)

    # {
    #   責務: [test_fit_size_keeps_aspect_and_fits_box: 縦横比を保って箱へ収まる寸法を確認する]
    #   処理: [
    #     1: 横長の画像を正方形の箱へ収めると幅だけ箱に合うことを確認する
    #     2: 縦長の画像を横長の箱へ収めると高さだけ箱に合うことを確認する
    #     3: 割り切れない比で小数点以下を切り捨てることを確認する
    #     4: 拡大も倍率に従って行われることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_fit_size_keeps_aspect_and_fits_box(self) -> None:
        self.assertEqual(compute_fit_size(Size(200, 100), Size(50, 50)), Size(50, 25))
        self.assertEqual(compute_fit_size(Size(100, 300), Size(120, 60)), Size(20, 60))
        self.assertEqual(compute_fit_size(Size(7, 5), Size(4, 4)), Size(4, 2))
        self.assertEqual(compute_fit_size(Size(10, 10), Size(35, 20)), Size(20, 20))

    # {
    #   責務: [test_fit_size_never_returns_zero: 極端な比でも出力寸法が1未満にならないことを確認する]
    #   処理: [
    #     1: 非常に細長い元画像を小さい箱へ収めても幅と高さが1以上になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_fit_size_never_returns_zero(self) -> None:
        self.assertEqual(compute_fit_size(Size(10000, 1), Size(10, 10)), Size(10, 1))
        self.assertEqual(compute_fit_size(Size(1, 10000), Size(10, 10)), Size(1, 10))

    # {
    #   責務: [test_cover_crop_centers_on_wide_and_tall_sources: 横長・縦長それぞれで目標比の中央切り抜き矩形を確認する]
    #   処理: [
    #     1: 横長の元画像を正方形へ切り抜くと高さ全体を使い、中央の左右を切ることを確認する
    #     2: 縦長の元画像を正方形へ切り抜くと幅全体を使い、中央の上下を切ることを確認する
    #     3: 同じ比の元画像は切り抜きなし（全体）になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_cover_crop_centers_on_wide_and_tall_sources(self) -> None:
        self.assertEqual(
            compute_cover_crop(Size(300, 200), Size(1, 1)),
            Rect(x=50, y=0, width=200, height=200),
        )
        self.assertEqual(
            compute_cover_crop(Size(200, 301), Size(1, 1)),
            Rect(x=0, y=50, width=200, height=200),
        )
        self.assertEqual(
            compute_cover_crop(Size(640, 480), Size(4, 3)),
            Rect(x=0, y=0, width=640, height=480),
        )

    # {
    #   責務: [test_cover_crop_result_matches_target_ratio_within_bounds: 切り抜き矩形が元画像内に収まり目標比に近いことを確認する]
    #   処理: [
    #     1: 複数の寸法組み合わせで切り抜き矩形を求める
    #     2: 矩形が元画像の範囲内に収まることを確認する
    #     3: 矩形の幅と高さの比が目標比と1ピクセル未満の誤差に収まることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_cover_crop_result_matches_target_ratio_within_bounds(self) -> None:
        sources = [Size(1920, 1080), Size(1080, 1920), Size(333, 777), Size(5, 3)]
        targets = [Size(16, 9), Size(1, 1), Size(3, 7), Size(512, 512)]
        for source in sources:
            for target in targets:
                rect = compute_cover_crop(source, target)
                self.assertLessEqual(rect.x + rect.width, source.width)
                self.assertLessEqual(rect.y + rect.height, source.height)
                # 切り捨てた一辺の誤差は1ピクセル未満なので、比の差は目標の辺長より小さい
                self.assertLess(
                    abs(rect.width * target.height - rect.height * target.width),
                    max(target.width, target.height),
                )

    # {
    #   責務: [test_letterbox_centers_fitted_image_on_canvas: 余白付きキャンバスへ縦横比を保って中央配置することを確認する]
    #   処理: [
    #     1: 横長の画像を正方形キャンバスへ置くと上下に余白が均等に入ることを確認する
    #     2: 縦長の画像を横長キャンバスへ置くと左右に余白が均等に入ることを確認する
    #     3: 余白が奇数の場合は切り捨てで左上側に寄ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_letterbox_centers_fitted_image_on_canvas(self) -> None:
        self.assertEqual(
            compute_letterbox_rect(Size(200, 100), Size(100, 100)),
            Rect(x=0, y=25, width=100, height=50),
        )
        self.assertEqual(
            compute_letterbox_rect(Size(100, 300), Size(200, 100)),
            Rect(x=83, y=0, width=33, height=100),
        )
        self.assertEqual(
            compute_letterbox_rect(Size(7, 5), Size(10, 10)),
            Rect(x=0, y=1, width=10, height=7),
        )

    # {
    #   責務: [test_letterbox_rect_stays_inside_canvas: 余白矩形が常にキャンバス内に収まることを確認する]
    #   処理: [
    #     1: 複数の寸法組み合わせで余白配置の矩形を求める
    #     2: 矩形の右端と下端がキャンバスの寸法を超えないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_letterbox_rect_stays_inside_canvas(self) -> None:
        sources = [Size(1920, 1080), Size(1080, 1920), Size(33, 77)]
        canvases = [Size(512, 512), Size(1024, 300), Size(9, 9)]
        for source in sources:
            for canvas in canvases:
                rect = compute_letterbox_rect(source, canvas)
                self.assertLessEqual(rect.x + rect.width, canvas.width)
                self.assertLessEqual(rect.y + rect.height, canvas.height)

    # {
    #   責務: [test_same_input_gives_same_result: 同じ入力で毎回同じ結果になることを確認する]
    #   処理: [
    #     1: 同じ入力で各関数を複数回呼び、結果が等しいことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_gives_same_result(self) -> None:
        for _ in range(3):
            self.assertEqual(compute_fit_size(Size(1000, 333), Size(77, 91)), Size(77, 25))
            self.assertEqual(
                compute_cover_crop(Size(1000, 333), Size(77, 91)),
                Rect(x=(1000 - 281) // 2, y=0, width=281, height=333),
            )
            self.assertEqual(
                compute_letterbox_rect(Size(1000, 333), Size(77, 91)),
                Rect(x=0, y=33, width=77, height=25),
            )


if __name__ == "__main__":
    unittest.main()
