"""Tests for the thin Pillow adapter of the pixel art core."""

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from src.comfyui_support_tools.shared.pixel_art_core import PixelGrid
from src.comfyui_support_tools.shared.pixel_art_image_io import (
    load_pixel_grid,
    pixel_grid_from_image,
    pixel_grid_to_image,
)


# {
# 責務: [ PixelArtImageIoTest: Pillowアダプタの相互変換と読込を検証する ]
# フィールド: [ なし ]
# }
class PixelArtImageIoTest(unittest.TestCase):
    # {
    # 責務: [ test_rgb_image_is_converted_to_rgba_grid: RGB画像がRGBAグリッドへ変換されることを検証する ]
    # 処理: [ 1: RGB画像を作る, 2: PixelGridへ変換する, 3: 大きさとalpha 255付与を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_rgb_image_is_converted_to_rgba_grid(self) -> None:
        image = Image.new("RGB", (2, 1), (10, 20, 30))
        grid = pixel_grid_from_image(image)
        self.assertEqual((grid.width, grid.height), (2, 1))
        self.assertEqual(grid.pixels, ((10, 20, 30, 255), (10, 20, 30, 255)))

    # {
    # 責務: [ test_round_trip_keeps_transparent_pixels: 画像との往復で透明画素とalphaが保たれることを検証する ]
    # 処理: [ 1: PixelGridを画像へ変換する, 2: PixelGridへ戻す, 3: 元のグリッドと一致するか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_round_trip_keeps_transparent_pixels(self) -> None:
        grid = PixelGrid(
            width=2, height=2, pixels=((1, 2, 3, 255), (0, 0, 0, 0), (9, 8, 7, 128), (4, 5, 6, 255))
        )
        image = pixel_grid_to_image(grid)
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(pixel_grid_from_image(image), grid)

    # {
    # 責務: [ test_load_pixel_grid_reads_png_file: PNGを読み込み画素が一致することを検証する ]
    # 処理: [ 1: 一時PNGを保存する, 2: load_pixel_gridで読む, 3: 画素を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_load_pixel_grid_reads_png_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.png"
            pixel_grid_to_image(
                PixelGrid(width=1, height=2, pixels=((255, 0, 0, 255), (0, 0, 255, 0)))
            ).save(path)
            grid = load_pixel_grid(path)
        self.assertEqual(grid.pixels, ((255, 0, 0, 255), (0, 0, 255, 0)))

    # {
    # 責務: [ test_missing_file_is_rejected: 存在しないファイルでFileNotFoundErrorになることを検証する ]
    # 処理: [ 1: 存在しないパスを指定する, 2: 例外を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_missing_file_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                load_pixel_grid(Path(tmp) / "missing.png")


if __name__ == "__main__":
    unittest.main()
