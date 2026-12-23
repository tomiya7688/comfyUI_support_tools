"""東華候補評価の検証集計と採用判定（純粋ロジック・第2段階）。

失敗ケースの再現率、誤改善率、校正記録の preset 別集計、新rankerと旧heuristicの検証結果による採用判定を、
与えられた数値と真偽値だけから計算する。画像処理・モデル呼出し・ファイル入出力は行わない。
同じ入力からは必ず同じ結果を返す。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from comfyui_support_tools.shared.touka_evaluation.contract import CalibrationRecord


# {
#   責務: [_require_bool: 真偽値のサンプル項目であることを検証する]
#   処理: [1: bool型か確認する, 2: 違えば理由付きのValueErrorを送出する]
#   引数: [name: エラー表示に使う項目名, value: 検証する値]
#   戻り値: [なし]
#   エラー: [ValueError: bool型でない場合]
# }
def _require_bool(name: str, value: object) -> None:
    if not isinstance(value, bool):
        raise ValueError(f"{name} は真偽値である必要があります")


# {
#   責務: [_require_rate: 率が有限数で0以上1以下であることを検証する]
#   処理: [1: 数値（bool以外）か確認する, 2: 有限数か確認する, 3: 0以上1以下か確認する]
#   引数: [name: エラー表示に使う率の名前, value: 検証する値]
#   戻り値: [なし]
#   エラー: [ValueError: 数値でない、有限数でない、または範囲外の場合]
# }
def _require_rate(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値である必要があります")
    if not math.isfinite(float(value)):
        raise ValueError(f"{name} は有限数である必要があります")
    if not 0.0 <= float(value) <= 1.0:
        raise ValueError(f"{name} は0以上1以下である必要があります")


# {
#   責務: [failure_case_recall: 実際の失敗ケースのうち、ランカーが検出できた割合を求める]
#   処理: [
#     1: サンプルが1件以上あるか確認する
#     2: 各サンプルの真偽値が正しい型か確認する
#     3: 実際に失敗しているサンプルを数える（0件なら再現率を定義できないためエラー）
#     4: 実際の失敗のうち検出されたものの割合を返す
#   ]
#   引数: [samples: (実際に失敗しているか, ランカーが検出したか) の列]
#   戻り値: [float: 0以上1以下の再現率]
#   エラー: [ValueError: サンプルが空、真偽値でない、または実際の失敗が1件もない場合]
# }
def failure_case_recall(samples: Sequence[tuple[bool, bool]]) -> float:
    if not samples:
        raise ValueError("再現率の計算には1件以上のサンプルが必要です")
    actual_failures = 0
    detected = 0
    for is_failure, flagged in samples:
        _require_bool("実際の失敗", is_failure)
        _require_bool("検出", flagged)
        if is_failure:
            actual_failures += 1
            if flagged:
                detected += 1
    if actual_failures == 0:
        raise ValueError("実際の失敗ケースが無いため、再現率を計算できません")
    return detected / actual_failures


# {
#   責務: [false_improvement_rate: 改善と主張したケースのうち、実際には改善していなかった割合を求める]
#   処理: [
#     1: サンプルが1件以上あるか確認する
#     2: 各サンプルの真偽値が正しい型か確認する
#     3: 改善と主張したサンプルを数える（0件なら誤りが無いとして0を返す）
#     4: 主張のうち実際は改善していないものの割合を返す
#   ]
#   引数: [samples: (改善したと主張したか, 実際に改善したか) の列]
#   戻り値: [float: 0以上1以下の誤改善率（低いほど良い）]
#   エラー: [ValueError: サンプルが空、または真偽値でない場合]
# }
def false_improvement_rate(samples: Sequence[tuple[bool, bool]]) -> float:
    if not samples:
        raise ValueError("誤改善率の計算には1件以上のサンプルが必要です")
    claimed = 0
    false_claims = 0
    for claim, actual in samples:
        _require_bool("改善の主張", claim)
        _require_bool("実際の改善", actual)
        if claim:
            claimed += 1
            if not actual:
                false_claims += 1
    if claimed == 0:
        return 0.0
    return false_claims / claimed


# {
#   責務: [ValidationSummary: 1つのrankerの検証結果（順位・失敗・誤改善）を保持する]
#   フィールド: [
#     pairwise_accuracy: 順位一致率（高いほど良い）
#     top1_rate: Top-1正解率（高いほど良い）
#     failure_recall: 失敗ケースの再現率（高いほど良い）
#     false_improvement_rate: 誤改善率（低いほど良い）
#   ]
#   処理: [1: 全ての率が0以上1以下の有限数か検証する]
#   引数: []
#   戻り値: [なし]
#   エラー: [ValueError: 率が範囲外、または有限数でない場合]
# }
@dataclass(frozen=True)
class ValidationSummary:
    pairwise_accuracy: float
    top1_rate: float
    failure_recall: float
    false_improvement_rate: float

    # {
    #   責務: [__post_init__: 検証結果の全ての率を値域で検証する]
    #   処理: [1: 4つの率をそれぞれ0以上1以下で検証する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの率が不正な場合]
    # }
    def __post_init__(self) -> None:
        for name, rate in (
            ("順位一致率", self.pairwise_accuracy),
            ("Top-1正解率", self.top1_rate),
            ("失敗再現率", self.failure_recall),
            ("誤改善率", self.false_improvement_rate),
        ):
            _require_rate(name, rate)


# {
#   責務: [adoption_violations: 新rankerが旧heuristicより悪化した指標の名前を列挙する]
#   処理: [
#     1: 順位一致率・Top-1正解率・失敗再現率は新rankerが基準以上かを比べる
#     2: 誤改善率は新rankerが基準以下かを比べる
#     3: 悪化した指標名を定義順に返す
#   ]
#   引数: [candidate: 新rankerの検証結果, baseline: 旧heuristicの検証結果]
#   戻り値: [tuple[str, ...]: 悪化した指標名の列。空なら悪化なし]
# }
def adoption_violations(
    candidate: ValidationSummary, baseline: ValidationSummary
) -> tuple[str, ...]:
    violations: list[str] = []
    if candidate.pairwise_accuracy < baseline.pairwise_accuracy:
        violations.append("pairwise_accuracy")
    if candidate.top1_rate < baseline.top1_rate:
        violations.append("top1_rate")
    if candidate.failure_recall < baseline.failure_recall:
        violations.append("failure_recall")
    if candidate.false_improvement_rate > baseline.false_improvement_rate:
        violations.append("false_improvement_rate")
    return tuple(violations)


# {
#   責務: [is_adoptable_on_validation: 新rankerが旧heuristicを全指標で下回らないかを判定する]
#   処理: [1: adoption_violationsで悪化した指標を求める, 2: 悪化が1つも無い場合のみ採用可能とする]
#   引数: [candidate: 新rankerの検証結果, baseline: 旧heuristicの検証結果]
#   戻り値: [bool: 採用してよい（全指標で悪化していない）場合True]
# }
def is_adoptable_on_validation(candidate: ValidationSummary, baseline: ValidationSummary) -> bool:
    return not adoption_violations(candidate, baseline)


# {
#   責務: [PresetCalibrationSummary: preset・評価器version・K別の校正結果を、サンプル数で重み付けした集計として保持する]
#   フィールド: [
#     preset: 対象のobject/material preset名
#     evaluator_name: 評価器名
#     evaluator_version: 評価器version
#     spec_fingerprint: 評価器定義の指紋
#     top_k: 包含率を見た上位件数K
#     record_count: 集計に使った校正記録の件数
#     total_sample_count: 集計に使った総サンプル数
#     pairwise_accuracy: サンプル数重み付きの順位一致率
#     top1_rate: サンプル数重み付きのTop-1正解率
#     top_k_inclusion_rate: サンプル数重み付きのTop-K包含率
#   ]
#   処理: [なし（集計結果を保持するだけ）]
#   引数: []
#   戻り値: [なし]
# }
@dataclass(frozen=True)
class PresetCalibrationSummary:
    preset: str
    evaluator_name: str
    evaluator_version: str
    spec_fingerprint: str
    top_k: int
    record_count: int
    total_sample_count: int
    pairwise_accuracy: float
    top1_rate: float
    top_k_inclusion_rate: float


# {
#   責務: [summarize_calibration_by_preset: 校正記録を preset・評価器version・指紋・Kごとにサンプル数で重み付けして集計する]
#   処理: [
#     1: 記録ごとに (preset, 評価器名, version, 指紋, K) を鍵として分類する（異なるversionや指紋は混ぜない）
#     2: 各鍵について sample_count を重みとして3つの率の加重平均を求める
#     3: 鍵の順にソートして返す
#   ]
#   引数: [records: 校正記録の列]
#   戻り値: [tuple[PresetCalibrationSummary, ...]: 鍵ごとの集計。記録が空なら空のtuple]
# }
def summarize_calibration_by_preset(
    records: Sequence[CalibrationRecord],
) -> tuple[PresetCalibrationSummary, ...]:
    groups: dict[tuple[str, str, str, str, int], list[CalibrationRecord]] = {}
    for record in records:
        key = (
            record.preset,
            record.evaluator_name,
            record.evaluator_version,
            record.spec_fingerprint,
            record.top_k,
        )
        groups.setdefault(key, []).append(record)

    summaries: list[PresetCalibrationSummary] = []
    for key in sorted(groups):
        group = groups[key]
        total = sum(item.sample_count for item in group)
        summaries.append(
            PresetCalibrationSummary(
                preset=key[0],
                evaluator_name=key[1],
                evaluator_version=key[2],
                spec_fingerprint=key[3],
                top_k=key[4],
                record_count=len(group),
                total_sample_count=total,
                pairwise_accuracy=sum(item.pairwise_accuracy * item.sample_count for item in group)
                / total,
                top1_rate=sum(item.top1_rate * item.sample_count for item in group) / total,
                top_k_inclusion_rate=sum(
                    item.top_k_inclusion_rate * item.sample_count for item in group
                )
                / total,
            )
        )
    return tuple(summaries)
