from __future__ import annotations

import math
from dataclasses import dataclass

# 工程名（実行順の固定語彙）
STEP_DETECT = "detect"
STEP_MASK = "mask"
STEP_REPLACE = "replace"
STEP_VERIFY = "verify"

# 計画の状態
STATUS_NEEDS_TARGET = "needs_target"
STATUS_PLANNED = "planned"
STATUS_ACCEPTED = "accepted"
STATUS_NEEDS_RETRY = "needs_retry"

# 整合スコアの既定の合格閾値（0.0〜1.0）
DEFAULT_CONSISTENCY_THRESHOLD = 0.7


# {
#   責務: [ReplacementPlan: 差し替えの工程計画を保持する不変データ]
#   処理: [状態と実行順の工程名の並びを1つにまとめて保持する]
#   フィールド: [
#     status: 計画の状態（needs_target / planned / accepted / needs_retry）,
#     steps: 実行順の工程名のタプル（detect / mask / replace / verify の部分列）
#   ]
# }
@dataclass(frozen=True)
class ReplacementPlan:
    status: str
    steps: tuple[str, ...]


# {
#   責務: [_validate_flag: 真偽の入力が bool であることを確認する]
#   処理: [bool 以外の値を TypeError にする]
#   引数: [name: 引数名（エラー文言用）, value: 検証対象の値]
#   戻り値: []
#   エラー: [TypeError: value が bool でない場合]
# }
def _validate_flag(name: str, value: object) -> None:
    if not isinstance(value, bool):
        raise TypeError(f"{name}はbool で指定してください")


# {
#   責務: [_validate_score: 整合スコアが None または 0.0〜1.0 の有限な数であることを確認する]
#   処理: [bool と非有限値を除外し、範囲外を ValueError にする]
#   引数: [score: 整合スコア（None は未評価）]
#   戻り値: []
#   エラー: [ValueError: 型が数値でない、NaN/無限大、または範囲外の場合]
# }
def _validate_score(score: object) -> None:
    if score is None:
        return
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        raise ValueError("consistency_scoreは数値またはNoneで指定してください")
    if not math.isfinite(score) or not 0.0 <= score <= 1.0:
        raise ValueError("consistency_scoreは0.0〜1.0の有限な数で指定してください")


# {
#   責務: [build_replacement_plan: 対象・マスク・整合スコアから差し替えの工程計画を決定的に作る]
#   処理: [
#     1: 対象が無ければ検出のみの needs_target を返す
#     2: 対象があれば detect を入れ、マスクが無い時だけ mask を入れる
#     3: replace と verify を常に続け、整合スコアで状態を決める（未評価は planned）
#   ]
#   引数: [
#     has_target: 差し替え対象キャラクターが指定されているか,
#     has_mask: 対象領域のマスクが既に存在するか,
#     consistency_score: 整合確認のスコア（0.0〜1.0、未評価は None）,
#     threshold: 合格とみなす整合スコアの下限（0.0〜1.0）
#   ]
#   戻り値: [ReplacementPlan: 状態と実行順の工程名のタプル]
#   エラー: [
#     TypeError: has_target または has_mask が bool でない場合,
#     ValueError: consistency_score または threshold が不正な場合
#   ]
# }
def build_replacement_plan(
    has_target: bool,
    has_mask: bool,
    consistency_score: float | None = None,
    threshold: float = DEFAULT_CONSISTENCY_THRESHOLD,
) -> ReplacementPlan:
    _validate_flag("has_target", has_target)
    _validate_flag("has_mask", has_mask)
    _validate_score(consistency_score)
    _validate_score(threshold)

    # 対象が未指定なら、検出だけ行って対象を選んでもらう
    if not has_target:
        return ReplacementPlan(status=STATUS_NEEDS_TARGET, steps=(STEP_DETECT,))

    steps = [STEP_DETECT]
    # マスクが既にあれば作り直さない
    if not has_mask:
        steps.append(STEP_MASK)
    steps.extend([STEP_REPLACE, STEP_VERIFY])

    # 整合スコアが無ければ未評価、閾値以上なら合格、未満なら再試行
    if consistency_score is None:
        status = STATUS_PLANNED
    elif consistency_score >= threshold:
        status = STATUS_ACCEPTED
    else:
        status = STATUS_NEEDS_RETRY
    return ReplacementPlan(status=status, steps=tuple(steps))
