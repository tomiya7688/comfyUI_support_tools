"""Touka Shape/Appearance 候補の純粋ロジック（Issue #65 段階1）。

画像・モデル・GUI・外部コマンドを使わず、数値の形状仮説と色候補を決定的に作り、
観測色への再投影距離で並べ替え、反復の各段で候補を絞る。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

# チャンネル値の最大値（8bit）
_MAX_CHANNEL = 255
# 色の provenance（観測由来 / 推論による補完）
PROVENANCE_OBSERVED = "observed"
PROVENANCE_INFERRED = "inferred"
_PROVENANCES = (PROVENANCE_OBSERVED, PROVENANCE_INFERRED)
# 推論由来の色に課す既定のペナルティ（観測一致より推定量を抑える）
_DEFAULT_INFERENCE_PENALTY = 0.5


# {
#   責務: [ShapeHypothesis: 形状仮説1件を数値パラメータと信頼度の組で不変に保持する]
#   フィールド: [shape_id: 仮説の識別子, params: 形状パラメータの有限な数値列, confidence: 形状信頼度（0〜1）, source: 生成元の識別子]
#   処理: [識別子・パラメータ・信頼度の範囲を検証する]
# }
@dataclass(frozen=True)
class ShapeHypothesis:
    shape_id: str
    params: tuple[float, ...]
    confidence: float
    source: str

    # {
    #   責務: [ShapeHypothesis.__post_init__: 生成直後に各フィールドを検証する]
    #   処理: [空でない識別子、有限なparams、0〜1の信頼度を確認する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 不正なフィールドがある場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.shape_id, str) or not self.shape_id:
            raise ValueError("shape_idは空でない文字列で指定してください")
        if not self.params or not all(_is_finite_number(value) for value in self.params):
            raise ValueError("paramsは1個以上の有限な数値で指定してください")
        if not _is_finite_number(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidenceは0〜1の有限な数で指定してください")
        if not isinstance(self.source, str) or not self.source:
            raise ValueError("sourceは空でない文字列で指定してください")


# {
#   責務: [ColorCandidate: 色1件を#RGB値とprovenanceの組で不変に保持する]
#   フィールド: [rgb: 0〜255の整数3個の組, provenance: observed（観測由来）またはinferred（推論補完）]
#   処理: [チャンネル範囲とprovenanceの値を検証する]
# }
@dataclass(frozen=True)
class ColorCandidate:
    rgb: tuple[int, int, int]
    provenance: str

    # {
    #   責務: [ColorCandidate.__post_init__: 生成直後にrgbとprovenanceを検証する]
    #   処理: [3チャンネルが0〜255の整数か、provenanceが既知の値かを確認する]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 不正なrgbまたはprovenanceの場合]
    # }
    def __post_init__(self) -> None:
        if len(self.rgb) != 3 or not all(_is_channel(value) for value in self.rgb):
            raise ValueError("rgbは0〜255の整数3個で指定してください")
        if self.provenance not in _PROVENANCES:
            raise ValueError("provenanceはobservedかinferredで指定してください")


# {
#   責務: [FusionCandidate: 形状仮説と色候補の組と、そのスコアを不変に保持する]
#   フィールド: [shape: 形状仮説, color: 色候補, score: 再投影・形状一致のスコア（大きいほど良い）, iteration: 生成された反復段（初期は0）]
#   処理: [スコアを保持し、同じ入力で同じ値になるようにする]
# }
@dataclass(frozen=True)
class FusionCandidate:
    shape: ShapeHypothesis
    color: ColorCandidate
    score: float
    iteration: int


# {
#   責務: [RefinementStep: 反復1段分のスコア変化と採用数を保持する]
#   フィールド: [iteration: 反復段の番号（1始まり）, best_score_before: 段の前の最良スコア, best_score_after: 段の後の最良スコア, accepted: 改善して採用された更新数]
#   処理: [採用された更新数とスコア変化を記録する]
# }
@dataclass(frozen=True)
class RefinementStep:
    iteration: int
    best_score_before: float
    best_score_after: float
    accepted: int


# {
#   責務: [RefinementResult: 反復Refinementの最終候補、各段の履歴、保証候補を不変に保持する]
#   フィールド: [candidates: #81へ返す候補（スコア降順、保証候補を必ず含む）, history: 各段のスコア変化, initial_best_score: 反復前の最良スコア, conservative: 保守的な保証候補]
#   処理: [refinement前後のスコアを比較できる情報を保持する]
# }
@dataclass(frozen=True)
class RefinementResult:
    candidates: tuple[FusionCandidate, ...]
    history: tuple[RefinementStep, ...]
    initial_best_score: float
    conservative: FusionCandidate


# {
#   責務: [_is_finite_number: 値がbool以外の有限な実数かを判定する]
#   処理: [bool以外の数値型かを確認し、NaNと無限大を除外する]
#   引数: [value: 判定対象の値]
#   戻り値: [bool: 有限な実数ならTrue]
# }
def _is_finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


# {
#   責務: [_is_channel: 値が0〜255の整数かを判定する]
#   処理: [bool以外の整数で範囲内かを確認する]
#   引数: [value: 判定対象の値]
#   戻り値: [bool: 有効なチャンネル値ならTrue]
# }
def _is_channel(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= _MAX_CHANNEL


# {
#   責務: [_validate_observed: 観測色の一覧が空でなく、すべて有効なRGBかを検証する]
#   処理: [空でないことと各要素の3チャンネル範囲を確認する]
#   引数: [observed_rgbs: 観測色（RGB組）の一覧]
#   戻り値: []
#   エラー: [ValueError: 観測色が空、または不正なRGBを含む場合]
# }
def _validate_observed(observed_rgbs: tuple[tuple[int, int, int], ...]) -> None:
    if not observed_rgbs:
        raise ValueError("観測色は1色以上必要です")
    for rgb in observed_rgbs:
        if len(rgb) != 3 or not all(_is_channel(value) for value in rgb):
            raise ValueError("観測色は0〜255の整数3個のRGBで指定してください")


# {
#   責務: [build_shape_hypotheses: 基準形状から決定的に形状仮説の一覧を作る]
#   処理: [先頭に基準形状そのものを置き、残りは種付きの乱数で各パラメータを±spread以内にずらす]
#   引数: [base_params: 基準形状の数値列, count: 作る仮説数（1以上）, spread: ずらし幅（0以上）, seed: 乱数の種, source: 生成元の識別子]
#   戻り値: [tuple[ShapeHypothesis, ...]: 同じ引数なら常に同じ一覧]
#   エラー: [ValueError: 引数が範囲外または不正な場合]
# }
def build_shape_hypotheses(
    base_params: tuple[float, ...],
    count: int,
    spread: float,
    seed: int,
    source: str = "generated",
) -> tuple[ShapeHypothesis, ...]:
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("countは1以上の整数で指定してください")
    if not _is_finite_number(spread) or spread < 0:
        raise ValueError("spreadは0以上の有限な数で指定してください")
    base = ShapeHypothesis("base", tuple(base_params), 1.0, source)
    rng = random.Random(f"shape:{seed}")
    hypotheses = [base]
    for index in range(1, count):
        params = tuple(value + rng.uniform(-spread, spread) for value in base.params)
        hypotheses.append(
            ShapeHypothesis(f"{source}.{index}", params, _round_confidence(index, count), source)
        )
    return tuple(hypotheses)


# {
#   責務: [_round_confidence: 生成順の位置から形状信頼度を決める]
#   処理: [先頭ほど高く、後ろほど低い値を0〜1の範囲で返す]
#   引数: [index: 生成順の番号（0始まり）, count: 全体の件数]
#   戻り値: [float: 0〜1の信頼度]
# }
def _round_confidence(index: int, count: int) -> float:
    return round(1.0 - index / count, 6)


# {
#   責務: [accept_shape_hypotheses: 形状仮説の一覧から受理できるものだけを残し、除外した識別子を返す]
#   処理: [同じshape_idの2件目以降を除外し、数値・信頼度が不正なものを除外する]
#   引数: [hypotheses: 形状仮説の候補一覧]
#   戻り値: [tuple[tuple[ShapeHypothesis, ...], tuple[str, ...]]: 受理した仮説と除外した識別子]
# }
def accept_shape_hypotheses(
    hypotheses: tuple[ShapeHypothesis, ...],
) -> tuple[tuple[ShapeHypothesis, ...], tuple[str, ...]]:
    accepted: list[ShapeHypothesis] = []
    rejected: list[str] = []
    seen: set[str] = set()
    for hypothesis in hypotheses:
        if hypothesis.shape_id in seen:
            rejected.append(hypothesis.shape_id)
            continue
        seen.add(hypothesis.shape_id)
        accepted.append(hypothesis)
    return tuple(accepted), tuple(rejected)


# {
#   責務: [build_color_candidates: 観測色から色候補を作り、補完色（平均）を推論由来として加える]
#   処理: [重複を除いた観測色をobservedとして並べ、2色以上なら平均色をinferredとして末尾に加える]
#   引数: [observed_rgbs: 観測色（RGB組）の一覧]
#   戻り値: [tuple[ColorCandidate, ...]: 観測由来の色、続いて必要なら推論由来の色]
#   エラー: [ValueError: 観測色が空または不正な場合]
# }
def build_color_candidates(
    observed_rgbs: tuple[tuple[int, int, int], ...],
) -> tuple[ColorCandidate, ...]:
    _validate_observed(observed_rgbs)
    unique = sorted({tuple(rgb) for rgb in observed_rgbs})
    candidates = [ColorCandidate(rgb, PROVENANCE_OBSERVED) for rgb in unique]
    if len(unique) >= 2:
        mean = tuple(
            round(sum(rgb[channel] for rgb in unique) / len(unique)) for channel in range(3)
        )
        candidates.append(ColorCandidate(mean, PROVENANCE_INFERRED))
    return tuple(candidates)


# {
#   責務: [reprojection_distance: 色を観測色群へ再投影したときの最近傍までのRGB距離を求める]
#   処理: [各観測色とのユークリッド距離を計算し、最小値を返す]
#   引数: [rgb: 再投影する色, observed_rgbs: 観測色（RGB組）の一覧]
#   戻り値: [float: 最近傍観測色までのRGB距離（0以上）]
#   エラー: [ValueError: 観測色が空または不正な場合]
# }
def reprojection_distance(
    rgb: tuple[int, int, int],
    observed_rgbs: tuple[tuple[int, int, int], ...],
) -> float:
    _validate_observed(observed_rgbs)
    return min(math.dist(rgb, observed) for observed in observed_rgbs)


# {
#   責務: [score_candidate: 形状と色の組を、観測一致・形状一致・推論量の観点でスコア化する]
#   処理: [色の再投影距離と形状の目標との距離を負の値で減らし、推論由来の色には固定ペナルティを加える]
#   引数: [shape: 形状仮説, color: 色候補, observed_rgbs: 観測色の一覧, shape_target: 観測から求めた目標形状の数値列, inference_penalty: 推論由来の色に課すペナルティ（0以上）]
#   戻り値: [float: 大きいほど良いスコア（上限0）]
#   エラー: [ValueError: 形状の次元が目標と違う、または引数が範囲外の場合]
# }
def score_candidate(
    shape: ShapeHypothesis,
    color: ColorCandidate,
    observed_rgbs: tuple[tuple[int, int, int], ...],
    shape_target: tuple[float, ...],
    inference_penalty: float = _DEFAULT_INFERENCE_PENALTY,
) -> float:
    if len(shape.params) != len(shape_target):
        raise ValueError("形状パラメータの次元が目標と一致しません")
    if not _is_finite_number(inference_penalty) or inference_penalty < 0:
        raise ValueError("inference_penaltyは0以上の有限な数で指定してください")
    color_term = reprojection_distance(color.rgb, observed_rgbs)
    shape_term = math.dist(shape.params, shape_target)
    penalty = inference_penalty if color.provenance == PROVENANCE_INFERRED else 0.0
    return -(color_term + shape_term + penalty)


# {
#   責務: [rank_candidates: 形状と色の組を再投影スコアで評価し、良い順に並べる]
#   処理: [各組のスコアを計算し、スコア降順、同点はshape_idとRGBの順で決定的に並べる]
#   引数: [pairs: (形状仮説, 色候補, 反復段)の一覧, observed_rgbs: 観測色の一覧, shape_target: 目標形状の数値列, inference_penalty: 推論由来の色に課すペナルティ]
#   戻り値: [tuple[FusionCandidate, ...]: スコア降順の候補]
# }
def rank_candidates(
    pairs: tuple[tuple[ShapeHypothesis, ColorCandidate, int], ...],
    observed_rgbs: tuple[tuple[int, int, int], ...],
    shape_target: tuple[float, ...],
    inference_penalty: float = _DEFAULT_INFERENCE_PENALTY,
) -> tuple[FusionCandidate, ...]:
    scored = [
        FusionCandidate(
            shape,
            color,
            score_candidate(shape, color, observed_rgbs, shape_target, inference_penalty),
            iteration,
        )
        for shape, color, iteration in pairs
    ]
    scored.sort(key=lambda item: (-item.score, item.shape.shape_id, item.color.rgb))
    return tuple(scored)


# {
#   責務: [_perturb_candidate: 親候補から1段分の子候補（形状を少しずらし、色を最近傍観測色へ寄せたもの）を作る]
#   処理: [種付きの乱数で形状を±stepの範囲でずらし、色は最近傍観測色へstepの割合だけ近づける]
#   引数: [parent: 親の候補, observed_rgbs: 観測色の一覧, iteration: 反復段の番号, seed: 乱数の種, step: 1段の変化量（0より大きく1以下）]
#   戻り値: [tuple[ShapeHypothesis, ColorCandidate]: 子の形状仮説と色候補]
# }
def _perturb_candidate(
    parent: FusionCandidate,
    observed_rgbs: tuple[tuple[int, int, int], ...],
    iteration: int,
    seed: int,
    step: float,
) -> tuple[ShapeHypothesis, ColorCandidate]:
    rng = random.Random(f"perturb:{seed}:{iteration}:{parent.shape.shape_id}")
    params = tuple(value + rng.uniform(-step, step) for value in parent.shape.params)
    shape = ShapeHypothesis(
        f"{parent.shape.shape_id}>{iteration}",
        params,
        parent.shape.confidence,
        parent.shape.source,
    )
    nearest = min(observed_rgbs, key=lambda observed: math.dist(parent.color.rgb, observed))
    moved = tuple(
        round(value + (target - value) * step)
        for value, target in zip(parent.color.rgb, nearest, strict=True)
    )
    color = ColorCandidate(moved, parent.color.provenance)
    return shape, color


# {
#   責務: [refine_candidates: 仮説→再投影→照合→更新を複数段繰り返し、改善した更新だけを採用する]
#   処理: [初期候補を評価して上位keep件を残し、各段で子候補を作って親より良い場合だけ置き換え、採用が無い段で打ち切る]
#   引数: [initial: 初期の形状仮説と色候補の組の一覧, observed_rgbs: 観測色の一覧, shape_target: 目標形状の数値列, iterations: 最大反復段数（0以上）, keep: 各段で残す候補数（1以上）, seed: 乱数の種, step: 1段の変化量（0より大きく1以下）, inference_penalty: 推論由来の色に課すペナルティ]
#   戻り値: [RefinementResult: 最終候補、段ごとのスコア変化、反復前の最良スコア、保証候補]
#   エラー: [ValueError: 初期候補が空、または引数が範囲外の場合]
# }
def refine_candidates(
    initial: tuple[tuple[ShapeHypothesis, ColorCandidate], ...],
    observed_rgbs: tuple[tuple[int, int, int], ...],
    shape_target: tuple[float, ...],
    iterations: int,
    keep: int,
    seed: int,
    step: float = 0.25,
    inference_penalty: float = _DEFAULT_INFERENCE_PENALTY,
) -> RefinementResult:
    _validate_observed(observed_rgbs)
    if not initial:
        raise ValueError("初期候補は1件以上必要です")
    if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 0:
        raise ValueError("iterationsは0以上の整数で指定してください")
    if isinstance(keep, bool) or not isinstance(keep, int) or keep < 1:
        raise ValueError("keepは1以上の整数で指定してください")
    if not _is_finite_number(step) or not 0.0 < step <= 1.0:
        raise ValueError("stepは0より大きく1以下の有限な数で指定してください")

    ranked = rank_candidates(
        tuple((shape, color, 0) for shape, color in initial),
        observed_rgbs,
        shape_target,
        inference_penalty,
    )
    initial_best = ranked[0].score
    kept = ranked[:keep]
    history: list[RefinementStep] = []
    for iteration in range(1, iterations + 1):
        updated: list[FusionCandidate] = []
        accepted = 0
        for parent in kept:
            shape, color = _perturb_candidate(parent, observed_rgbs, iteration, seed, step)
            child_score = score_candidate(
                shape, color, observed_rgbs, shape_target, inference_penalty
            )
            if child_score > parent.score:
                updated.append(FusionCandidate(shape, color, child_score, iteration))
                accepted += 1
            else:
                updated.append(parent)
        before = kept[0].score
        kept = list(
            rank_candidates(
                tuple((item.shape, item.color, item.iteration) for item in updated),
                observed_rgbs,
                shape_target,
                inference_penalty,
            )[:keep]
        )
        history.append(RefinementStep(iteration, before, kept[0].score, accepted))
        if accepted == 0:
            break

    conservative = build_conservative_candidate(
        initial[0][0], observed_rgbs, shape_target, inference_penalty
    )
    final = list(kept)
    if not any(
        item.shape.shape_id == conservative.shape.shape_id and item.color == conservative.color
        for item in final
    ):
        final.append(conservative)
    final.sort(key=lambda item: (-item.score, item.shape.shape_id, item.color.rgb))
    return RefinementResult(tuple(final), tuple(history), initial_best, conservative)


# {
#   責務: [build_conservative_candidate: 基準形状と観測色から必ず作れる保守的な候補を作る]
#   処理: [基準形状に、観測色の平均へ最も近い観測由来の色を組み合わせてスコア化する]
#   引数: [base: 基準の形状仮説, observed_rgbs: 観測色の一覧, shape_target: 目標形状の数値列, inference_penalty: 推論由来の色に課すペナルティ]
#   戻り値: [FusionCandidate: 観測由来の色だけを使う保守的な候補（反復段0）]
#   エラー: [ValueError: 観測色が空または不正な場合]
# }
def build_conservative_candidate(
    base: ShapeHypothesis,
    observed_rgbs: tuple[tuple[int, int, int], ...],
    shape_target: tuple[float, ...],
    inference_penalty: float = _DEFAULT_INFERENCE_PENALTY,
) -> FusionCandidate:
    _validate_observed(observed_rgbs)
    unique = sorted({tuple(rgb) for rgb in observed_rgbs})
    mean = tuple(sum(rgb[channel] for rgb in unique) / len(unique) for channel in range(3))
    nearest = min(unique, key=lambda rgb: math.dist(rgb, mean))
    color = ColorCandidate(nearest, PROVENANCE_OBSERVED)
    score = score_candidate(base, color, observed_rgbs, shape_target, inference_penalty)
    return FusionCandidate(base, color, score, 0)
