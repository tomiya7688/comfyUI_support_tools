from __future__ import annotations

from collections.abc import Sequence

from .pixel_art_core import (
    MAX_PALETTE_LIMIT,
    PixelGrid,
    RGBA,
    limit_palette,
    validate_palette_limit,
)

# RGB色（各チャンネル0〜255）
_RGB = tuple[int, int, int]
# Oklab色（L, a, b の浮動小数）
_OKLAB = tuple[float, float, float]


# {
# 責務: [ normalize_palette: 指定のパレットを検証し、重複を除いて順序を保つ不変のRGB一覧にする ]
# 処理: [ 1: 空でないことと件数の上限を確認する, 2: 各色がboolでない0〜255の整数3要素かを確認する, 3: 初出順に重複を除いて返す ]
# 引数: [ palette: RGB色の一覧 ]
# 戻り値: [ tuple[_RGB, ...]: 検証済みで重複の無いRGB色の一覧 ]
# エラー: [ ValueError: 空、件数超過、または色の値が不正な場合 ]
# 補足: [ 同じ入力には常に同じ結果を返す。入力のリストは変更しない ]
# }
def normalize_palette(palette: Sequence[Sequence[int]]) -> tuple[_RGB, ...]:
    colors = [tuple(color) for color in palette]
    if not colors:
        raise ValueError("パレットは1色以上で指定してください")
    if len(colors) > MAX_PALETTE_LIMIT:
        raise ValueError(f"パレットは{MAX_PALETTE_LIMIT}色以内で指定してください: {len(colors)}")
    normalized: list[_RGB] = []
    for color in colors:
        if len(color) != 3 or any(
            isinstance(c, bool) or not isinstance(c, int) or not 0 <= c <= 255 for c in color
        ):
            raise ValueError("パレットの色はRGBの3チャンネル（0〜255の整数）で指定してください")
        rgb: _RGB = (color[0], color[1], color[2])
        if rgb not in normalized:
            normalized.append(rgb)
    return tuple(normalized)


# {
# 責務: [ count_opaque_colors: グリッドに含まれる不透明色のRGBの種類数を数える ]
# 処理: [ 1: alphaが0でない画素のRGBを集める, 2: 重複を除いた件数を返す ]
# 引数: [ grid: 数えるドット絵グリッド ]
# 戻り値: [ int: 不透明画素の異なるRGB色の数 ]
# 補足: [ 透明画素（alpha 0）は色数に数えない。既存の limit_palette と同じ基準 ]
# }
def count_opaque_colors(grid: PixelGrid) -> int:
    return len({(px[0], px[1], px[2]) for px in grid.pixels if px[3] != 0})


# {
# 責務: [ extract_palette: 不透明色を上限以内に量子化した後の代表色一覧を求める ]
# 処理: [ 1: 上限を既存の validate_palette_limit で検証する, 2: 既存の limit_palette で量子化する, 3: 量子化後の不透明色を画素の初出順に並べる ]
# 引数: [ grid: 元のドット絵グリッド, max_colors: 代表色の上限（1〜256） ]
# 戻り値: [ tuple[_RGB, ...]: 量子化後の代表色一覧（初出順、透明のみなら空） ]
# エラー: [ ValueError: max_colorsがNone・型不正・範囲外の場合 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 同じ入力には常に同じ結果を返す。代表色の数は max_colors を超えない ]
# }
def extract_palette(grid: PixelGrid, max_colors: int) -> tuple[_RGB, ...]:
    validate_palette_limit(max_colors)
    if max_colors is None:
        raise ValueError("max_colorsは1〜256の整数で指定してください")
    quantized = limit_palette(grid, max_colors)
    seen: dict[_RGB, None] = {}
    for px in quantized.pixels:
        if px[3] != 0:
            seen.setdefault((px[0], px[1], px[2]), None)
    return tuple(seen)


# {
# 責務: [ validate_color_count: グリッドの不透明色数が上限以内かを検証する ]
# 処理: [ 1: 上限がNoneなら検証を終える, 2: 上限を既存の validate_palette_limit で確認する, 3: count_opaque_colors で色数を数える, 4: 上限を超えていればエラーにする ]
# 引数: [ grid: 検証するグリッド, max_colors: 不透明色の上限、Noneは制限なし ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 上限の値が不正、または色数が上限を超える場合 ]
# 補足: [ 量子化の結果が指定の色数に収まっているかを確認する用途 ]
# }
def validate_color_count(grid: PixelGrid, max_colors: int | None) -> None:
    validate_palette_limit(max_colors)
    if max_colors is None:
        return
    actual = count_opaque_colors(grid)
    if actual > max_colors:
        raise ValueError(f"不透明色数が上限を超えています: {actual} > {max_colors}")


