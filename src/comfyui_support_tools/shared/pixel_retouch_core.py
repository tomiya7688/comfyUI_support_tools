from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from .pixel_art_core import RGBA, PixelGrid, limit_palette

# RGB色（各チャンネル0〜255）
_RGB = tuple[int, int, int]
# チャンネル値の最大値（8bit）
_MAX_CHANNEL = 255


# {
# 責務: [ _check_rgba: 4チャンネルの画素を検証し、不変のRGBAとして返す ]
# 処理: [ 1: 4要素であることを確認する, 2: 各チャンネルがbool以外の0〜255の整数かを確認する, 3: tupleにして返す ]
# 引数: [ px: 検証する画素 ]
# 戻り値: [ RGBA: 検証済みの画素 ]
# エラー: [ ValueError: 要素数やチャンネル値が不正な場合 ]
# }
def _check_rgba(px: Sequence[int]) -> RGBA:
    if len(px) != 4 or any(
        isinstance(c, bool) or not isinstance(c, int) or not 0 <= c <= _MAX_CHANNEL for c in px
    ):
        raise ValueError("画素はRGBAの4チャンネル（0〜255の整数）で指定してください")
    return (px[0], px[1], px[2], px[3])


# {
# 責務: [ _check_rgb: RGB色を検証し、不変のRGBとして返す ]
# 処理: [ 1: 3要素であることを確認する, 2: 各チャンネルがbool以外の0〜255の整数かを確認する, 3: tupleにして返す ]
# 引数: [ rgb: 検証する色 ]
# 戻り値: [ _RGB: 検証済みのRGB色 ]
# エラー: [ ValueError: 要素数やチャンネル値が不正な場合 ]
# }
def _check_rgb(rgb: Sequence[int]) -> _RGB:
    if len(rgb) != 3 or any(
        isinstance(c, bool) or not isinstance(c, int) or not 0 <= c <= _MAX_CHANNEL for c in rgb
    ):
        raise ValueError("色はRGBの3チャンネル（0〜255の整数）で指定してください")
    return (rgb[0], rgb[1], rgb[2])


# {
# 責務: [ PixelEdit: 1画素の置換指示（座標と置換後のRGBA）を表す不変の値 ]
# フィールド: [ x: 横座標, y: 縦座標, color: 置換後のRGBA画素 ]
# 処理: [ 1: 座標がbool以外の0以上の整数かを検証する, 2: colorを4チャンネルのRGBAとして検証する ]
# エラー: [ ValueError: 座標や色の型・範囲が不正な場合 ]
# 補足: [ グリッド内に収まるかは apply_pixel_edits で検証する ]
# }
@dataclass(frozen=True)
class PixelEdit:
    x: int
    y: int
    color: RGBA

    # {
    # 責務: [ __post_init__: 生成直後の座標と色を検証し、色を不変のtupleにする ]
    # 処理: [ 1: 座標を確認する, 2: 色を4チャンネルとして検証する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 座標・色が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        for name, value in (("x", self.x), ("y", self.y)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name}は0以上の整数で指定してください")
        object.__setattr__(self, "color", _check_rgba(self.color))


# {
# 責務: [ apply_pixel_edits: 指定画素を1px単位で置換した新しいグリッドを返す ]
# 処理: [ 1: 編集列を一覧にする, 2: 各編集の座標がグリッド内かを確認する, 3: 同一座標への重複指定を拒否する, 4: 行優先の画素列の該当位置を置き換える, 5: 新しいPixelGridを返す ]
# 引数: [ grid: 元のドット絵グリッド, edits: 置換指示の列 ]
# 戻り値: [ PixelGrid: 置換後の新しいグリッド ]
# エラー: [ TypeError: editsにPixelEdit以外が含まれる場合 ]
# エラー: [ ValueError: 座標がグリッド外、または同一座標が重複する場合 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 同一座標への複数指定は、どちらが優先か曖昧になるため拒否する ]
# }
def apply_pixel_edits(grid: PixelGrid, edits: Sequence[PixelEdit]) -> PixelGrid:
    edit_list = list(edits)
    pixels = list(grid.pixels)
    seen: set[tuple[int, int]] = set()
    for edit in edit_list:
        if not isinstance(edit, PixelEdit):
            raise TypeError("editsはPixelEditの列で指定してください")
        if edit.x >= grid.width or edit.y >= grid.height:
            raise ValueError(f"座標がグリッドの外です: ({edit.x}, {edit.y})")
        key = (edit.x, edit.y)
        if key in seen:
            raise ValueError(f"同じ座標への置換が重複しています: ({edit.x}, {edit.y})")
        seen.add(key)
        pixels[edit.y * grid.width + edit.x] = edit.color
    return PixelGrid(width=grid.width, height=grid.height, pixels=tuple(pixels))


