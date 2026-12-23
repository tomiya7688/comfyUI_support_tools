from __future__ import annotations

import math
from dataclasses import dataclass

# 1チャンネルの最大値（8bit）
_CHANNEL_MAX = 255.0
# 輝度換算の係数（ITU-R BT.601のR,G,B重み）
_LUMA_WEIGHTS: tuple[float, float, float] = (0.299, 0.587, 0.114)
# 輝度の標準偏差を不確かさ1.0とみなす基準値
UNCERTAINTY_STD_SCALE = 128.0
# 格子平均の不確かさがこの値以上なら保守的候補へ退避するよう印を立てる
CONSERVATIVE_UNCERTAINTY_THRESHOLD = 0.5


# {
# 責務: [ _clamp01: 値を0.0から1.0の範囲に収める ]
# 処理: [ 1: 値を0.0と1.0の間に丸め込む ]
# 引数: [ value: 対象の実数 ]
# 戻り値: [ float: 0.0以上1.0以下の値 ]
# }
def _clamp01(value: float) -> float:
    return min(1.0, max(0.0, value))


# {
# 責務: [ _check_range: 実数が有限かつ指定範囲内かを検証する ]
# 処理: [ 1: boolでない実数かを確認する, 2: 有限値かを確認する, 3: 範囲内かを確認する ]
# 引数: [ name: エラー表示用の名前, value: 検証する値, low: 下限（含む）, high: 上限（含む）]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、非有限、または範囲外の場合 ]
# }
def _check_range(name: str, value: float, low: float, high: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}は実数で指定してください")
    if not math.isfinite(value):
        raise ValueError(f"{name}は有限の値で指定してください")
    if not low <= value <= high:
        raise ValueError(f"{name}は{low}〜{high}の範囲で指定してください: {value}")


# {
# 責務: [ LocalStatsCell: 1領域の輝度・色の統計量を保持する不変データ ]
# フィールド: [ mean_rgb: 領域内のR,G,Bの平均（各0〜255）, luma_std: 輝度の標準偏差（0〜255）, edge_strength: 平均エッジ強度（0〜255） ]
# 処理: [ 1: 平均色が3要素で各チャンネルが0〜255かを検証する, 2: 標準偏差とエッジ強度が0〜255かを検証する ]
# 補足: [ 統計量は外部（画像読込側）で計算して渡す。本クラスは画像を扱わない ]
# }
@dataclass(frozen=True)
class LocalStatsCell:
    mean_rgb: tuple[float, float, float]
    luma_std: float
    edge_strength: float

    # {
    # 責務: [ __post_init__: 生成直後の統計量の範囲を検証し、平均色を不変のtupleにする ]
    # 処理: [ 1: 平均色を3要素のtupleにする, 2: 各チャンネルを検証する, 3: 標準偏差を検証する, 4: エッジ強度を検証する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 平均色の要素数や値、統計量が範囲外の場合 ]
    # }
    def __post_init__(self) -> None:
        rgb = tuple(self.mean_rgb)
        if len(rgb) != 3:
            raise ValueError("mean_rgbはR,G,Bの3要素で指定してください")
        object.__setattr__(self, "mean_rgb", rgb)
        for channel in rgb:
            _check_range("mean_rgbのチャンネル", channel, 0.0, _CHANNEL_MAX)
        _check_range("luma_std", self.luma_std, 0.0, _CHANNEL_MAX)
        _check_range("edge_strength", self.edge_strength, 0.0, _CHANNEL_MAX)