# {
# 責務: [ map_to_palette: 各不透明画素を、固定パレットの中で知覚距離（Oklab）が最も近い色へ置き換える ]
# 処理: [ 1: パレットを normalize_palette で検証する, 2: パレット色をOklabへ変換する, 3: 出現する各RGBについて最も近いパレット色を求める（同距離は先頭の色）, 4: alphaを保って行優先で新しいグリッドを作る ]
# 引数: [ grid: 置き換える元グリッド, palette: 固定パレットのRGB一覧 ]
# 戻り値: [ PixelGrid: パレット色へ置き換えたグリッド ]
# エラー: [ ValueError: パレットが不正な場合 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 透明画素（alpha 0）はそのまま残す。同じ入力には常に同じ結果を返す ]
# }
def map_to_palette(grid: PixelGrid, palette: Sequence[Sequence[int]]) -> PixelGrid:
    colors = normalize_palette(palette)
    palette_lab = [_rgb_to_oklab(rgb) for rgb in colors]
    mapping: dict[_RGB, _RGB] = {}
    new_pixels: list[RGBA] = []
    for px in grid.pixels:
        if px[3] == 0:
            new_pixels.append(px)
            continue
        source = (px[0], px[1], px[2])
        if source not in mapping:
            mapping[source] = _nearest_palette_color(source, colors, palette_lab)
        r, g, b = mapping[source]
        new_pixels.append((r, g, b, px[3]))
    return PixelGrid(width=grid.width, height=grid.height, pixels=tuple(new_pixels))


# {
# 責務: [ _nearest_palette_color: 指定色に知覚距離で最も近いパレット色を求める ]
# 処理: [ 1: 指定色をOklabへ変換する, 2: 各パレット色とのOklab二乗距離を求める, 3: 最小距離の色を返す（同距離は先頭の色）]
# 引数: [ rgb: 対象色, colors: パレット色のRGB一覧, palette_lab: colorsに対応するOklab一覧 ]
# 戻り値: [ _RGB: 最も近いパレット色 ]
# }
def _nearest_palette_color(
    rgb: _RGB, colors: Sequence[_RGB], palette_lab: Sequence[_OKLAB]
) -> _RGB:
    target = _rgb_to_oklab(rgb)
    best_index = 0
    best_distance = -1.0
    for index, lab in enumerate(palette_lab):
        distance = sum((lab[i] - target[i]) ** 2 for i in range(3))
        if best_distance < 0.0 or distance < best_distance:
            best_index, best_distance = index, distance
    return colors[best_index]


# {
# 責務: [ _rgb_to_oklab: sRGBの色をOklab色空間（知覚的な均等性を持つ空間）へ変換する ]
# 処理: [ 1: 各チャンネルをsRGBの逆ガンマで線形化する, 2: 線形RGBをLMS空間へ行列変換する, 3: LMSの立方根を取る, 4: Oklabの行列で L, a, b を求める ]
# 引数: [ rgb: sRGBのRGB色（各0〜255）]
# 戻り値: [ _OKLAB: Oklab色（L, a, b）]
# 補足: [ 係数は Björn Ottosson の定義に従う。浮動小数の演算だが、同じ入力には常に同じ結果を返す ]
# }
def _rgb_to_oklab(rgb: _RGB) -> _OKLAB:
    r, g, b = (_linearize(c / 255.0) for c in rgb)
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1.0 / 3.0)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1.0 / 3.0)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1.0 / 3.0)
    lightness = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b_axis = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return (lightness, a, b_axis)


# {
# 責務: [ _linearize: sRGBの1チャンネル値（0〜1）を線形の明るさへ変換する ]
# 処理: [ 1: 0.04045以下なら線形区間の式を使う, 2: それ以外はガンマ補正の式を使う ]
# 引数: [ value: 0〜1に正規化したsRGBのチャンネル値 ]
# 戻り値: [ float: 線形化した値（0〜1）]
# }
def _linearize(value: float) -> float:
    if value <= 0.04045:
        return value / 12.92
    return ((value + 0.055) / 1.055) ** 2.4
