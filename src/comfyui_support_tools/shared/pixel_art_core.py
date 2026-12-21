from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

# RGBA画素（各チャンネル0〜255）
RGBA = tuple[int, int, int, int]
# RGB色（各チャンネル0〜255）
_RGB = tuple[int, int, int]

# Pixel Art Creatorの標準サイズプリセット（大きい順）
SIZE_PRESETS: tuple[int, ...] = (256, 192, 128, 96, 64, 32, 16, 8)
# 1辺の許容最小値
MIN_GRID_SIDE = 8
# 1辺の許容最大値
MAX_GRID_SIDE = 256
# 色数制限の許容最大値（RGBA画素のチャンネル数に合わせた上限）
MAX_PALETTE_LIMIT = 256
# 透明画素の正規化後の値（RGBが違っても透明は同じ色として数える）
_TRANSPARENT: RGBA = (0, 0, 0, 0)
# チャンネル値の最大値（8bit）
_MAX_CHANNEL = 255


# {
# 責務: [ validate_grid_size: 目標グリッドの幅と高さが許容範囲の整数かを検証する ]
# 処理: [ 1: 幅と高さがboolでない整数かを確認する, 2: 各辺がMIN_GRID_SIDEからMAX_GRID_SIDEの範囲かを確認する ]
# 引数: [ width: 目標の横幅, height: 目標の縦幅 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、または範囲外の場合 ]
# 補足: [ SIZE_PRESETSに無い任意のWxHも許容範囲内なら受け付ける ]
# }
def validate_grid_size(width: int, height: int) -> None:
    for name, value in (("width", width), ("height", height)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name}は整数で指定してください")
        if not MIN_GRID_SIDE <= value <= MAX_GRID_SIDE:
            raise ValueError(
                f"{name}は{MIN_GRID_SIDE}〜{MAX_GRID_SIDE}の範囲で指定してください: {value}"
            )


# {
# 責務: [ validate_palette_limit: 色数制限の値がNone（自動）または許容範囲の整数かを検証する ]
# 処理: [ 1: Noneなら検証を終える, 2: boolでない整数かを確認する, 3: 1からMAX_PALETTE_LIMITの範囲かを確認する ]
# 引数: [ max_colors: 上限色数、Noneは制限なし ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、または範囲外の場合 ]
# }
def validate_palette_limit(max_colors: int | None) -> None:
    if max_colors is None:
        return
    if isinstance(max_colors, bool) or not isinstance(max_colors, int):
        raise ValueError("max_colorsは整数またはNoneで指定してください")
    if not 1 <= max_colors <= MAX_PALETTE_LIMIT:
        raise ValueError(
            f"max_colorsは1〜{MAX_PALETTE_LIMIT}の範囲で指定してください: {max_colors}"
        )


# {
# 責務: [ PixelGrid: RGBA画素を行優先で保持する不変のドット絵グリッド ]
# フィールド: [ width: 横幅, height: 縦幅, pixels: 行優先のRGBA画素列（長さは width × height） ]
# 処理: [ 1: 幅と高さが正の整数かを検証する, 2: 画素数が幅×高さと一致するかを検証する, 3: 各画素が4要素で各チャンネルが0〜255かを検証する ]
# 補足: [ 入力画像は任意の大きさを許容する。目標サイズの範囲はvalidate_grid_sizeで別に検証する ]
# }
@dataclass(frozen=True)
class PixelGrid:
    width: int
    height: int
    pixels: tuple[RGBA, ...]

    # {
    # 責務: [ __post_init__: 生成直後のグリッドの整合性を検証し、画素列を不変のtupleにする ]
    # 処理: [ 1: 画素列をtupleへ変換する, 2: 幅と高さを確認する, 3: 画素数を確認する, 4: 各画素のチャンネルを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 寸法・画素数・チャンネル値が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        object.__setattr__(self, "pixels", tuple(tuple(px) for px in self.pixels))
        for name, value in (("width", self.width), ("height", self.height)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name}は1以上の整数で指定してください")
        if len(self.pixels) != self.width * self.height:
            raise ValueError("画素数が幅×高さと一致しません")
        for px in self.pixels:
            if len(px) != 4 or any(
                isinstance(c, bool) or not isinstance(c, int) or not 0 <= c <= _MAX_CHANNEL
                for c in px
            ):
                raise ValueError("画素はRGBAの4チャンネル（0〜255の整数）で指定してください")

    # {
    # 責務: [ at: 指定座標の画素を返す ]
    # 処理: [ 1: 行優先の添字を計算する, 2: 画素を返す ]
    # 引数: [ x: 横座標, y: 縦座標 ]
    # 戻り値: [ RGBA: 指定座標の画素 ]
    # }
    def at(self, x: int, y: int) -> RGBA:
        return self.pixels[y * self.width + x]


