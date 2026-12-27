"""Training Doctor の純粋な判定。損失・検証値の系列から過学習、best checkpoint、推奨LoRA強度を決定的に求める。学習の実行や画像生成は行わない。"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from .contracts.training_doctor import (
    OVERFIT_SIGNAL_NAMES,
    STOP_REASON_COMPLETED,
    STOP_REASON_EARLY_STOP_NO_IMPROVEMENT,
    STOP_REASON_EARLY_STOP_OVERFIT,
    CheckpointMetrics,
    CheckpointScore,
    ScoreTerm,
    StrengthSample,
    TrainingDoctorPolicy,
    TrainingDoctorReport,
    TriggerSample,
)

# 浮動小数点の誤差で閾値の境界が揺れないようにする余白
_EPSILON = 1e-9


# {
#   責務: [_Peaks: それまでのcheckpointの最良値（leakage・memorizationは最小値）を保持する内部用の値]
#   フィールド: [composite: 最良の複合スコア, controllability: 最良のcontrollability, base_preservation: 最良のbase preservation, diversity: 最良のdiversity, leakage: 最小のleakage, memorization: 最小のmemorization]
# }
@dataclass(frozen=True)
class _Peaks:
    composite: float
    controllability: float
    base_preservation: float
    diversity: float
    leakage: float
    memorization: float


# {
#   責務: [_peaks_from: 最初のcheckpointから最良値の初期値を作る]
#   処理: [1: 各評価値をそのまま最良値に写す, 2: _Peaksを返す]
#   引数: [metrics: 最初のcheckpointの評価値, composite: その複合スコア]
#   戻り値: [peaks: 最良値の初期値]
# }
def _peaks_from(metrics: CheckpointMetrics, composite: float) -> _Peaks:
    return _Peaks(
        composite=composite,
        controllability=metrics.controllability,
        base_preservation=metrics.base_preservation,
        diversity=metrics.diversity,
        leakage=metrics.leakage,
        memorization=metrics.memorization,
    )


# {
#   責務: [_update_peaks: 新しいcheckpointを加えて最良値を更新する]
#   処理: [1: 高いほど良い値は最大へ更新する, 2: leakage・memorizationは最小へ更新する, 3: 新しい_Peaksを返す]
#   引数: [peaks: 更新前の最良値, metrics: 追加するcheckpointの評価値, composite: その複合スコア]
#   戻り値: [peaks: 更新後の最良値]
# }
def _update_peaks(peaks: _Peaks, metrics: CheckpointMetrics, composite: float) -> _Peaks:
    return _Peaks(
        composite=max(peaks.composite, composite),
        controllability=max(peaks.controllability, metrics.controllability),
        base_preservation=max(peaks.base_preservation, metrics.base_preservation),
        diversity=max(peaks.diversity, metrics.diversity),
        leakage=min(peaks.leakage, metrics.leakage),
        memorization=min(peaks.memorization, metrics.memorization),
    )


# {
#   責務: [score_checkpoint: 1つのcheckpointの評価値を重み付けして複合スコアと内訳を作る]
#   処理: [
#     1: 肯定的な評価軸（fidelity, controllability, quality, diversity, base_preservation）を重み付きで加算する
#     2: 否定的な評価軸（leakage, memorization）は重み付きで減算する
#     3: 内訳と複合スコアを持つCheckpointScoreを返す
#   ]
#   引数: [metrics: checkpointの評価値, policy: 重みを含む判定ポリシー]
#   戻り値: [score: 過学習signalが空のcheckpoint別スコア]
# }
def score_checkpoint(metrics: CheckpointMetrics, policy: TrainingDoctorPolicy) -> CheckpointScore:
    # (評価軸名, 評価値, 重み, 符号): 符号 +1 は高いほど良い、-1 は高いほど悪い
    axes = (
        ("fidelity", metrics.fidelity, policy.weight_fidelity, 1),
        ("controllability", metrics.controllability, policy.weight_controllability, 1),
        ("quality", metrics.quality, policy.weight_quality, 1),
        ("diversity", metrics.diversity, policy.weight_diversity, 1),
        ("base_preservation", metrics.base_preservation, policy.weight_base_preservation, 1),
        ("leakage", metrics.leakage, policy.weight_leakage, -1),
        ("memorization", metrics.memorization, policy.weight_memorization, -1),
    )
    terms = tuple(
        ScoreTerm(name=name, value=value, contribution=sign * weight * value)
        for name, value, weight, sign in axes
    )
    composite = sum(term.contribution for term in terms)
    return CheckpointScore(
        checkpoint_id=metrics.checkpoint_id,
        step=metrics.step,
        composite=composite,
        terms=terms,
    )


# {
#   責務: [_effective_threshold: 設定閾値から浮動小数点誤差の余白を引き、常に0超の判定閾値を返す]
#   処理: [1: 余白を _EPSILON と閾値の半分のうち小さい方にする, 2: 閾値から余白を引いて返す]
#   引数: [threshold: 設定された閾値（0超）]
#   戻り値: [effective: 判定に使う閾値（0超）]
# }
def _effective_threshold(threshold: float) -> float:
    return threshold - min(_EPSILON, threshold / 2)


# {
#   責務: [_detect_signals: 直前までの最良値と比べて過学習のsignalを列挙する]
#   処理: [
#     1: 複合スコア・controllability・base_preservation・diversityが閾値以上下がったかを見る
#     2: leakage・memorizationが閾値以上上がったかを見る
#     3: OVERFIT_SIGNAL_NAMES の順に検出されたsignal名を返す
#   ]
#   引数: [metrics: 判定対象checkpointの評価値, composite: その複合スコア, peaks: それまでの最良値, policy: 閾値を含む判定ポリシー]
#   戻り値: [signals: 検出されたsignal名のtuple]
# }
def _detect_signals(
    metrics: CheckpointMetrics,
    composite: float,
    peaks: _Peaks,
    policy: TrainingDoctorPolicy,
) -> tuple[str, ...]:
    drop = _effective_threshold(policy.signal_drop_threshold)
    rise = _effective_threshold(policy.leakage_rise_threshold)
    detected = {
        "composite_drop": peaks.composite - composite >= drop,
        "controllability_drop": peaks.controllability - metrics.controllability >= drop,
        "base_preservation_drop": peaks.base_preservation - metrics.base_preservation >= drop,
        "diversity_drop": peaks.diversity - metrics.diversity >= drop,
        "leakage_rise": metrics.leakage - peaks.leakage >= rise,
        "memorization_rise": metrics.memorization - peaks.memorization >= rise,
    }
    return tuple(name for name in OVERFIT_SIGNAL_NAMES if detected[name])


# {
#   責務: [_validate_series: checkpoint系列が判定可能な形か検証する]
#   処理: [1: 空でないか確認する, 2: 要素がCheckpointMetricsか確認する, 3: stepが昇順か、識別子が重複しないかを確認する]
#   引数: [series: checkpoint評価値の系列]
#   戻り値: []
#   エラー: [ValueError: 空、型違い、step非昇順、識別子重複の場合]
# }
def _validate_series(series: Sequence[CheckpointMetrics]) -> None:
    if not series:
        raise ValueError("checkpoint系列は1件以上指定してください")
    if any(not isinstance(metrics, CheckpointMetrics) for metrics in series):
        raise ValueError("checkpoint系列はCheckpointMetricsで指定してください")
    steps = [metrics.step for metrics in series]
    if any(later <= earlier for earlier, later in zip(steps, steps[1:], strict=False)):
        raise ValueError("checkpoint系列のstepは昇順で重複なく指定してください")
    ids = [metrics.checkpoint_id for metrics in series]
    if len(ids) != len(set(ids)):
        raise ValueError("checkpoint_idは重複できません")


# {
#   責務: [select_recommended_strength: LoRA強度の試行から最も高いスコアの強度を選ぶ]
#   処理: [1: スコアの高い順に並べる, 2: 同点なら弱い強度を優先する, 3: 先頭の強度を返す]
#   引数: [samples: 強度ごとの評価試行]
#   戻り値: [strength: 推奨LoRA強度]
#   エラー: [ValueError: 試行が1件もない場合]
# }
def select_recommended_strength(samples: Sequence[StrengthSample]) -> float:
    if not samples:
        raise ValueError("LoRA強度の試行は1件以上指定してください")
    best = min(samples, key=lambda sample: (-sample.score, sample.strength))
    return best.strength


# {
#   責務: [select_recommended_trigger: prompt trigger方式の試行から最も高いスコアの方式を選ぶ]
#   処理: [1: スコアの高い順に並べる, 2: 同点なら方式名の昇順を優先する, 3: 先頭の方式名を返す]
#   引数: [samples: 方式ごとの評価試行]
#   戻り値: [variant: 推奨trigger方式の名前]
#   エラー: [ValueError: 試行が1件もない場合]
# }
def select_recommended_trigger(samples: Sequence[TriggerSample]) -> str:
    if not samples:
        raise ValueError("trigger方式の試行は1件以上指定してください")
    best = min(samples, key=lambda sample: (-sample.score, sample.variant))
    return best.variant


# {
#   責務: [diagnose_training: checkpoint系列から過学習・early stop・best checkpointを決定的に判定して報告を作る]
#   処理: [
#     1: 系列の形式を検証する
#     2: checkpointを順に評価し、直前までの最良値と比べて過学習signalを求める
#     3: 同時signal数が閾値以上なら過学習開始stepを記録する
#     4: 改善なしまたは過学習の連続がpatienceに達したら、そこで停止する
#     5: 評価したcheckpointのうち過学習と判定されていないものから複合スコア最大を選ぶ（同点は先のcheckpoint）
#     6: 推奨強度・推奨triggerが与えられていれば選ぶ
#     7: 停止理由と説明文を付けて報告を返す
#   ]
#   引数: [
#     series: 学習step昇順のcheckpoint評価値
#     policy: 重み・閾値・patienceを含む判定ポリシー
#     strength_samples: best checkpointでのLoRA強度試行（空なら推奨強度は算出しない）
#     trigger_samples: trigger方式の試行（空なら推奨triggerは算出しない）
#   ]
#   戻り値: [report: best/final checkpoint、過学習開始step、推奨値、停止理由を含む報告]
#   エラー: [ValueError: 系列が判定できない形式の場合]
# }
def diagnose_training(
    series: Sequence[CheckpointMetrics],
    policy: TrainingDoctorPolicy,
    strength_samples: Sequence[StrengthSample] = (),
    trigger_samples: Sequence[TriggerSample] = (),
) -> TrainingDoctorReport:
    _validate_series(series)
    # 評価したcheckpointの（評価値, スコア）。停止時点までを保持する
    evaluated: list[tuple[CheckpointMetrics, CheckpointScore]] = []
    peaks: _Peaks | None = None
    consecutive_bad = 0
    overfit_onset_step: int | None = None
    stop_reason = STOP_REASON_COMPLETED
    stop_detail = f"全{len(series)}件のcheckpointを評価し、停止条件に達しませんでした"

    for metrics in series:
        base_score = score_checkpoint(metrics, policy)
        # 最初のcheckpointには比較対象が無いので signal は出ない
        signals = (
            () if peaks is None else _detect_signals(metrics, base_score.composite, peaks, policy)
        )
        score = replace(base_score, overfit_signals=signals)
        evaluated.append((metrics, score))
        flagged = len(signals) >= policy.min_overfit_signals
        if flagged and overfit_onset_step is None:
            overfit_onset_step = metrics.step
        # 改善は最良複合スコアを min_improvement 以上上回ったことで判定する
        improving = (
            peaks is None or score.composite - peaks.composite > policy.min_improvement + _EPSILON
        )
        consecutive_bad = consecutive_bad + 1 if (flagged or not improving) else 0
        peaks = (
            _peaks_from(metrics, score.composite)
            if peaks is None
            else _update_peaks(peaks, metrics, score.composite)
        )
        if consecutive_bad >= policy.patience:
            if flagged:
                stop_reason = STOP_REASON_EARLY_STOP_OVERFIT
                stop_detail = (
                    f"step {metrics.step} で過学習signal {len(signals)} 件"
                    f"（{', '.join(signals)}）が出て、{policy.patience} 回連続で悪化したため停止"
                )
            else:
                stop_reason = STOP_REASON_EARLY_STOP_NO_IMPROVEMENT
                stop_detail = (
                    f"step {metrics.step} まで {policy.patience} 回連続で改善が"
                    f"最小改善量 {policy.min_improvement} を超えなかったため停止"
                )
            break

    # 過学習と判定されていないcheckpointから選ぶ（先頭は必ず対象になる）
    candidates = [
        (metrics, score)
        for metrics, score in evaluated
        if len(score.overfit_signals) < policy.min_overfit_signals
    ]
    best_metrics, best = candidates[0]
    for metrics, score in candidates[1:]:
        if score.composite > best.composite:
            best_metrics, best = metrics, score
    final_score = evaluated[-1][1]

    recommended_strength = (
        select_recommended_strength(strength_samples) if strength_samples else None
    )
    recommended_trigger = select_recommended_trigger(trigger_samples) if trigger_samples else None
    return TrainingDoctorReport(
        best_checkpoint_id=best.checkpoint_id,
        final_checkpoint_id=final_score.checkpoint_id,
        best_score=best.composite,
        overfit_onset_step=overfit_onset_step,
        leakage_score=best_metrics.leakage,
        base_preservation=best_metrics.base_preservation,
        recommended_strength=recommended_strength,
        recommended_trigger=recommended_trigger,
        scores=tuple(score for _, score in evaluated),
        stop_reason=stop_reason,
        stop_detail=stop_detail,
    )
