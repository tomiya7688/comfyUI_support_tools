from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# RGB画素（各チャンネル0〜255）
_RGB = tuple[int, int, int]
# 輝度ヒストグラムの区間数（0〜255を等分）
HISTOGRAM_BINS = 8
# 暗転とみなす輝度の上限（この値以下を暗い画素とする）
DARK_LEVEL = 16
# 白飛びとみなす輝度の下限（この値以上を明るい画素とする）
BRIGHT_LEVEL = 240
# チャンネル値の最大値（8bit）
_MAX_CHANNEL = 255
# 理由コード: 暗転
REASON_DARK = "dark"
# 理由コード: 白飛び
REASON_BLOWN_OUT = "blown_out"
# 理由コード: 輝度のばらつきが小さすぎる（単色に近い）
REASON_FLAT = "flat"


# {
# 責務: [ FrameStats: 1フレームの輝度統計量を保持する不変のデータ型 ]
# フィールド: [ pixel_count: 集計した画素数, mean_luma: 輝度の平均（0〜255）, luma_variance: 輝度の分散, dark_ratio: 暗い画素（DARK_LEVEL以下）の割合, bright_ratio: 明るい画素（BRIGHT_LEVEL以上）の割合, histogram: 輝度を等分したHISTOGRAM_BINS区間の画素数 ]
# 補足: [ 判定に使わない情報も後続段階のために保持する ]
# }
@dataclass(frozen=True)
class FrameStats:
    pixel_count: int
    mean_luma: float
    luma_variance: float
    dark_ratio: float
    bright_ratio: float
    histogram: tuple[int, ...]


# {
# 責務: [ LowInfoThresholds: 低情報判定の閾値を保持する不変のデータ型 ]
# フィールド: [ dark_ratio_min: 暗転とみなす暗い画素の割合の下限, bright_ratio_min: 白飛びとみなす明るい画素の割合の下限, luma_variance_min: 低情報とみなす輝度分散の上限（これ未満で単色扱い） ]
# 補足: [ 既定値は暗転・白飛びの割合が95%以上、分散が16未満（標準偏差4未満）を低情報とする ]
# }
@dataclass(frozen=True)
class LowInfoThresholds:
    dark_ratio_min: float = 0.95
    bright_ratio_min: float = 0.95
    luma_variance_min: float = 16.0

    # {
    # 責務: [ __post_init__: 閾値が有効な範囲かを検証する ]
    # 処理: [ 1: 割合の閾値が0〜1かを確認する, 2: 分散の閾値が0以上かを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: 閾値が範囲外の場合 ]
    # }
    def __post_init__(self) -> None:
        for name, value in (
            ("dark_ratio_min", self.dark_ratio_min),
            ("bright_ratio_min", self.bright_ratio_min),
        ):
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{name}は0〜1の範囲で指定してください: {value}")
        if self.luma_variance_min < 0.0:
            raise ValueError(
                f"luma_variance_minは0以上で指定してください: {self.luma_variance_min}"
            )


# {
# 責務: [ LowInfoVerdict: 1フレームの低情報判定結果を保持する不変のデータ型 ]
# フィールド: [ is_low_info: 低情報フレームと判定したか, reasons: 該当した理由コードの tuple（REASON_DARK など、判定順）, stats: 判定に用いた統計量 ]
# 補足: [ reasonsが空のときだけis_low_infoはFalseになる ]
# }
@dataclass(frozen=True)
class LowInfoVerdict:
    is_low_info: bool
    reasons: tuple[str, ...]
    stats: FrameStats


# {
# 責務: [ compute_frame_stats: RGB画素列から輝度の平均・分散・割合・ヒストグラムを求める ]
# 処理: [ 1: 入力がシーケンスかを確認する, 2: 画素が空でないかを確認する, 3: 各画素がシーケンスで各チャンネルが0〜255の整数かを検証する, 4: 各画素の輝度を Rec.601 係数で求める, 5: 平均と分散を求める, 6: 暗い・明るい画素の割合を求める, 7: 輝度をHISTOGRAM_BINSの区間に振り分ける, 8: FrameStatsを作って返す ]
# 引数: [ pixels: 行優先のRGB画素列（list・tupleなどのシーケンス） ]
# 戻り値: [ FrameStats: 集計した輝度統計量 ]
# エラー: [ ValueError: 入力が非シーケンス、画素が空、または画素・チャンネル値が不正な場合（TypeErrorは送出しない） ]
# 補足: [ 透明度（alpha）は扱わない。呼び出し側でRGBへ変換してから渡す ]
# }
def compute_frame_stats(pixels: Sequence[_RGB]) -> FrameStats:
    # 長さを取得する前に型を確認し、ジェネレータや数値などの非シーケンスは ValueError にする
    if not isinstance(pixels, Sequence):
        raise ValueError("画素はlistやtupleなどのシーケンスで指定してください")
    if len(pixels) == 0:
        raise ValueError("画素が1つもありません")
    lumas: list[float] = []
    for px in pixels:
        # 各画素も len を取る前にシーケンスかを確認する（例: [5]、[None]）
        if (
            not isinstance(px, Sequence)
            or len(px) != 3
            or any(
                isinstance(c, bool) or not isinstance(c, int) or not 0 <= c <= _MAX_CHANNEL
                for c in px
            )
        ):
            raise ValueError("画素はRGBの3チャンネル（0〜255の整数）で指定してください")
        r, g, b = px
        # Rec.601 の輝度係数による加重和
        lumas.append(0.299 * r + 0.587 * g + 0.114 * b)

    count = len(lumas)
    mean = sum(lumas) / count
    # 分散は母分散（画素全体の散らばり）として求める
    variance = sum((y - mean) ** 2 for y in lumas) / count
    dark = sum(1 for y in lumas if y <= DARK_LEVEL)
    bright = sum(1 for y in lumas if y >= BRIGHT_LEVEL)
    histogram = [0] * HISTOGRAM_BINS
    for y in lumas:
        # 浮動小数点の誤差で境界がずれないよう整数へ丸めてから、輝度0〜255を等分する（255は最後の区間）
        index = min(round(y) * HISTOGRAM_BINS // (_MAX_CHANNEL + 1), HISTOGRAM_BINS - 1)
        histogram[index] += 1
    return FrameStats(
        pixel_count=count,
        mean_luma=mean,
        luma_variance=variance,
        dark_ratio=dark / count,
        bright_ratio=bright / count,
        histogram=tuple(histogram),
    )


# {
# 責務: [ judge_low_info: フレームの輝度統計量と閾値から低情報フレームかを判定する ]
# 処理: [ 1: 暗い画素の割合が閾値以上なら暗転の理由を加える, 2: 明るい画素の割合が閾値以上なら白飛びの理由を加える, 3: 輝度分散が閾値未満なら単色の理由を加える, 4: 理由の有無で判定結果を作って返す ]
# 引数: [ stats: compute_frame_statsで求めた統計量, thresholds: 判定閾値 ]
# 戻り値: [ LowInfoVerdict: 判定結果と該当理由 ]
# }
def judge_low_info(stats: FrameStats, thresholds: LowInfoThresholds) -> LowInfoVerdict:
    reasons: list[str] = []
    if stats.dark_ratio >= thresholds.dark_ratio_min:
        reasons.append(REASON_DARK)
    if stats.bright_ratio >= thresholds.bright_ratio_min:
        reasons.append(REASON_BLOWN_OUT)
    if stats.luma_variance < thresholds.luma_variance_min:
        reasons.append(REASON_FLAT)
    return LowInfoVerdict(is_low_info=bool(reasons), reasons=tuple(reasons), stats=stats)