# {
# 責務: [ compute_cell_bounds: 元の1軸の長さを目標の分割数へ決定的に割り当てる区間を求める ]
# 処理: [ 1: 各目標セルに対して元の開始位置を floor(i × source / target) で求める, 2: 終了位置を次のセルの開始位置とし、空区間なら1画素分広げる, 3: 区間の一覧を返す ]
# 引数: [ source_length: 元画像の1軸の長さ, target_length: 目標の1軸のセル数 ]
# 戻り値: [ tuple[tuple[int, int], ...]: 各セルの半開区間 [開始, 終了) の一覧 ]
# エラー: [ ValueError: いずれかの長さが1未満の場合 ]
# 補足: [ 目標が元より大きい場合は1画素を複数セルで共有する（最近傍的な拡大） ]
# }
def compute_cell_bounds(source_length: int, target_length: int) -> tuple[tuple[int, int], ...]:
    if source_length < 1 or target_length < 1:
        raise ValueError("長さは1以上で指定してください")
    bounds: list[tuple[int, int]] = []
    for i in range(target_length):
        start = i * source_length // target_length
        end = (i + 1) * source_length // target_length
        if end <= start:
            end = start + 1
        bounds.append((start, end))
    return tuple(bounds)


# {
# 責務: [ downsample_grid: 元画素を目標グリッドの各セルで代表1色に縮約する ]
# 処理: [ 1: 目標サイズを検証する, 2: 縦横のセル区間を求める, 3: 各セルで透明画素を正規化して出現数を数える, 4: 最多色を代表色とし行優先で並べる ]
# 引数: [ grid: 元のドット絵グリッド, width: 目標の横幅, height: 目標の縦幅 ]
# 戻り値: [ PixelGrid: 目標サイズの縮約済みグリッド ]
# エラー: [ ValueError: 目標サイズが許容範囲外の場合 ]
# 補足: [ 同数の色は、セル内で先に出現した色を優先する（決定的な結果）。alphaが0の画素は透明として同一視する ]
# }
def downsample_grid(grid: PixelGrid, width: int, height: int) -> PixelGrid:
    validate_grid_size(width, height)
    x_bounds = compute_cell_bounds(grid.width, width)
    y_bounds = compute_cell_bounds(grid.height, height)
    out: list[RGBA] = []
    for y0, y1 in y_bounds:
        for x0, x1 in x_bounds:
            counts: Counter[RGBA] = Counter()
            for y in range(y0, y1):
                for x in range(x0, x1):
                    counts[_normalize_transparent(grid.at(x, y))] += 1
            # max は同数のとき最初に現れた要素を返すため、出現順で決定的に選ばれる
            out.append(max(counts.items(), key=lambda item: item[1])[0])
    return PixelGrid(width=width, height=height, pixels=tuple(out))


# {
# 責務: [ limit_palette: 不透明画素の色数を上限以内に決定的に量子化する ]
# 処理: [ 1: 上限がNoneなら入力をそのまま返す, 2: 不透明画素のRGB出現数を数える, 3: 色数が上限以内ならそのまま返す, 4: メディアンカットで代表色を作る, 5: 各画素を最も近い代表色へ置き換えalphaは保持する ]
# 引数: [ grid: 量子化する元グリッド, max_colors: 不透明色の上限、Noneは制限なし ]
# 戻り値: [ PixelGrid: 色数を制限したグリッド ]
# エラー: [ ValueError: max_colorsが許容範囲外の場合 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 透明画素（alpha 0）は色数に数えず、そのまま残す。同じ入力には常に同じ結果を返す ]
# }
def limit_palette(grid: PixelGrid, max_colors: int | None) -> PixelGrid:
    validate_palette_limit(max_colors)
    if max_colors is None:
        return grid
    counts: Counter[_RGB] = Counter((px[0], px[1], px[2]) for px in grid.pixels if px[3] != 0)
    if len(counts) <= max_colors:
        return grid
    palette = _build_palette(counts, max_colors)
    mapping = {rgb: _nearest_color(rgb, palette) for rgb in counts}
    new_pixels: list[RGBA] = []
    for px in grid.pixels:
        if px[3] == 0:
            new_pixels.append(px)
            continue
        r, g, b = mapping[(px[0], px[1], px[2])]
        new_pixels.append((r, g, b, px[3]))
    return PixelGrid(width=grid.width, height=grid.height, pixels=tuple(new_pixels))


# {
# 責務: [ _normalize_transparent: alphaが0の画素を透明の代表値へ揃える ]
# 処理: [ 1: alphaが0かを確認する, 2: 0なら透明の代表値を返し、そうでなければ元の画素を返す ]
# 引数: [ px: 判定するRGBA画素 ]
# 戻り値: [ RGBA: 正規化後の画素 ]
# }
def _normalize_transparent(px: RGBA) -> RGBA:
    return _TRANSPARENT if px[3] == 0 else px


