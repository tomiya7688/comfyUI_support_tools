"""半透明素材を画像へ重ねる合成処理。"""

from __future__ import annotations

import math
from random import Random

from PIL import Image, ImageDraw, ImageFilter


# {
# 責務: [ surface_color: 単色の表面に使う明るさのRGB値を乱数で決める ]
# 処理: [ 1: 基準の明るさを80〜210の乱数で決める, 2: RGBの各値に-38〜38の揺らぎを加えて0〜255へ収める ]
# 引数: [ randomizer: 乱数生成器 ]
# 戻り値: [ color: RGB各値のタプル ]
# }
def surface_color(randomizer: Random) -> tuple[int, int, int]:
    base = randomizer.randint(80, 210)
    return tuple(max(0, min(255, base + randomizer.randint(-38, 38))) for _ in range(3))


# {
# 責務: [ alpha_map: 波状の透過度マップを作る ]
# 処理: [ 1: 透過度の下限と上限を乱数で決める, 2: 角度と周期を乱数で決める, 3: 各画素を正弦波で下限から上限の間に配置する, 4: ガウスぼかしを掛ける ]
# 引数: [ size: 画像の大きさ（幅, 高さ）, randomizer: 乱数生成器 ]
# 戻り値: [ image: 透過度を表すL画像 ]
# }
def alpha_map(size: tuple[int, int], randomizer: Random) -> Image.Image:
    width, height = size
    low = randomizer.randint(45, 95)
    high = randomizer.randint(low + 20, min(190, low + 95))
    image = Image.new("L", size, low)
    pixels = image.load()
    angle = randomizer.uniform(-0.9, 0.9)
    period = randomizer.uniform(9.0, 32.0)
    for y in range(height):
        for x in range(width):
            phase = (x * math.cos(angle) + y * math.sin(angle)) / period
            wave = (math.sin(phase) + 1.0) * 0.5
            pixels[x, y] = int(low + (high - low) * wave)
    return image.filter(ImageFilter.GaussianBlur(randomizer.uniform(0.4, 1.8)))


# {
# 責務: [ surface_shape: 表面が重なる領域の形を作る ]
# 処理: [ 1: 縁の内側へのずれを乱数で決める, 2: 矩形か楕円のどちらかを塗る, 3: ガウスぼかしで縁をぼかす ]
# 引数: [ size: 画像の大きさ（幅, 高さ）, randomizer: 乱数生成器 ]
# 戻り値: [ image: 表面領域を表すL画像 ]
# }
def surface_shape(size: tuple[int, int], randomizer: Random) -> Image.Image:
    width, height = size
    mask = Image.new("L", size, 0)
    drawer = ImageDraw.Draw(mask)
    inset_x = randomizer.randint(0, max(1, width // 8))
    inset_y = randomizer.randint(0, max(1, height // 8))
    if randomizer.random() < 0.5:
        drawer.rectangle((inset_x, inset_y, width - inset_x, height - inset_y), fill=255)
    else:
        drawer.ellipse((inset_x, inset_y, width - inset_x, height - inset_y), fill=255)
    return mask.filter(ImageFilter.GaussianBlur(randomizer.uniform(4.0, 18.0)))


# {
#   責務: [surface_from_material: 透過素材の参考画像の一部を切り出し、入力画像と同じ大きさの表面素材にする]
#   処理: [1: 切り出す幅と高さを乱数で決める, 2: 切り出す位置を乱数で決める, 3: 切り出して入力画像の大きさへ拡大縮小する]
#   引数: [material: 透過素材の参考画像, size: 出力の大きさ（幅, 高さ）, randomizer: 乱数]
#   戻り値: [Image.Image: 表面素材のRGB画像]
# }
def surface_from_material(material: Image.Image, size: tuple[int, int], randomizer: Random) -> Image.Image:
    """透過素材の参考画像から一部を切り出し、入力画像と同じ大きさの表面素材にする。"""
    source = material.convert("RGB")
    width, height = source.size
    crop_width = randomizer.randint(max(1, width // 2), width)
    crop_height = randomizer.randint(max(1, height // 2), height)
    left = randomizer.randint(0, width - crop_width)
    top = randomizer.randint(0, height - crop_height)
    cropped = source.crop((left, top, left + crop_width, top + crop_height))
    return cropped.resize(size, Image.Resampling.BILINEAR)


# {
#   責務: [apply_translucent_surface: 薄布・フィルム越しに見える入力画像を合成する]
#   処理: [1: 透過の割合と形を作る, 2: 単色または参考素材の表面を作る, 3: 表面と元の画像を合成し、わずかにぼかす]
#   引数: [image: 元の画像, randomizer: 乱数, material: 表面に使う参考画像（None なら単色）]
#   戻り値: [Image.Image: 合成後のRGB画像]
#   補足: [material を渡すと参考画像の一部を表面の色と模様に使う]
# }
def apply_translucent_surface(image: Image.Image, randomizer: Random, material: Image.Image | None = None) -> Image.Image:
    """薄布・フィルム越しに見える入力画像を合成する。

    materialを渡すと、その参考画像の一部を表面素材の色と模様に使う。渡さなければ単色の表面を使う。
    """
    original = image.convert("RGB")
    alpha = Image.composite(alpha_map(original.size, randomizer), Image.new("L", original.size, 0), surface_shape(original.size, randomizer))
    if material is None:
        surface = Image.new("RGB", original.size, surface_color(randomizer))
    else:
        surface = surface_from_material(material, original.size, randomizer)
    result = Image.composite(surface, original, alpha)
    return result.filter(ImageFilter.GaussianBlur(randomizer.uniform(0.0, 0.65)))