# {
# 責務: [ list_palette: 不透明画素のRGB色を出現数の多い順に一覧にする ]
# 処理: [ 1: alphaが0でない画素のRGBを数える, 2: 出現数の降順、同数はRGBの昇順で並べる, 3: 一覧を返す ]
# 引数: [ grid: 対象のドット絵グリッド ]
# 戻り値: [ tuple[_RGB, ...]: 決定的な順序のRGB色一覧（不透明画素が無ければ空） ]
# 副作用: [ なし ]
# }
def list_palette(grid: PixelGrid) -> tuple[_RGB, ...]:
    counts: Counter[_RGB] = Counter((px[0], px[1], px[2]) for px in grid.pixels if px[3] != 0)
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return tuple(rgb for rgb, _ in ordered)


# {
# 責務: [ reduce_palette: 不透明色の数を上限以内に縮減する（pixel_art_coreの色数制限を再利用する） ]
# 処理: [ 1: limit_paletteへ上限を渡す, 2: 縮減後のグリッドを返す ]
# 引数: [ grid: 元のドット絵グリッド, max_colors: 不透明色の上限、Noneは制限なし ]
# 戻り値: [ PixelGrid: 色数を制限したグリッド ]
# エラー: [ ValueError: max_colorsが許容範囲外の場合 ]
# 副作用: [ なし（入力は変更しない） ]
# }
def reduce_palette(grid: PixelGrid, max_colors: int | None) -> PixelGrid:
    return limit_palette(grid, max_colors)


# {
# 責務: [ apply_palette: 指定したパレットの色へ、不透明画素を最も近い色に置き換える ]
# 処理: [ 1: パレットが空でないこと、各色が有効なRGBであることを検証する, 2: 不透明画素のRGBごとに最も近いパレット色を求める, 3: alphaを保持して画素を置き換える, 4: 透明画素はそのまま残す ]
# 引数: [ grid: 元のドット絵グリッド, palette: 使用する色のRGB一覧 ]
# 戻り値: [ PixelGrid: パレットに従って置換した新しいグリッド ]
# エラー: [ ValueError: パレットが空、または色が不正な場合 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 距離はRGBの二乗距離、同距離は指定順で先頭の色を選ぶ（決定的な結果）]
# }
def apply_palette(grid: PixelGrid, palette: Sequence[_RGB]) -> PixelGrid:
    if len(palette) == 0:
        raise ValueError("パレットは1色以上で指定してください")
    colors = tuple(_check_rgb(rgb) for rgb in palette)
    mapping: dict[_RGB, _RGB] = {}
    new_pixels: list[RGBA] = []
    for px in grid.pixels:
        if px[3] == 0:
            new_pixels.append(px)
            continue
        rgb = (px[0], px[1], px[2])
        if rgb not in mapping:
            mapping[rgb] = _nearest_palette_color(rgb, colors)
        r, g, b = mapping[rgb]
        new_pixels.append((r, g, b, px[3]))
    return PixelGrid(width=grid.width, height=grid.height, pixels=tuple(new_pixels))


# {
# 責務: [ _nearest_palette_color: パレットの中から指定色に最も近い色を求める ]
# 処理: [ 1: 各パレット色とのRGB二乗距離を求める, 2: 最小距離の色を返す（同距離は先頭の色） ]
# 引数: [ rgb: 対象色, palette: 検証済みのパレット（空でないこと） ]
# 戻り値: [ _RGB: 最も近いパレット色 ]
# }
def _nearest_palette_color(rgb: _RGB, palette: Sequence[_RGB]) -> _RGB:
    return min(
        palette,
        key=lambda candidate: sum((candidate[i] - rgb[i]) ** 2 for i in range(3)),
    )