# {
# 責務: [ _build_palette: 不透明色の出現数からメディアンカットで上限以内の代表色を作る ]
# 処理: [ 1: 全色を1つの箱に入れる, 2: 色数が上限に届くまで、最も広いチャンネルの幅が最大の箱を選ぶ, 3: 選んだ箱をそのチャンネルでソートし出現数の中央位置で2つに分ける, 4: 各箱の出現数加重平均を代表色にする, 5: 重複を除き順序を保って返す ]
# 引数: [ counts: RGB色と出現数の対応, max_colors: 代表色の上限 ]
# 戻り値: [ list[_RGB]: 決定的な順序の代表色一覧 ]
# 補足: [ 箱の分割は、分割可能な箱（色数2以上）が無くなった時点で終える ]
# }
def _build_palette(counts: Counter[_RGB], max_colors: int) -> list[_RGB]:
    boxes: list[list[tuple[_RGB, int]]] = [sorted(counts.items())]
    while len(boxes) < max_colors:
        best_index = -1
        best_range = -1
        best_channel = 0
        for index, box in enumerate(boxes):
            if len(box) < 2:
                continue
            channel, span = _widest_channel(box)
            if span > best_range:
                best_index, best_range, best_channel = index, span, channel
        if best_index < 0:
            break
        box = boxes.pop(best_index)
        box.sort(key=lambda item: (item[0][best_channel], item[0]))
        split = _median_split(box)
        boxes.insert(best_index, box[split:])
        boxes.insert(best_index, box[:split])
    palette: list[_RGB] = []
    for box in boxes:
        color = _weighted_average(box)
        if color not in palette:
            palette.append(color)
    return palette


# {
# 責務: [ _widest_channel: 箱の中で値の幅が最も大きいチャンネルを求める ]
# 処理: [ 1: 各チャンネルの最大値と最小値の差を求める, 2: 差が最大のチャンネルを、同点なら番号の小さい方として選ぶ ]
# 引数: [ box: RGB色と出現数の組の一覧 ]
# 戻り値: [ tuple[int, int]: チャンネル番号（0〜2）と値の幅 ]
# }
def _widest_channel(box: list[tuple[_RGB, int]]) -> tuple[int, int]:
    best_channel = 0
    best_span = -1
    for channel in range(3):
        values = [rgb[channel] for rgb, _ in box]
        span = max(values) - min(values)
        if span > best_span:
            best_channel, best_span = channel, span
    return best_channel, best_span


# {
# 責務: [ _median_split: ソート済みの箱を出現数の中央位置で分割する位置を求める ]
# 処理: [ 1: 出現数の累計が全体の半分以上になる位置を探す, 2: 両側が空にならないよう1以上len-1以下に収める ]
# 引数: [ box: ソート済みのRGB色と出現数の組の一覧（2要素以上） ]
# 戻り値: [ int: 左側の要素数（1以上len-1以下） ]
# }
def _median_split(box: list[tuple[_RGB, int]]) -> int:
    total = sum(count for _, count in box)
    accumulated = 0
    for index in range(len(box) - 1):
        accumulated += box[index][1]
        if accumulated * 2 >= total:
            return index + 1
    return len(box) - 1


# {
# 責務: [ _weighted_average: 箱内の色を出現数で加重平均し整数のRGBにする ]
# 処理: [ 1: 各チャンネルの出現数加重の和を求める, 2: 四捨五入相当の整数除算で平均を求める ]
# 引数: [ box: RGB色と出現数の組の一覧 ]
# 戻り値: [ _RGB: 加重平均の代表色 ]
# }
def _weighted_average(box: Sequence[tuple[_RGB, int]]) -> _RGB:
    total = sum(count for _, count in box)
    channels = []
    for channel in range(3):
        weighted = sum(rgb[channel] * count for rgb, count in box)
        channels.append((weighted + total // 2) // total)
    return (channels[0], channels[1], channels[2])


# {
# 責務: [ _nearest_color: 代表色の中から、指定色に最も近い色を求める ]
# 処理: [ 1: 各代表色とのRGB二乗距離を求める, 2: 最小距離の色を返す（同距離は先頭の色） ]
# 引数: [ rgb: 対象色, palette: 代表色の一覧（空でないこと） ]
# 戻り値: [ _RGB: 最も近い代表色 ]
# }
def _nearest_color(rgb: _RGB, palette: Sequence[_RGB]) -> _RGB:
    return min(
        palette,
        key=lambda candidate: sum((candidate[i] - rgb[i]) ** 2 for i in range(3)),
    )