# {
# 責務: [ LocalStatsGrid: 行優先に並んだ領域統計量の不変グリッド ]
# フィールド: [ width: 横の領域数, height: 縦の領域数, cells: 行優先のLocalStatsCell列（長さは width × height） ]
# 処理: [ 1: 幅と高さが1以上の整数かを検証する, 2: セル数が幅×高さと一致するかを検証する, 3: 各セルの型を検証する ]
# 補足: [ 外部から与える数値のグリッドであり、画像の読み込みは行わない ]
# }
@dataclass(frozen=True)
class LocalStatsGrid:
    width: int
    height: int
    cells: tuple[LocalStatsCell, ...]

    # {
    # 責務: [ __post_init__: 生成直後のグリッドの整合性を検証し、セル列を不変のtupleにする ]
    # 処理: [ 1: セル列をtupleへ変換する, 2: 幅と高さを検証する, 3: セル数を検証する, 4: 各セルの型を検証する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 寸法・セル数・セルの型が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        object.__setattr__(self, "cells", tuple(self.cells))
        for name, value in (("width", self.width), ("height", self.height)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name}は1以上の整数で指定してください")
        if len(self.cells) != self.width * self.height:
            raise ValueError("セル数が幅×高さと一致しません")
        for cell in self.cells:
            if not isinstance(cell, LocalStatsCell):
                raise ValueError("cellsはLocalStatsCellのみで構成してください")


# {
# 責務: [ MaterialEstimate: 領域ごとの透過率・散乱・表面色・不確かさを保持する不変の推定結果 ]
# フィールド: [ width: 横の領域数, height: 縦の領域数, transmittance: 局所透過率（0〜1）, scattering: 散乱強度の指標（0〜1）, surface_color: 推定表面色（RGB、0〜255）, uncertainty: 不確かさ（0〜1）, conservative: 保守的候補への退避を推奨するか ]
# 補足: [ 全て行優先。指標は輝度と統計量からの代理値であり、物理的に校正された透過率ではない ]
# }
@dataclass(frozen=True)
class MaterialEstimate:
    width: int
    height: int
    transmittance: tuple[float, ...]
    scattering: tuple[float, ...]
    surface_color: tuple[tuple[float, float, float], ...]
    uncertainty: tuple[float, ...]
    conservative: bool


# {
# 責務: [ estimate_material: 領域統計量から局所透過率・散乱・表面色・不確かさを決定的に算出する ]
# 処理: [ 1: 基準輝度を検証する, 2: 各セルの輝度を算出する, 3: 輝度を基準輝度で割って透過率の指標にする, 4: エッジの弱さから散乱の指標を求める, 5: 標準偏差から不確かさを求める, 6: 平均不確かさが閾値以上なら保守的印を立てる ]
# 引数: [ grid: 領域統計量の格子, reference_luma: 完全透過とみなす基準輝度（0より大きく255以下） ]
# 戻り値: [ MaterialEstimate: 行優先の推定結果 ]
# エラー: [ ValueError: 基準輝度が範囲外の場合 ]
# 補足: [ 乱数や外部状態を使わないため、同じ入力には常に同じ結果を返す ]
# }
def estimate_material(
    grid: LocalStatsGrid, reference_luma: float = _CHANNEL_MAX
) -> MaterialEstimate:
    _check_range("reference_luma", reference_luma, 0.0, _CHANNEL_MAX)
    if reference_luma <= 0.0:
        raise ValueError("reference_lumaは0より大きい値で指定してください")

    transmittance: list[float] = []
    scattering: list[float] = []
    surface_color: list[tuple[float, float, float]] = []
    uncertainty: list[float] = []
    for cell in grid.cells:
        # 輝度（BT.601重みの加重和）
        luma = sum(w * c for w, c in zip(_LUMA_WEIGHTS, cell.mean_rgb, strict=True))
        transmittance.append(_clamp01(luma / reference_luma))
        # エッジが弱いほどぼけている（散乱が強い）とみなす代理値
        scattering.append(_clamp01(1.0 - cell.edge_strength / _CHANNEL_MAX))
        surface_color.append(cell.mean_rgb)
        uncertainty.append(_clamp01(cell.luma_std / UNCERTAINTY_STD_SCALE))

    mean_uncertainty = sum(uncertainty) / len(uncertainty)
    return MaterialEstimate(
        width=grid.width,
        height=grid.height,
        transmittance=tuple(transmittance),
        scattering=tuple(scattering),
        surface_color=tuple(surface_color),
        uncertainty=tuple(uncertainty),
        conservative=mean_uncertainty >= CONSERVATIVE_UNCERTAINTY_THRESHOLD,
    )
