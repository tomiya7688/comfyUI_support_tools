from __future__ import annotations

from dataclasses import dataclass

from .pixel_art_core import (
    PixelGrid,
    downsample_grid,
    limit_palette,
    validate_grid_size,
    validate_palette_limit,
)

# 変換手順の正規の順序（先に縮約し、その後に目標サイズのセルで色数を制限する）
PLAN_STEPS: tuple[str, ...] = ("downsample", "limit_palette")


# {
# 責務: [ ConversionPlan: 目標サイズと色数上限を保持する、変換の不変な計画データ ]
# フィールド: [ width: 目標の横幅, height: 目標の縦幅, max_colors: 不透明色の上限（Noneは制限なし） ]
# 処理: [ 1: 目標サイズを検証する, 2: 色数上限を検証する ]
# 補足: [ 画像や画素を持たず、同じ計画は何度適用しても同じ結果になる ]
# }
@dataclass(frozen=True)
class ConversionPlan:
    width: int
    height: int
    max_colors: int | None = None

    # {
    # 責務: [ __post_init__: 生成直後の計画が許容範囲の値かを検証する ]
    # 処理: [ 1: 目標サイズをvalidate_grid_sizeで検証する, 2: 色数上限をvalidate_palette_limitで検証する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 目標サイズまたは色数上限が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        validate_grid_size(self.width, self.height)
        validate_palette_limit(self.max_colors)


# {
# 責務: [ build_conversion_plan: 目標サイズと色数上限から変換計画を作る ]
# 処理: [ 1: ConversionPlanを生成して検証する, 2: 検証済みの計画を返す ]
# 引数: [ width: 目標の横幅, height: 目標の縦幅, max_colors: 不透明色の上限、Noneは制限なし ]
# 戻り値: [ ConversionPlan: 検証済みの変換計画 ]
# エラー: [ ValueError: 目標サイズまたは色数上限が許容範囲外の場合 ]
# }
def build_conversion_plan(width: int, height: int, max_colors: int | None = None) -> ConversionPlan:
    return ConversionPlan(width=width, height=height, max_colors=max_colors)


# {
# 責務: [ apply_conversion_plan: 計画どおりに縮約と色数制限を行い、目標サイズのグリッドを返す ]
# 処理: [ 1: downsample_gridで目標サイズへ縮約する, 2: limit_paletteで色数を制限する, 3: 結果を返す ]
# 引数: [ grid: 元のドット絵グリッド, plan: 適用する変換計画 ]
# 戻り値: [ PixelGrid: 目標サイズかつ色数上限以内のグリッド ]
# エラー: [ ValueError: 計画の値が不正な場合（通常は build_conversion_plan で検出済み） ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 同じ入力と計画には常に同じ結果を返す。色数は縮約後のセルで数える ]
# }
def apply_conversion_plan(grid: PixelGrid, plan: ConversionPlan) -> PixelGrid:
    reduced = downsample_grid(grid, plan.width, plan.height)
    return limit_palette(reduced, plan.max_colors)
