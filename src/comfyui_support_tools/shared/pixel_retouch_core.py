from __future__ import annotations

from collections.abc import Sequence

from .pixel_art_core import RGBA, PixelGrid

# RGB色（各チャンネル0〜255）
_Rgb = tuple[int, int, int]
# 4近傍の相対座標（上・下・左・右）
_NEIGHBOR_OFFSETS: tuple[tuple[int, int], ...] = ((0, -1), (0, 1), (-1, 0), (1, 0))


# {
# 責務: [ _validate_coordinate: 画素座標が整数でグリッド内にあるかを検証する ]
# 処理: [ 1: boolでない整数かを確認する, 2: 横座標と縦座標がグリッドの範囲内かを確認する ]
# 引数: [ grid: 対象のグリッド, x: 横座標, y: 縦座標 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、または範囲外の場合 ]
# }
def _validate_coordinate(grid: PixelGrid, x: int, y: int) -> None:
    for name, value in (("x", x), ("y", y)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name}は整数で指定してください")
    if not (0 <= x < grid.width and 0 <= y < grid.height):
        raise ValueError(f"座標が範囲外です: ({x}, {y})")


# {
# 責務: [ _validate_rgb: RGB色が3チャンネルの0〜255の整数かを検証する ]
# 処理: [ 1: 要素数が3かを確認する, 2: 各チャンネルがboolでない0〜255の整数かを確認する ]
# 引数: [ rgb: 検証するRGB色 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 要素数・型・範囲のいずれかが不正な場合 ]
# }
def _validate_rgb(rgb: Sequence[int]) -> None:
    if len(rgb) != 3 or any(
        isinstance(c, bool) or not isinstance(c, int) or not 0 <= c <= 255 for c in rgb
    ):
        raise ValueError("パレットの色はRGBの3チャンネル（0〜255の整数）で指定してください")


# {
# 責務: [ _nearest_palette_color: 画素のRGBに最も近いパレット色を決定的に選ぶ ]
# 処理: [ 1: 各パレット色とのRGB二乗距離を求める, 2: 距離が最小の色を選ぶ（同距離は先頭の色）]
# 引数: [ rgb: 対象のRGB色, palette: 検証済みの代表色一覧 ]
# 戻り値: [ _Rgb: 最も近いパレット色 ]
# 補足: [ min は同値のとき先頭の要素を返すため、パレットの並び順で決定的に選ばれる ]
# }
def _nearest_palette_color(rgb: _Rgb, palette: Sequence[_Rgb]) -> _Rgb:
    return min(
        palette,
        key=lambda color: sum((rgb[i] - color[i]) ** 2 for i in range(3)),
    )


# {
# 責務: [ apply_pixel_edits: 指定した画素だけを1px単位で差し替えた新しいグリッドを返す ]
# 処理: [ 1: 各編集の座標と画素を検証する, 2: 同一座標の重複が無いかを確認する, 3: 元の画素列を複製して指定位置だけ置き換える, 4: 新しいPixelGridを返す ]
# 引数: [ grid: 元のグリッド, edits: (横座標, 縦座標, RGBA画素) の列 ]
# 戻り値: [ PixelGrid: 差し替え後の新しいグリッド（入力は変更しない） ]
# エラー: [ ValueError: 座標が範囲外・重複している、または画素が不正な場合 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 同じ座標を複数回指定すると、どの値を採るか曖昧になるためエラーにする。編集が空なら入力と同じ内容を返す ]
# }
def apply_pixel_edits(grid: PixelGrid, edits: Sequence[tuple[int, int, RGBA]]) -> PixelGrid:
    seen: set[tuple[int, int]] = set()
    pixels = list(grid.pixels)
    for x, y, px in edits:
        _validate_coordinate(grid, x, y)
        if (x, y) in seen:
            raise ValueError(f"同じ座標が重複しています: ({x}, {y})")
        seen.add((x, y))
        pixels[y * grid.width + x] = tuple(px)
    # 新しい PixelGrid の生成時に画素の型とチャンネル値を再検証する
    return PixelGrid(width=grid.width, height=grid.height, pixels=tuple(pixels))


# {
# 責務: [ snap_to_palette: 不透明画素の色を指定パレット内の最も近い色へ寄せる ]
# 処理: [ 1: パレットが空でなく各色がRGBとして正しいかを検証する, 2: 各画素について透明なら据え置く, 3: 不透明ならRGBを最も近いパレット色へ置き換える, 4: alphaは元の値を保って新しいグリッドを返す ]
# 引数: [ grid: 対象のグリッド, palette: 寄せ先のRGB色の列 ]
# 戻り値: [ PixelGrid: パレット内の色だけで構成された新しいグリッド ]
# エラー: [ ValueError: パレットが空、または色が不正な場合 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 透明画素（alpha 0）は色を寄せず、そのまま残す。同じ入力には常に同じ結果を返す ]
# }
def snap_to_palette(grid: PixelGrid, palette: Sequence[Sequence[int]]) -> PixelGrid:
    if len(palette) == 0:
        raise ValueError("パレットは1色以上で指定してください")
    for rgb in palette:
        _validate_rgb(rgb)
    colors: list[_Rgb] = [(int(r), int(g), int(b)) for r, g, b in palette]
    cache: dict[_Rgb, _Rgb] = {}
    new_pixels: list[RGBA] = []
    for px in grid.pixels:
        if px[3] == 0:
            new_pixels.append(px)
            continue
        rgb = (px[0], px[1], px[2])
        if rgb not in cache:
            cache[rgb] = _nearest_palette_color(rgb, colors)
        r, g, b = cache[rgb]
        new_pixels.append((r, g, b, px[3]))
    return PixelGrid(width=grid.width, height=grid.height, pixels=tuple(new_pixels))


# {
# 責務: [ find_isolated_pixels: 4近傍に同じ画素が1つも無い不透明な孤立画素の座標を求める ]
# 処理: [ 1: 各画素で透明画素を除外する, 2: 上下左右のうち範囲内の隣接画素を調べる, 3: 同一RGBAの隣接が1つも無ければ孤立として記録する, 4: 行優先の座標列を返す ]
# 引数: [ grid: 対象のグリッド ]
# 戻り値: [ tuple[tuple[int, int], ...]: 孤立画素の (横座標, 縦座標) を行優先で並べた列 ]
# 補足: [ 自動削除はせず候補の提示にだけ使う想定。1x1のグリッドでは隣接が無いため、不透明画素は孤立とみなす ]
# }
def find_isolated_pixels(grid: PixelGrid) -> tuple[tuple[int, int], ...]:
    isolated: list[tuple[int, int]] = []
    for y in range(grid.height):
        for x in range(grid.width):
            px = grid.at(x, y)
            if px[3] == 0:
                continue
            if not _has_same_neighbor(grid, x, y, px):
                isolated.append((x, y))
    return tuple(isolated)


# {
# 責務: [ _has_same_neighbor: 指定画素の4近傍に同一RGBAの画素があるかを判定する ]
# 処理: [ 1: 範囲内の4近傍を順に調べる, 2: 同一RGBAが1つでもあればtrueを返す ]
# 引数: [ grid: 対象のグリッド, x: 横座標, y: 縦座標, px: 判定する画素のRGBA ]
# 戻り値: [ bool: 同一画素の隣接があればtrue ]
# }
def _has_same_neighbor(grid: PixelGrid, x: int, y: int, px: RGBA) -> bool:
    for dx, dy in _NEIGHBOR_OFFSETS:
        nx, ny = x + dx, y + dy
        if 0 <= nx < grid.width and 0 <= ny < grid.height and grid.at(nx, ny) == px:
            return True
    return False
