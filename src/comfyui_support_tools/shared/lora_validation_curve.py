from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

# 学習ログの1点（ステップ番号と損失値）
LossPoint = tuple[int, float]

# 判定に必要な検証損失の最小点数
MIN_VALIDATION_POINTS = 3
# 過学習とみなす、末尾の連続上昇回数
OVERFIT_PATIENCE = 3
# 未学習とみなす、学習損失の相対改善率の上限（これ未満の改善なら未学習の疑い）
UNDERFIT_MIN_RELATIVE_IMPROVEMENT = 0.05

# 判定ステータス：判定できた
STATUS_OK = "ok"
# 判定ステータス：検証損失の点数が不足している
STATUS_INSUFFICIENT = "insufficient_data"
# 理由コード：過学習（検証損失が末尾で連続上昇）
REASON_OVERFIT = "overfit_validation_rising"
# 理由コード：未学習（学習損失の改善が小さい）
REASON_UNDERFIT = "underfit_train_flat"
# 理由コード：検証損失の点数不足
REASON_INSUFFICIENT = "insufficient_validation_points"


# {
# 責務: [ validate_loss_series: 損失系列の各点が整数ステップと有限の損失値で、ステップが単調増加かを検証し、正規化した不変tupleを返す ]
# 処理: [ 1: 系列をtupleにする, 2: 各点が長さ2で、ステップがbool以外の0以上の整数かを確認する, 3: 損失値がbool以外の有限な数かを確認する, 4: ステップが前の点より大きいかを確認する ]
# 引数: [ series: (ステップ, 損失値) の列, name: エラー表示用の系列名 ]
# 戻り値: [ tuple[LossPoint, ...]: 損失値をfloatに揃えた不変の系列 ]
# エラー: [ ValueError: 形式・型・値・ステップ順が不正な場合 ]
# 補足: [ 空の系列は許容する。判定側で点数不足として扱う ]
# }
def validate_loss_series(series: Sequence[LossPoint], name: str) -> tuple[LossPoint, ...]:
    points: list[LossPoint] = []
    previous_step: int | None = None
    for index, item in enumerate(series):
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            raise ValueError(f"{name}[{index}]は(ステップ, 損失値)の2要素で指定してください")
        step, value = item
        if isinstance(step, bool) or not isinstance(step, int) or step < 0:
            raise ValueError(f"{name}[{index}]のステップは0以上の整数で指定してください: {step}")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name}[{index}]の損失値は数値で指定してください: {value}")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{name}[{index}]の損失値は有限の数で指定してください: {value}")
        # 直前より大きいステップのみ許容する（系列の順序を判定の前提にするため）
        if previous_step is not None and step <= previous_step:
            raise ValueError(
                f"{name}[{index}]のステップは直前（{previous_step}）より大きくしてください: {step}"
            )
        previous_step = step
        points.append((step, number))
    return tuple(points)


# {
# 責務: [ CurveAssessment: 損失曲線の判定結果（最良ステップ・過学習・未学習の兆候）を保持する不変の値 ]
# フィールド: [ status: 判定ステータス, best_step: 最良の検証損失のステップ（判定不能ならNone）, best_loss: 最良の検証損失（判定不能ならNone）, overfit_detected: 過学習の兆候があるか, overfit_start_step: 過学習の起点ステップ（兆候が無ければNone）, underfit_suspected: 未学習の疑いがあるか, validation_monotonic_decreasing: 検証損失が単調減少か, reasons: 理由コードの不変tuple ]
# 補足: [ 点数不足の場合、過学習・未学習の判定は行わず既定値（False・None）にする ]
# }
@dataclass(frozen=True)
class CurveAssessment:
    status: str
    best_step: int | None
    best_loss: float | None
    overfit_detected: bool
    overfit_start_step: int | None
    underfit_suspected: bool
    validation_monotonic_decreasing: bool
    reasons: tuple[str, ...]


# {
# 責務: [ _is_monotonic_decreasing: 損失系列の値が厳密に単調減少しているかを判定する ]
# 処理: [ 1: 点数が2未満ならFalseを返す, 2: 隣接する値がすべて前より小さいかを確認する ]
# 引数: [ points: 検証済みの損失系列 ]
# 戻り値: [ bool: 2点以上で厳密に単調減少ならTrue ]
# }
def _is_monotonic_decreasing(points: Sequence[LossPoint]) -> bool:
    if len(points) < 2:
        return False
    return all(points[i][1] < points[i - 1][1] for i in range(1, len(points)))


# {
# 責務: [ _find_best_point: 検証損失が最小の点を選ぶ（同値は先に出たステップを採用する） ]
# 処理: [ 1: 先頭の点を仮の最良とする, 2: 以降の点を厳密に小さい場合のみ更新する ]
# 引数: [ points: 空でない検証損失系列 ]
# 戻り値: [ LossPoint: 最良の(ステップ, 損失値) ]
# }
def _find_best_point(points: Sequence[LossPoint]) -> LossPoint:
    best = points[0]
    for point in points[1:]:
        if point[1] < best[1]:
            best = point
    return best


