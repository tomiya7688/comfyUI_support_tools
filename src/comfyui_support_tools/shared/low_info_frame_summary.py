from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .low_info_frame_filter import (
    REASON_BLOWN_OUT,
    REASON_DARK,
    REASON_FLAT,
    FrameStats,
    LowInfoThresholds,
    LowInfoVerdict,
    judge_low_info,
)

# 集計の対象となる理由コードの並び（判定順と同じ）
REASON_ORDER = (REASON_DARK, REASON_BLOWN_OUT, REASON_FLAT)


# {
# 責務: [ LowInfoSummary: 複数フレームの判定結果を集計した不変のデータ型 ]
# フィールド: [ total: 集計したフレーム数, low_info_count: 低情報と判定したフレーム数, keep_count: 低情報でないフレーム数, low_info_ratio: 低情報の割合（0〜1）, reason_counts: REASON_ORDER順の (理由コード, 該当フレーム数) の tuple ]
# 補足: [ 1フレームが複数の理由に該当しても、フレーム数は1として数える ]
# }
@dataclass(frozen=True)
class LowInfoSummary:
    total: int
    low_info_count: int
    keep_count: int
    low_info_ratio: float
    reason_counts: tuple[tuple[str, int], ...]


# {
# 責務: [ summarize_verdicts: 判定結果の列を件数と理由別件数に集計する ]
# 処理: [ 1: 判定結果が空でないかを確認する, 2: 判定結果の is_low_info と reasons が整合するかを確認する, 3: 低情報・残すの件数を数える, 4: REASON_ORDER順に理由別の件数を数える, 5: 低情報の割合を求めてLowInfoSummaryを作って返す ]
# 引数: [ verdicts: judge_low_info で求めた判定結果の列 ]
# 戻り値: [ LowInfoSummary: 集計結果 ]
# エラー: [ ValueError: 判定結果が空、または is_low_info と reasons が食い違う場合 ]
# }
def summarize_verdicts(verdicts: Sequence[LowInfoVerdict]) -> LowInfoSummary:
    if len(verdicts) == 0:
        raise ValueError("集計する判定結果が1つもありません")
    for verdict in verdicts:
        if verdict.is_low_info != bool(verdict.reasons):
            raise ValueError("is_low_info と reasons が一致しません")

    total = len(verdicts)
    low_info_count = sum(1 for verdict in verdicts if verdict.is_low_info)
    reason_counts = tuple(
        (reason, sum(1 for verdict in verdicts if reason in verdict.reasons))
        for reason in REASON_ORDER
    )
    return LowInfoSummary(
        total=total,
        low_info_count=low_info_count,
        keep_count=total - low_info_count,
        low_info_ratio=low_info_count / total,
        reason_counts=reason_counts,
    )


# {
# 責務: [ sweep_thresholds: 同じフレーム統計量に対して複数の閾値候補を適用し、閾値ごとの集計を返す ]
# 処理: [ 1: 閾値候補が空でないかを確認する, 2: 閾値候補ごとに全フレームを judge_low_info で判定する, 3: 判定結果を summarize_verdicts で集計する, 4: 閾値候補と同じ順序で集計結果を並べて返す ]
# 引数: [ stats_seq: compute_frame_stats で求めたフレーム統計量の列, candidates: 比較したい閾値候補の列 ]
# 戻り値: [ tuple[LowInfoSummary, ...]: 閾値候補と同じ順序の集計結果 ]
# エラー: [ ValueError: 閾値候補が空、統計量の列が空の場合 ]
# 補足: [ 閾値を変えたときに何件が除外対象になるかを、画像を読まずに比較するために使う ]
# }
def sweep_thresholds(
    stats_seq: Sequence[FrameStats],
    candidates: Sequence[LowInfoThresholds],
) -> tuple[LowInfoSummary, ...]:
    if len(candidates) == 0:
        raise ValueError("比較する閾値候補が1つもありません")
    results: list[LowInfoSummary] = []
    for thresholds in candidates:
        verdicts = [judge_low_info(stats, thresholds) for stats in stats_seq]
        results.append(summarize_verdicts(verdicts))
    return tuple(results)
