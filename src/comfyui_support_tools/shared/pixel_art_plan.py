from __future__ import annotations

from dataclasses import dataclass

from .pixel_art_core import (
    SIZE_PRESETS,
    PixelGrid,
    downsample_grid,
    limit_palette,
    validate_grid_size,
    validate_palette_limit,
)

# パレット指定名と色数上限の対応（autoは制限なし）
PALETTE_LIMITS: dict[str, int | None] = {
    "auto": None,
    "32": 32,
    "16": 16,
    "8": 8,
    "4": 4,
}

# サイズごとの生成戦略名（大きいサイズほど細部を残し、小さいサイズほどsilhouetteと色の読みやすさを優先する）
_STRATEGY_BY_SIZE: dict[int, str] = {
    256: "illustration",
    192: "illustration",
    128: "illustration",
    96: "character",
    64: "character",
    32: "rpg_sprite",
    16: "tiny_icon",
    8: "symbol",
}


# {
# 責務: [ PixelArtPlan: 1回の変換に必要な目標サイズ・戦略名・色数上限を保持する不変の計画 ]
# フィールド: [ width: 目標の横幅, height: 目標の縦幅, strategy: サイズに応じた生成戦略名, palette: パレット指定名, max_colors: 色数上限（None は制限なし） ]
# 処理: [ なし（検証は build_plan で行う） ]
# 補足: [ 生成モデルは呼ばない。段階1では計画の決定と既存コアによる縮約だけを扱う ]
# }
@dataclass(frozen=True)
class PixelArtPlan:
    width: int
    height: int
    strategy: str
    palette: str
    max_colors: int | None


# {
# 責務: [ select_size_preset: 指定された1辺の長さが標準サイズプリセットに含まれるかを確認して返す ]
# 処理: [ 1: 整数かつboolでないかを確認する, 2: SIZE_PRESETSに含まれるかを確認する ]
# 引数: [ size: 1辺の長さ（256・192・128・96・64・32・16・8のいずれか） ]
# 戻り値: [ int: 検証済みの1辺の長さ ]
# エラー: [ ValueError: 型が不正、またはプリセットに無い場合 ]
# 補足: [ 標準プリセット以外のサイズはここでは受け付けない。任意のWxHの検証はvalidate_grid_sizeに任せる ]
# }
def select_size_preset(size: int) -> int:
    if isinstance(size, bool) or not isinstance(size, int):
        raise ValueError("sizeは整数で指定してください")
    if size not in SIZE_PRESETS:
        raise ValueError(
            f"sizeは標準プリセット {SIZE_PRESETS} のいずれかで指定してください: {size}"
        )
    return size


# {
# 責務: [ strategy_for_size: 1辺の長さに対応する生成戦略名を返す ]
# 処理: [ 1: 標準プリセットとして検証する, 2: 対応表から戦略名を引く ]
# 引数: [ size: 1辺の長さ（標準プリセット）]
# 戻り値: [ str: 生成戦略名 ]
# エラー: [ ValueError: 標準プリセット以外の場合 ]
# }
def strategy_for_size(size: int) -> str:
    return _STRATEGY_BY_SIZE[select_size_preset(size)]


# {
# 責務: [ resolve_palette_limit: パレット指定名を色数上限へ変換する ]
# 処理: [ 1: 指定名が対応表に含まれるかを確認する, 2: 対応する色数上限を返す ]
# 引数: [ palette: パレット指定名（auto・32・16・8・4）]
# 戻り値: [ int | None: 色数上限、autoならNone ]
# エラー: [ ValueError: 対応表に無い指定名の場合 ]
# 補足: [ monochrome・custom palette・画像からのpalette取得は段階1の範囲外として受け付けない ]
# }
def resolve_palette_limit(palette: str) -> int | None:
    if palette not in PALETTE_LIMITS:
        raise ValueError(
            f"paletteは {sorted(PALETTE_LIMITS)} のいずれかで指定してください: {palette}"
        )
    limit = PALETTE_LIMITS[palette]
    validate_palette_limit(limit)
    return limit


# {
# 責務: [ build_plan: 標準サイズとパレット指定から変換計画を作る ]
# 処理: [ 1: サイズを標準プリセットとして検証する, 2: 戦略名を決める, 3: パレット指定を色数上限へ変換する, 4: 目標サイズをvalidate_grid_sizeで確認する, 5: 計画を返す ]
# 引数: [ size: 1辺の長さ（標準プリセット）, palette: パレット指定名（省略時はauto） ]
# 戻り値: [ PixelArtPlan: 変換計画 ]
# エラー: [ ValueError: サイズまたはパレット指定が不正な場合 ]
# 副作用: [ なし ]
# }
def build_plan(size: int, palette: str = "auto") -> PixelArtPlan:
    preset = select_size_preset(size)
    max_colors = resolve_palette_limit(palette)
    validate_grid_size(preset, preset)
    return PixelArtPlan(
        width=preset,
        height=preset,
        strategy=_STRATEGY_BY_SIZE[preset],
        palette=palette,
        max_colors=max_colors,
    )


# {
# 責務: [ apply_plan: 計画に従い、元のグリッドを目標サイズへ縮約してから色数を制限する ]
# 処理: [ 1: downsample_gridで目標サイズの代表色へ縮約する, 2: limit_paletteで色数を上限以内にする ]
# 引数: [ plan: 変換計画, grid: 元のドット絵グリッド ]
# 戻り値: [ PixelGrid: 目標サイズかつ色数制限済みのグリッド ]
# エラー: [ ValueError: 計画の目標サイズまたは色数上限が許容範囲外の場合 ]
# 副作用: [ なし（入力は変更しない） ]
# 補足: [ 縮約を先に行い、色数制限は縮約後の小さいグリッドに対して行う ]
# }
def apply_plan(plan: PixelArtPlan, grid: PixelGrid) -> PixelGrid:
    small = downsample_grid(grid, plan.width, plan.height)
    return limit_palette(small, plan.max_colors)
