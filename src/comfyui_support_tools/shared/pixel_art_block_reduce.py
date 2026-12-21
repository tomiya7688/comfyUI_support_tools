from __future__ import annotations

from dataclasses import dataclass

from .pixel_art_core import (
    RGBA,
    PixelGrid,
    compute_cell_bounds,
    downsample_grid,
    validate_grid_size,
)

# 縮約方式の許容値（average: アルファ加重のブロック平均、majority: 代表色の多数決）
REDUCTION_METHODS: tuple[str, ...] = ("average", "majority")


# {
# 責務: [ ReductionSpec: 入力グリッドを縮約する目標サイズと方式を保持する不変の指定 ]
# フィールド: [ width: 目標の横幅, height: 目標の縦幅, method: 縮約方式（REDUCTION_METHODSのいずれか） ]
# 処理: [ 1: 目標サイズを validate_grid_size で検証する, 2: 方式が許容値か確認する ]
# 補足: [ 目標サイズは 8〜256 の整数に限る。入力画像の大きさには依存しない ]
# }
@dataclass(frozen=True)
class ReductionSpec:
    width: int
    height: int
    method: str = "average"

    # {
    # 責務: [ __post_init__: 生成直後に目標サイズと方式を検証する ]
    # 処理: [ 1: validate_grid_size で幅と高さを検証する, 2: 方式がREDUCTION_METHODSに含まれるか確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: サイズが許容範囲外、または方式が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        validate_grid_size(self.width, self.height)
        if self.method not in REDUCTION_METHODS:
            raise ValueError(
                f"methodは{'/'.join(REDUCTION_METHODS)}のいずれかで指定してください: {self.method}"
            )


# {
# 責務: [ reduce_grid: 入力グリッドを指定の目標サイズへ決定的に縮約する ]
# 処理: [ 1: ReductionSpecの方式で分岐する, 2: averageならブロック平均、majorityなら既存の代表色縮約を呼ぶ ]
# 引数: [ grid: 入力のRGBAグリッド, spec: 目標サイズと方式 ]
# 戻り値: [ PixelGrid: 目標サイズの縮約済みグリッド ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 同じ入力と指定には常に同じ結果を返す。目標が入力より大きい場合は最近傍的に拡大する ]
# }
def reduce_grid(grid: PixelGrid, spec: ReductionSpec) -> PixelGrid:
    if spec.method == "majority":
        return downsample_grid(grid, spec.width, spec.height)
    return _reduce_block_average(grid, spec.width, spec.height)


# {
# 責務: [ _reduce_block_average: 各目標セルの範囲をアルファ加重の平均で1画素にまとめる ]
# 処理: [ 1: 縦横のセル区間を求める, 2: 各セルで _average_block により代表画素を求める, 3: 行優先で新しいグリッドを作る ]
# 引数: [ grid: 入力グリッド, width: 目標の横幅, height: 目標の縦幅 ]
# 戻り値: [ PixelGrid: 縮約後のグリッド ]
# }
def _reduce_block_average(grid: PixelGrid, width: int, height: int) -> PixelGrid:
    x_bounds = compute_cell_bounds(grid.width, width)
    y_bounds = compute_cell_bounds(grid.height, height)
    out: list[RGBA] = []
    for y0, y1 in y_bounds:
        for x0, x1 in x_bounds:
            block = [grid.at(x, y) for y in range(y0, y1) for x in range(x0, x1)]
            out.append(_average_block(block))
    return PixelGrid(width=width, height=height, pixels=tuple(out))


# {
# 責務: [ _average_block: 1ブロック内の画素を、アルファで重み付けした平均の1画素にまとめる ]
# 処理: [ 1: アルファの合計を求め、0なら透明を返す, 2: 各RGBチャンネルをアルファ重みの整数平均にする, 3: アルファを四捨五入の平均にする, 4: 平均アルファが0なら透明を返す ]
# 引数: [ block: 縮約対象のRGBA画素列（空でないこと） ]
# 戻り値: [ RGBA: 代表画素 ]
# 補足: [ 透明画素のRGB値は色の平均に寄与させない。整数演算のみで、同じ入力には同じ結果を返す ]
# }
def _average_block(block: list[RGBA]) -> RGBA:
    count = len(block)
    alpha_sum = sum(px[3] for px in block)
    if alpha_sum == 0:
        return (0, 0, 0, 0)
    # 各チャンネルの（アルファ重み付き）合計を、四捨五入の整数除算で平均する
    red = (sum(px[0] * px[3] for px in block) + alpha_sum // 2) // alpha_sum
    green = (sum(px[1] * px[3] for px in block) + alpha_sum // 2) // alpha_sum
    blue = (sum(px[2] * px[3] for px in block) + alpha_sum // 2) // alpha_sum
    alpha = (alpha_sum + count // 2) // count
    if alpha == 0:
        return (0, 0, 0, 0)
    return (red, green, blue, alpha)
