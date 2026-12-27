"""東華の探索予算（精度レベル）を決め、追加の探索に価値があるかを判定する純粋ロジック。

Fast・Balanced・Quality は固定手法ではなく探索予算の段階として定義する。
Auto は入力の confidence・推定難易度・過去履歴の改善量から段階を選ぶ。
生成モデルや GPU は呼ばず、同じ入力からは必ず同じ予算を返す。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .touka_evaluation_history import check_unit_interval

# 固定の精度レベル名（Autoは含まない。Autoは入力から上のいずれかへ解決する）
PRECISION_LEVELS = ("fast", "balanced", "quality")

# 利用者が指定できる値（Autoを含む）
REQUEST_LEVELS = PRECISION_LEVELS + ("auto",)

# Autoの判定しきい値。confidence が高く難易度が低いほど軽い予算を選ぶ
AUTO_FAST_CONFIDENCE = 0.8
AUTO_FAST_DIFFICULTY = 1.0 / 3.0
AUTO_BALANCED_CONFIDENCE = 0.5
AUTO_BALANCED_DIFFICULTY = 2.0 / 3.0

# 履歴の改善量がこの値（秒あたり）を下回る時、Autoは1段階軽い予算にする
MIN_WORTH_GAIN_PER_SECOND = 0.001


# {
#   責務: [SearchBudget: 1回の探索に割り当てる予算の内容を不変の値として保持する]
#   フィールド: [
#     level: 精度レベル名（fast / balanced / quality）
#     generator_count: 使用するgeneratorの数
#     candidate_count: 生成する候補数
#     refinement_iterations: refinementの最大反復回数
#     top_k: 後段へ渡す上位候補数
#     early_stop_min_gain: これを下回る改善が続いたら反復を止める改善量の下限
#     cross_candidate_fusion: 候補をまたぐ融合を行うかどうか
#     extra_backends: 追加backendを使うかどうか
#     temporal_window_scale: 動画で参照する時間窓の倍率（1.0が標準）
#   ]
# }
@dataclass(frozen=True)
class SearchBudget:
    level: str
    generator_count: int
    candidate_count: int
    refinement_iterations: int
    top_k: int
    early_stop_min_gain: float
    cross_candidate_fusion: bool
    extra_backends: bool
    temporal_window_scale: float


# 精度レベルごとの固定の探索予算（段階1の初期値。実測の履歴で後から調整する）
BUDGET_TABLE: dict[str, SearchBudget] = {
    "fast": SearchBudget(
        level="fast",
        generator_count=2,
        candidate_count=4,
        refinement_iterations=1,
        top_k=1,
        early_stop_min_gain=0.05,
        cross_candidate_fusion=False,
        extra_backends=False,
        temporal_window_scale=1.0,
    ),
    "balanced": SearchBudget(
        level="balanced",
        generator_count=3,
        candidate_count=8,
        refinement_iterations=2,
        top_k=3,
        early_stop_min_gain=0.02,
        cross_candidate_fusion=True,
        extra_backends=False,
        temporal_window_scale=1.0,
    ),
    "quality": SearchBudget(
        level="quality",
        generator_count=3,
        candidate_count=16,
        refinement_iterations=4,
        top_k=5,
        early_stop_min_gain=0.01,
        cross_candidate_fusion=True,
        extra_backends=True,
        temporal_window_scale=1.5,
    ),
}


# {
#   責務: [budget_for_level: 固定の精度レベルから探索予算を取り出す]
#   処理: [1: レベル名が固定の段階か確認する, 2: BUDGET_TABLEから予算を取り出す]
#   引数: [level: fast / balanced / quality のいずれか]
#   戻り値: [SearchBudget: そのレベルの探索予算]
#   エラー: [ValueError: 固定の段階に無い名前（autoを含む）]
# }
def budget_for_level(level: str) -> SearchBudget:
    if level not in BUDGET_TABLE:
        raise ValueError(f"固定の精度レベルではありません（autoは解決してから使う）: {level!r}")
    return BUDGET_TABLE[level]


# {
#   責務: [resolve_auto_level: Autoの入力から固定の精度レベルを選ぶ]
#   処理: [1: confidenceと難易度を0.0〜1.0で検査する, 2: 履歴の改善量が有限か確認する（NaNは比較の前に拒否する）, 3: 両方が軽い条件ならfastにする, 4: 中程度ならbalancedにする, 5: それ以外はqualityにする, 6: 履歴の改善量が小さければ1段階軽くする]
#   引数: [
#     input_confidence: 入力の確からしさ（0.0〜1.0。高いほど軽い予算で足りる）
#     input_difficulty: 推定入力難易度（0.0〜1.0）
#     historical_gain_per_second: 過去履歴の秒あたり改善量。Noneなら履歴を使わない
#   ]
#   戻り値: [str: fast / balanced / quality のいずれか]
#   エラー: [ValueError: 入力値が範囲外、または有限の数でない]
# }
def resolve_auto_level(
    input_confidence: float,
    input_difficulty: float,
    historical_gain_per_second: float | None = None,
) -> str:
    confidence = check_unit_interval("input_confidence", input_confidence)
    difficulty = check_unit_interval("input_difficulty", input_difficulty)
    # NaNは「改善不足」と誤判定されるため、比較の前に拒否する
    if historical_gain_per_second is not None and not math.isfinite(historical_gain_per_second):
        raise ValueError(
            f"historical_gain_per_second は有限の数にしてください: {historical_gain_per_second!r}"
        )
    if confidence >= AUTO_FAST_CONFIDENCE and difficulty <= AUTO_FAST_DIFFICULTY:
        level = "fast"
    elif confidence >= AUTO_BALANCED_CONFIDENCE and difficulty <= AUTO_BALANCED_DIFFICULTY:
        level = "balanced"
    else:
        level = "quality"
    if historical_gain_per_second is not None and _is_low_gain(historical_gain_per_second):
        level = _one_step_lighter(level)
    return level


# {
#   責務: [decide_search_budget: 利用者の指定（Autoを含む）から最終的な探索予算を決める]
#   処理: [1: 指定が有効か確認する, 2: autoならresolve_auto_levelで段階を決める, 3: 段階に対応する予算を返す]
#   引数: [
#     request_level: 指定された精度レベル（fast / balanced / quality / auto）
#     input_confidence: Auto時に使う入力の確からしさ（0.0〜1.0）
#     input_difficulty: Auto時に使う推定入力難易度（0.0〜1.0）
#     historical_gain_per_second: Auto時に使う過去履歴の秒あたり改善量。Noneなら使わない
#   ]
#   戻り値: [SearchBudget: 決定した探索予算]
#   エラー: [ValueError: 未知の精度レベル、またはAuto時の入力値が範囲外]
# }
def decide_search_budget(
    request_level: str,
    input_confidence: float = 0.0,
    input_difficulty: float = 1.0,
    historical_gain_per_second: float | None = None,
) -> SearchBudget:
    if request_level not in REQUEST_LEVELS:
        raise ValueError(f"未知の精度レベルです: {request_level!r}")
    if request_level == "auto":
        level = resolve_auto_level(input_confidence, input_difficulty, historical_gain_per_second)
    else:
        level = request_level
    return budget_for_level(level)


# {
#   責務: [should_stop_early: 直近の改善量が小さい状態が続いたら反復を止めるべきかを判定する]
#   処理: [1: patienceを確認する, 2: 反復が足りなければ止めないと返す, 3: 直近patience回の改善量がすべてmin_gain未満なら止めると返す]
#   引数: [
#     iteration_gains: 反復ごとの改善量（反復順）
#     min_gain: 改善量の下限。これ未満が続いたら止める
#     patience: 連続して下限未満になる回数
#   ]
#   戻り値: [bool: 反復を止めるならTrue]
#   エラー: [ValueError: patienceが1未満、またはmin_gainが有限の数でない]
# }
def should_stop_early(iteration_gains: Sequence[float], min_gain: float, patience: int = 1) -> bool:
    if patience < 1:
        raise ValueError("patience は 1 以上にしてください")
    if not math.isfinite(min_gain):
        raise ValueError("min_gain は有限の数にしてください")
    if len(iteration_gains) < patience:
        return False
    recent = iteration_gains[-patience:]
    return all(float(gain) < min_gain for gain in recent)


# {
#   責務: [quality_gain_per_second: 追加の計算に対する品質改善を、秒あたりの改善量で求める]
#   処理: [1: 計算時間の増分が正か確認する, 2: 品質の増分を求める, 3: 増分を計算時間で割る]
#   引数: [
#     quality_before: 追加前の品質
#     quality_after: 追加後の品質
#     seconds_before: 追加前の実行時間（秒）
#     seconds_after: 追加後の実行時間（秒）
#   ]
#   戻り値: [float: 秒あたりの品質改善量（負もありうる）]
#   エラー: [ValueError: 実行時間の増分が正でない、または値が有限でない]
# }
def quality_gain_per_second(
    quality_before: float,
    quality_after: float,
    seconds_before: float,
    seconds_after: float,
) -> float:
    values = (quality_before, quality_after, seconds_before, seconds_after)
    if not all(math.isfinite(float(value)) for value in values):
        raise ValueError("品質と実行時間は有限の数にしてください")
    extra_seconds = seconds_after - seconds_before
    if extra_seconds <= 0:
        raise ValueError("追加の実行時間は正にしてください")
    return (quality_after - quality_before) / extra_seconds


# {
#   責務: [is_worth_more_compute: 秒あたりの改善量が追加計算に見合うかを判定する]
#   処理: [1: 秒あたりの改善量を下限と比べる, 2: 下限以上ならTrueを返す]
#   引数: [gain_per_second: 秒あたりの品質改善量, min_gain_per_second: 見合うとみなす下限]
#   戻り値: [bool: 追加計算に価値があるならTrue]
# }
def is_worth_more_compute(
    gain_per_second: float, min_gain_per_second: float = MIN_WORTH_GAIN_PER_SECOND
) -> bool:
    return gain_per_second >= min_gain_per_second


# {
#   責務: [_is_low_gain: 履歴の秒あたり改善量が見合わない水準かを判定する]
#   処理: [1: 数値の有限性を確認する, 2: 下限と比べる]
#   引数: [gain_per_second: 過去履歴の秒あたり改善量]
#   戻り値: [bool: 見合わないならTrue]
# }
def _is_low_gain(gain_per_second: float) -> bool:
    return not is_worth_more_compute(gain_per_second)


# {
#   責務: [_one_step_lighter: 精度レベルを1段階軽い側へ移す]
#   処理: [1: 段階の並びで1つ前を選ぶ, 2: fastはそのまま返す]
#   引数: [level: 現在の固定の精度レベル]
#   戻り値: [str: 1段階軽いレベル（fastは fast のまま）]
# }
def _one_step_lighter(level: str) -> str:
    order: list[str] = list(PRECISION_LEVELS)
    index = order.index(level)
    return order[max(index - 1, 0)]