# {
# 責務: [ _trailing_rise_count: 検証損失の末尾から続く連続上昇の回数を数える ]
# 処理: [ 1: 末尾から前へ、直前より大きい限り回数を増やす ]
# 引数: [ points: 検証済みの検証損失系列 ]
# 戻り値: [ int: 末尾から続く上昇回数（上昇が無ければ0） ]
# }
def _trailing_rise_count(points: Sequence[LossPoint]) -> int:
    count = 0
    for i in range(len(points) - 1, 0, -1):
        if points[i][1] > points[i - 1][1]:
            count += 1
        else:
            break
    return count


# {
# 責務: [ _relative_improvement: 系列の先頭から末尾への損失の相対改善率を求める ]
# 処理: [ 1: 点数が2未満なら0.0を返す, 2: 先頭値が0なら0.0を返す, 3: (先頭-末尾)÷|先頭| を返す ]
# 引数: [ points: 検証済みの学習損失系列 ]
# 戻り値: [ float: 改善率（正なら減少、負なら増加） ]
# }
def _relative_improvement(points: Sequence[LossPoint]) -> float:
    if len(points) < 2:
        return 0.0
    first = points[0][1]
    last = points[-1][1]
    if first == 0.0:
        return 0.0
    return (first - last) / abs(first)


# {
# 責務: [ evaluate_loss_curve: 学習・検証の損失系列から、最良ステップと過学習・未学習の兆候を決定的に判定する ]
# 処理: [ 1: 両系列を検証する, 2: 検証損失の点数が不足なら点数不足として既定値を返す, 3: 最良の検証損失の点を求める, 4: 末尾の連続上昇が閾値以上なら過学習とし起点を記録する, 5: 学習損失の相対改善率が閾値未満なら未学習の疑いとする, 6: 検証損失の単調減少を求め、理由コードを集める ]
# 引数: [ train_losses: 学習損失の(ステップ, 損失値)列, validation_losses: 検証損失の(ステップ, 損失値)列, min_validation_points: 判定に必要な検証点数, overfit_patience: 過学習とみなす末尾の連続上昇回数, underfit_min_relative_improvement: 未学習とみなす相対改善率の上限 ]
# 戻り値: [ CurveAssessment: 判定結果 ]
# エラー: [ ValueError: 系列が不正、または閾値が範囲外の場合 ]
# 補足: [ 同じ入力には常に同じ結果を返す（乱数・時刻・I/Oを使わない） ]
# }
def evaluate_loss_curve(
    train_losses: Sequence[LossPoint],
    validation_losses: Sequence[LossPoint],
    *,
    min_validation_points: int = MIN_VALIDATION_POINTS,
    overfit_patience: int = OVERFIT_PATIENCE,
    underfit_min_relative_improvement: float = UNDERFIT_MIN_RELATIVE_IMPROVEMENT,
) -> CurveAssessment:
    train = validate_loss_series(train_losses, "train_losses")
    validation = validate_loss_series(validation_losses, "validation_losses")
    if min_validation_points < 1:
        raise ValueError("min_validation_pointsは1以上で指定してください")
    if overfit_patience < 1:
        raise ValueError("overfit_patienceは1以上で指定してください")
    if not math.isfinite(underfit_min_relative_improvement):
        raise ValueError("underfit_min_relative_improvementは有限の数で指定してください")

    monotonic = _is_monotonic_decreasing(validation)

    # 検証点が少ない場合は、誤った判定を避けるため他の判定を行わない
    if len(validation) < min_validation_points:
        return CurveAssessment(
            status=STATUS_INSUFFICIENT,
            best_step=None,
            best_loss=None,
            overfit_detected=False,
            overfit_start_step=None,
            underfit_suspected=False,
            validation_monotonic_decreasing=monotonic,
            reasons=(REASON_INSUFFICIENT,),
        )

    best_step, best_loss = _find_best_point(validation)

    # 末尾の連続上昇が閾値以上なら過学習。上昇の起点（局所的な最小点）を記録する
    rises = _trailing_rise_count(validation)
    overfit = rises >= overfit_patience
    overfit_start_step = validation[len(validation) - 1 - rises][0] if overfit else None

    # 学習損失の改善が小さければ未学習の疑い
    underfit = len(train) >= 2 and _relative_improvement(train) < underfit_min_relative_improvement

    reasons: list[str] = []
    if overfit:
        reasons.append(REASON_OVERFIT)
    if underfit:
        reasons.append(REASON_UNDERFIT)

    return CurveAssessment(
        status=STATUS_OK,
        best_step=best_step,
        best_loss=best_loss,
        overfit_detected=overfit,
        overfit_start_step=overfit_start_step,
        underfit_suspected=underfit,
        validation_monotonic_decreasing=monotonic,
        reasons=tuple(reasons),
    )
