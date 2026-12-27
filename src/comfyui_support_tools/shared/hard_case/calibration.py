"""confidence の校正評価（純粋ロジック）。

raw の confidence を確率として扱わず、正誤との対応を bin ごとに集計して
expected calibration error（ECE）と、高confidenceの誤りを別枠で返す。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from comfyui_support_tools.shared.hard_case._validation import (
    require_int_at_least,
    require_text,
    require_unit_interval,
)


# {
#   責務: [CalibrationSample: 1件の予測confidenceと正誤を保持する]
#   フィールド: [
#     case_id: 評価ケースのID
#     confidence: 予測のconfidence（0から1）
#     correct: 正解なら True
#   ]
# }
@dataclass(frozen=True)
class CalibrationSample:
    case_id: str
    confidence: float
    correct: bool

    # {
    #   責務: [__post_init__: 評価サンプルの項目を検証する]
    #   処理: [
    #     1: case_id が空でないか確認する
    #     2: confidence が0から1の範囲か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        require_text("case_id", self.case_id)
        require_unit_interval("confidence", self.confidence)


# {
#   責務: [ReliabilityBin: confidence の1区間における件数・平均confidence・正解率を保持する]
#   フィールド: [
#     lower: 区間の下限（含む）
#     upper: 区間の上限（最後の区間のみ含む）
#     count: 区間の件数
#     mean_confidence: 区間内の平均confidence（件数0ならNone）
#     accuracy: 区間内の正解率（件数0ならNone）
#   ]
# }
@dataclass(frozen=True)
class ReliabilityBin:
    lower: float
    upper: float
    count: int
    mean_confidence: float | None
    accuracy: float | None


# {
#   責務: [reliability_bins: confidence を等幅の区間に分けて正誤を集計する]
#   処理: [
#     1: n_bins が1以上か確認する
#     2: 各サンプルの区間番号を求める（1.0 は最後の区間に入れる）
#     3: 区間ごとに件数・平均confidence・正解率を求める
#   ]
#   引数: [samples: 評価サンプルの列, n_bins: 区間数]
#   戻り値: [bins: 下限の小さい順の区間列]
#   エラー: [ValueError: n_bins が不正な場合]
# }
def reliability_bins(
    samples: Sequence[CalibrationSample], n_bins: int = 10
) -> tuple[ReliabilityBin, ...]:
    require_int_at_least("n_bins", n_bins, 1)
    buckets: list[list[CalibrationSample]] = [[] for _ in range(n_bins)]
    for sample in samples:
        index = min(int(sample.confidence * n_bins), n_bins - 1)
        buckets[index].append(sample)

    bins: list[ReliabilityBin] = []
    for index, members in enumerate(buckets):
        count = len(members)
        mean_confidence = sum(m.confidence for m in members) / count if count else None
        accuracy = sum(1 for m in members if m.correct) / count if count else None
        bins.append(
            ReliabilityBin(
                lower=index / n_bins,
                upper=(index + 1) / n_bins,
                count=count,
                mean_confidence=mean_confidence,
                accuracy=accuracy,
            )
        )
    return tuple(bins)


# {
#   責務: [expected_calibration_error: 区間ごとの平均confidenceと正解率の差の加重平均を求める]
#   処理: [
#     1: サンプルが空でないか確認する
#     2: reliability_bins で区間ごとに集計する
#     3: 件数で重み付けした |正解率 - 平均confidence| の和を求める
#   ]
#   引数: [samples: 評価サンプルの列, n_bins: 区間数]
#   戻り値: [ece: 0以上1以下の校正誤差]
#   エラー: [ValueError: サンプルが空、または n_bins が不正な場合]
# }
def expected_calibration_error(samples: Sequence[CalibrationSample], n_bins: int = 10) -> float:
    if not samples:
        raise ValueError("校正誤差の計算には1件以上のサンプルが必要です")
    total = len(samples)
    error = 0.0
    for item in reliability_bins(samples, n_bins):
        if item.count == 0:
            continue
        error += (item.count / total) * abs(item.accuracy - item.mean_confidence)
    return error


# {
#   責務: [high_confidence_errors: confidence が閾値以上なのに誤ったサンプルを別枠で抽出する]
#   処理: [
#     1: 閾値が0から1の範囲か確認する
#     2: 正解でかつ閾値以上のサンプルを除く
#     3: confidence の高い順（同点は case_id 順）に並べる
#   ]
#   引数: [samples: 評価サンプルの列, threshold: 高confidenceとみなす下限]
#   戻り値: [errors: 高confidenceの誤りの列]
#   エラー: [ValueError: threshold が範囲外の場合]
# }
def high_confidence_errors(
    samples: Sequence[CalibrationSample], threshold: float = 0.8
) -> tuple[CalibrationSample, ...]:
    require_unit_interval("threshold", threshold)
    errors = [s for s in samples if not s.correct and s.confidence >= threshold]
    errors.sort(key=lambda s: (-s.confidence, s.case_id))
    return tuple(errors)
