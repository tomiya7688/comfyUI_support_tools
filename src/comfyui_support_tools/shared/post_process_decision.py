"""判定結果と探索予算から、次に行う一手（PostProcessDecision）を決める純粋ロジック。

Evaluate -> Decide -> Repair/Retry/Fallback -> Re-evaluate の Decide 段階を担う。
生成Backendを直接操作せず、採用・局所repair・parameter調整・backend切替・再生成などの
意図を payload として返す。実行は生成側（Commander / Processing）が行う。
採用可能な候補（keep / warn）があれば最高スコアを選ぶ。無ければ最高スコアの要求判定を基に次の一手を決め、
予算超過・スコア停滞・同一失敗の反復のいずれかに当たれば停止する。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from comfyui_support_tools.shared.compute_budget import (
    NEXT_BUDGET_MODE,
    BudgetUsage,
    ComputeBudget,
    budget_for_mode,
    exhausted_limit,
)
from comfyui_support_tools.shared.regen_decision import (
    ACCEPTABLE_DECISIONS,
    REGENERATE_DECISIONS,
    CandidateVerdict,
)

# 行動を要求する判定。採用可能・再生成以外に、局所repair・parameter・backend・予算・人の確認を含む。
ACTIONABLE_DECISIONS = REGENERATE_DECISIONS | frozenset(
    {"local_repair", "parameter_adjust", "switch_backend", "escalate_budget", "manual_review"}
)


# {
#   責務: [CandidateFinding: 1候補の判定（CandidateVerdict）と行動に必要な補助情報を表す]
#   フィールド: [
#     verdict: 候補ID・判定・スコアを持つ CandidateVerdict
#     confidence: 判定の確からしさ（0以上1以下の有限な数値）
#     target_region: 局所repairの対象領域（空でないdict）。無ければNone
#     parameter_delta: parameter調整の差分（空でないdict）。無ければNone
#     preferred_backend: 切替先のBackend名（空でない文字列）。無ければNone
#     reasons: 判定の根拠を示す文字列の列
#   ]
#   処理: [1: 生成直後に各補助情報の型と値の範囲を検証する]
#   エラー: [ValueError: confidence・各補助情報が不正な場合]
# }
@dataclass(frozen=True)
class CandidateFinding:
    verdict: CandidateVerdict
    confidence: float = 1.0
    target_region: Mapping[str, Any] | None = None
    parameter_delta: Mapping[str, Any] | None = None
    preferred_backend: str | None = None
    reasons: tuple[str, ...] = ()

    # {
    #   責務: [__post_init__: 候補判定の補助情報を検証し、dictを写しに置き換える]
    #   処理: [
    #     1: verdictがCandidateVerdictか確認する
    #     2: confidenceが0以上1以下の有限な数値か確認する
    #     3: target_region・parameter_deltaが指定されていれば空でないdictか確認し写しにする
    #     4: preferred_backendが指定されていれば空でない文字列か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの補助情報が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.verdict, CandidateVerdict):
            raise ValueError("verdict は CandidateVerdict で指定してください")
        if (
            isinstance(self.confidence, bool)
            or not isinstance(self.confidence, (int, float))
            or not math.isfinite(self.confidence)
            or not 0.0 <= self.confidence <= 1.0
        ):
            raise ValueError("confidence は0以上1以下の有限な数値で指定してください")
        for name in ("target_region", "parameter_delta"):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, Mapping) or not value:
                    raise ValueError(f"{name} は空でない dict かNoneで指定してください")
                object.__setattr__(self, name, dict(value))
        if self.preferred_backend is not None and (
            not isinstance(self.preferred_backend, str) or not self.preferred_backend.strip()
        ):
            raise ValueError("preferred_backend は空でない文字列かNoneで指定してください")
        object.__setattr__(self, "reasons", tuple(self.reasons))


# {
#   責務: [StopPolicy: 探索を早期停止する基準（スコア停滞・同一失敗の反復）を表す]
#   フィールド: [
#     min_improvement: 停滞とみなす改善量の下限（0以上の有限な数値）
#     stall_window: 改善を見る試行の数（1以上の整数）
#     repeat_window: 同一失敗が続いたとみなす試行の数（1以上の整数）
#   ]
#   処理: [1: 生成直後に各基準の型と値の範囲を検証する]
#   エラー: [ValueError: いずれかの基準が不正な場合]
# }
@dataclass(frozen=True)
class StopPolicy:
    min_improvement: float = 0.01
    stall_window: int = 3
    repeat_window: int = 3

    # {
    #   責務: [__post_init__: 停止基準の値が範囲内か検証する]
    #   処理: [
    #     1: min_improvementが0以上の有限な数値か確認する
    #     2: stall_window・repeat_windowが1以上の整数か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if (
            isinstance(self.min_improvement, bool)
            or not isinstance(self.min_improvement, (int, float))
            or not math.isfinite(self.min_improvement)
            or self.min_improvement < 0
        ):
            raise ValueError("min_improvement は0以上の有限な数値で指定してください")
        for name in ("stall_window", "repeat_window"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} は1以上の整数で指定してください")


# {
#   責務: [PostProcessDecision: 次に行う一手と、その根拠・対象・予算を表すpayload]
#   フィールド: [
#     action: 次の一手（keep / reroll / local_repair / parameter_adjust / switch_backend / escalate_budget / manual_review / none）
#     reasons: 決定の理由を示す日本語の文字列の列
#     scores: 候補IDから評価値への対応（入力順）
#     confidence: 主要候補の判定の確からしさ
#     candidate_refs: 入力に含まれた候補IDの列（入力順）
#     selected_candidate_id: keep の時に採用する候補ID。それ以外はNone
#     target_region: local_repair の対象領域。無ければNone
#     parameter_delta: parameter_adjust の差分。無ければNone
#     preferred_backend: switch_backend の切替先。無ければNone
#     next_budget: escalate_budget の時の次の予算。無ければNone
#     stop_reason: 停止した理由（none の時のみ）。それ以外はNone
#   ]
#   処理: [1: 生成直後に action の種類と各フィールドの整合を検証する]
#   エラー: [ValueError: action が未知、または action と selected_candidate_id の組み合わせが不整合な場合]
# }
@dataclass(frozen=True)
class PostProcessDecision:
    action: str
    reasons: tuple[str, ...]
    scores: Mapping[str, float]
    confidence: float
    candidate_refs: tuple[str, ...]
    selected_candidate_id: str | None = None
    target_region: Mapping[str, Any] | None = None
    parameter_delta: Mapping[str, Any] | None = None
    preferred_backend: str | None = None
    next_budget: ComputeBudget | None = None
    stop_reason: str | None = None

    # {
    #   責務: [__post_init__: 決定の action と補助フィールドの組み合わせが整合するか検証する]
    #   処理: [
    #     1: actionが既知の行動か確認する
    #     2: keep のときだけ selected_candidate_id が必要であることを確認する
    #     3: none のときだけ stop_reason が必要であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 組み合わせが不整合な場合]
    # }
    def __post_init__(self) -> None:
        if self.action not in _KNOWN_ACTIONS:
            raise ValueError(f"未対応の action です: {self.action!r}")
        if (self.action == "keep") != (self.selected_candidate_id is not None):
            raise ValueError("selected_candidate_id は keep のときだけ指定してください")
        if (self.action == "none") != (self.stop_reason is not None):
            raise ValueError("stop_reason は none のときだけ指定してください")


# 決定の action として返す値の一覧。
_KNOWN_ACTIONS = frozenset(
    {
        "keep",
        "reroll",
        "local_repair",
        "parameter_adjust",
        "switch_backend",
        "escalate_budget",
        "manual_review",
        "none",
    }
)


# {
#   責務: [decide_next_step: 判定列と予算・使用量・履歴から次の一手を決める]
#   処理: [
#     1: 引数の型と値の範囲を検証し、候補IDの重複が無いか確認する
#     2: 採用可能な候補（keep / warn）があれば最高スコアを選び keep を返す（同点は入力順）
#     3: 行動を要求する候補の中から最高スコアの候補を主要候補とする
#     4: 主要候補の判定から行動を決める。局所領域・差分・切替先が無い場合は reroll に切り替える
#     5: スコア停滞、同一失敗の反復、予算超過のいずれかなら none で停止する
#     6: 停止しなければ決めた行動を返す
#   ]
#   引数: [
#     findings: 候補ごとの判定と補助情報（入力順が同点時の優先順）
#     budget: 探索予算（ComputeBudget）
#     usage: ここまでの使用量（BudgetUsage）
#     score_trail: 試行ごとのベストスコアの履歴（古い順）
#     failure_trail: 試行ごとの主要な失敗理由の履歴（古い順）
#     policy: 早期停止の基準（StopPolicy）
#   ]
#   戻り値: [PostProcessDecision: 次の一手・根拠・対象・予算]
#   エラー: [ValueError: findings が空・重複ID・引数の型や値が不正な場合]
#   補足: [生成・評価・Backend操作は行わない純粋関数]
# }
def decide_next_step(
    findings: Sequence[CandidateFinding],
    budget: ComputeBudget,
    usage: BudgetUsage,
    *,
    score_trail: Sequence[float] = (),
    failure_trail: Sequence[str] = (),
    policy: StopPolicy | None = None,
) -> PostProcessDecision:
    items = _validated_findings(findings)
    policy = StopPolicy() if policy is None else policy
    if not isinstance(budget, ComputeBudget) or not isinstance(usage, BudgetUsage):
        raise ValueError("budget と usage は ComputeBudget と BudgetUsage で指定してください")
    if not isinstance(policy, StopPolicy):
        raise ValueError("policy は StopPolicy で指定してください")
    scores_trail = _validated_scores(score_trail)
    failures = _validated_failures(failure_trail)

    refs = tuple(item.verdict.candidate_id for item in items)
    scores = {item.verdict.candidate_id: float(item.verdict.score) for item in items}

    # 採用可能な候補があれば最高スコアを採用する（同点は入力順が先）。
    acceptable = [
        (index, item)
        for index, item in enumerate(items)
        if item.verdict.decision in ACCEPTABLE_DECISIONS
    ]
    if acceptable:
        _, best = max(acceptable, key=lambda pair: (pair[1].verdict.score, -pair[0]))
        return PostProcessDecision(
            action="keep",
            reasons=("採用可能な候補のうち最高スコアを選んだ",),
            scores=scores,
            confidence=best.confidence,
            candidate_refs=refs,
            selected_candidate_id=best.verdict.candidate_id,
        )

    actionable = [
        (index, item)
        for index, item in enumerate(items)
        if item.verdict.decision in ACTIONABLE_DECISIONS
    ]
    if not actionable:
        return _stop(scores, refs, "行動を要求する判定がないため停止した", items)
    _, primary = max(actionable, key=lambda pair: (pair[1].verdict.score, -pair[0]))
    base = {"scores": scores, "confidence": primary.confidence, "candidate_refs": refs}

    if primary.verdict.decision == "manual_review":
        return PostProcessDecision(
            action="manual_review",
            reasons=("人の確認を求める判定のため、人へ回した",),
            **base,
        )

    if _score_stalled(scores_trail, policy):
        return _stop(scores, refs, "スコアの改善が一定以下で停滞したため停止した", items)
    if _failure_repeated(failures, policy):
        return _stop(scores, refs, "同じ失敗が繰り返されたため停止した", items)

    action, extra, note = _choose_action(primary, budget)
    if action == "none":
        return _stop(scores, refs, note, items)
    if action == "escalate_budget":
        return PostProcessDecision(
            action="escalate_budget",
            reasons=(note,),
            next_budget=extra,
            **base,
        )

    limit = exhausted_limit(budget, usage, action)
    if limit is not None:
        return _stop(scores, refs, f"予算の上限（{limit}）に達したため停止した", items)

    return PostProcessDecision(
        action=action,
        reasons=(note,),
        target_region=extra if action == "local_repair" else None,
        parameter_delta=extra if action == "parameter_adjust" else None,
        preferred_backend=extra if action == "switch_backend" else None,
        **base,
    )


# {
#   責務: [_choose_action: 主要候補の判定から行動と補助情報を選ぶ]
#   処理: [
#     1: reject / retry / reroll は reroll とする
#     2: local_repair・parameter_adjust・switch_backend は必要な情報があればその行動、無ければ reroll に切り替える
#     3: escalate_budget は次のモードがあれば次の予算を、無ければ none を返す
#   ]
#   引数: [
#     primary: 主要候補の判定（CandidateFinding）
#     budget: 現在の探索予算（ComputeBudget）
#   ]
#   戻り値: [tuple[str, Any, str]: (行動, 補助情報, 理由の文字列)]
# }
def _choose_action(primary: CandidateFinding, budget: ComputeBudget) -> tuple[str, Any, str]:
    decision = primary.verdict.decision
    if decision == "local_repair":
        if primary.target_region:
            return "local_repair", dict(primary.target_region), "全再生成せず局所repairを選んだ"
        return "reroll", None, "局所領域がないため再生成へ切り替えた"
    if decision == "parameter_adjust":
        if primary.parameter_delta:
            return (
                "parameter_adjust",
                dict(primary.parameter_delta),
                "parameterを調整して再生成する",
            )
        return "reroll", None, "parameter差分がないため再生成へ切り替えた"
    if decision == "switch_backend":
        if primary.preferred_backend:
            return "switch_backend", primary.preferred_backend, "切替先のbackendへ変更する"
        return "reroll", None, "切替先がないため再生成へ切り替えた"
    if decision == "escalate_budget":
        next_mode = NEXT_BUDGET_MODE.get(budget.mode)
        if next_mode is None:
            return "none", None, "最大の予算に到達しているため停止した"
        return "escalate_budget", budget_for_mode(next_mode), f"予算を {next_mode} に引き上げる"
    if decision in REGENERATE_DECISIONS:
        return "reroll", None, "採用可能な候補がないため再生成する"
    return "none", None, "行動を要求しない判定のため停止した"


# {
#   責務: [_stop: 行動を行わず停止する決定を作る]
#   処理: [1: action を none とし、停止理由を reasons と stop_reason の両方に入れる]
#   引数: [
#     scores: 候補IDから評価値への対応
#     refs: 入力に含まれた候補IDの列
#     reason: 停止理由の文字列
#     items: 入力の判定列（確からしさの算出に使う）
#   ]
#   戻り値: [PostProcessDecision: action が none の決定]
# }
def _stop(
    scores: Mapping[str, float],
    refs: tuple[str, ...],
    reason: str,
    items: Sequence[CandidateFinding],
) -> PostProcessDecision:
    confidence = max((item.confidence for item in items), default=0.0)
    return PostProcessDecision(
        action="none",
        reasons=(reason,),
        scores=dict(scores),
        confidence=confidence,
        candidate_refs=refs,
        stop_reason=reason,
    )


# {
#   責務: [_score_stalled: 直近の試行でベストスコアの改善が下限未満か判定する]
#   処理: [
#     1: 履歴が stall_window + 1 件未満なら停滞とは判定しない
#     2: 基準の試行から直近 stall_window 件の最大値までの改善量を求める
#     3: 改善量が min_improvement 未満なら True を返す
#   ]
#   引数: [
#     trail: 試行ごとのベストスコア（古い順）
#     policy: 早期停止の基準（StopPolicy）
#   ]
#   戻り値: [bool: 停滞していれば True]
# }
def _score_stalled(trail: tuple[float, ...], policy: StopPolicy) -> bool:
    window = policy.stall_window
    if len(trail) < window + 1:
        return False
    base = trail[-window - 1]
    improvement = max(trail[-window:]) - base
    return improvement < policy.min_improvement


# {
#   責務: [_failure_repeated: 直近の試行で同じ失敗が repeat_window 回続いたか判定する]
#   処理: [
#     1: 履歴が repeat_window 件未満なら反復とは判定しない
#     2: 直近 repeat_window 件の失敗理由が全て同じか確認する
#   ]
#   引数: [
#     trail: 試行ごとの失敗理由（古い順）
#     policy: 早期停止の基準（StopPolicy）
#   ]
#   戻り値: [bool: 同一失敗が続いていれば True]
# }
def _failure_repeated(trail: tuple[str, ...], policy: StopPolicy) -> bool:
    window = policy.repeat_window
    if len(trail) < window:
        return False
    recent = trail[-window:]
    return len(set(recent)) == 1


# {
#   責務: [_validated_findings: 判定列を検証してtupleにし、候補IDの重複が無いことを確認する]
#   処理: [
#     1: 空でない列か確認する
#     2: 各要素が CandidateFinding か確認する
#     3: 候補IDが重複していないか確認する
#   ]
#   引数: [
#     findings: 検証する判定列
#   ]
#   戻り値: [tuple[CandidateFinding, ...]: 検証済みの判定列]
#   エラー: [ValueError: 空・非CandidateFinding・候補ID重複の場合]
# }
def _validated_findings(findings: Sequence[CandidateFinding]) -> tuple[CandidateFinding, ...]:
    items = tuple(findings)
    if not items:
        raise ValueError("findings は1件以上必要です")
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, CandidateFinding):
            raise ValueError("findings は CandidateFinding のみで指定してください")
        candidate_id = item.verdict.candidate_id
        if candidate_id in seen:
            raise ValueError(f"candidate_id が重複しています: {candidate_id!r}")
        seen.add(candidate_id)
    return items


# {
#   責務: [_validated_scores: スコア履歴が有限な数値の列であることを検証する]
#   処理: [1: 各要素がboolを除く有限な数値か確認しtupleにする]
#   引数: [
#     trail: 検証するスコア履歴
#   ]
#   戻り値: [tuple[float, ...]: 検証済みのスコア履歴]
#   エラー: [ValueError: 数値でない・非有限の要素がある場合]
# }
def _validated_scores(trail: Sequence[float]) -> tuple[float, ...]:
    values = tuple(trail)
    for value in values:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError("score_trail は有限な数値の列で指定してください")
    return tuple(float(value) for value in values)


# {
#   責務: [_validated_failures: 失敗理由の履歴が空でない文字列の列であることを検証する]
#   処理: [1: 各要素が空でない文字列か確認しtupleにする]
#   引数: [
#     trail: 検証する失敗理由の履歴
#   ]
#   戻り値: [tuple[str, ...]: 検証済みの失敗理由の履歴]
#   エラー: [ValueError: 空でない文字列以外の要素がある場合]
# }
def _validated_failures(trail: Sequence[str]) -> tuple[str, ...]:
    values = tuple(trail)
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("failure_trail は空でない文字列の列で指定してください")
    return values
