from __future__ import annotations

from pathlib import Path

from PIL import Image

from .pixel_art_core import PixelGrid


# {
# 責務: [ pixel_grid_from_image: Pillow画像をRGBAのPixelGridへ変換する薄いアダプタを提供する ]
# 処理: [ 1: RGBAへ変換する, 2: 幅・高さと画素列を取り出す, 3: PixelGridとして返す ]
# 引数: [ image: 変換元のPillow画像 ]
# 戻り値: [ PixelGrid: 同じ大きさのRGBA画素グリッド ]
# 副作用: [ なし（入力画像は変更しない） ]
# }
def pixel_grid_from_image(image: Image.Image) -> PixelGrid:
    rgba = image.convert("RGBA")
    width, height = rgba.size
    return PixelGrid(width=width, height=height, pixels=tuple(rgba.getdata()))


# {
# 責務: [ pixel_grid_to_image: PixelGridをRGBAのPillow画像へ変換する薄いアダプタを提供する ]
# 処理: [ 1: 幅と高さでRGBA画像を作る, 2: 画素列を書き込む ]
# 引数: [ grid: 変換元のドット絵グリッド ]
# 戻り値: [ Image.Image: RGBAのPillow画像 ]
# 副作用: [ なし ]
# }
def pixel_grid_to_image(grid: PixelGrid) -> Image.Image:
    image = Image.new("RGBA", (grid.width, grid.height))
    image.putdata(list(grid.pixels))
    return image


# {
# 責務: [ load_pixel_grid: 画像ファイルを読み込みRGBAのPixelGridとして返す ]
# 処理: [ 1: パスを絶対パスに解決して存在を確認する, 2: Pillowで開きRGBAのPixelGridへ変換する ]
# 引数: [ path: 画像ファイルのパス ]
# 戻り値: [ PixelGrid: 読み込んだRGBA画素グリッド ]
# エラー: [ FileNotFoundError: パスが存在しない、またはファイルでない場合 ]
# }
def load_pixel_grid(path: str | Path) -> PixelGrid:
    image_path = Path(path).resolve()
    if not image_path.is_file():
        raise FileNotFoundError(f"画像ファイルが見つかりません: {image_path}")
    with Image.open(image_path) as image:
        return pixel_grid_from_image(image)
