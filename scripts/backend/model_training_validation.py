"""学習後の検証指標の定義・判定・結果の要約を行う（純粋ロジック）。

検証画像の生成・学習の実行・結果の保存と比較は扱わない（後続の段階）。
ここでは、用途別（キャラクター・画風・物体・汎用）の指標と合格の基準、
指標ごとの判定、失敗理由の構造化、再学習候補の提示だけを行う。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from scripts.backend.model_training_plan import METHODS

PRESET_VERSION = 1
# 用途の種類。Issue の Validation targets（Character/Person・Style・Object・General）に対応する
TARGET_TYPES = ("character", "style", "object", "general")


# {
#   責務: [FailureReason: 検証で基準を外れた時の失敗理由を構造化して表す列挙]
#   フィールド: [identity_drift: 対象の同一性が保たれていない, outfit_not_followed: 衣装の指示に従っていない, pose_collapse: ポーズが単調に固定される, expression_flat: 表情が変化しない, background_leak: 背景への依存が強い, style_too_weak: 画風が弱い, content_lost: 元の内容が失われる, prompt_ignored: プロンプトに従わない, viewpoint_collapse: 視点が単調, shape_drift: 形状が崩れる, context_dependence: 文脈への依存が強い, overfit: 過学習の兆候, underfit: 学習不足の兆候, artifact: 破綻（アーティファクト）が多い]
# }
class FailureReason(str, Enum):
    IDENTITY_DRIFT = "identity_drift"
    OUTFIT_NOT_FOLLOWED = "outfit_not_followed"
    POSE_COLLAPSE = "pose_collapse"
    EXPRESSION_FLAT = "expression_flat"
    BACKGROUND_LEAK = "background_leak"
    STYLE_TOO_WEAK = "style_too_weak"
    CONTENT_LOST = "content_lost"
    PROMPT_IGNORED = "prompt_ignored"
    VIEWPOINT_COLLAPSE = "viewpoint_collapse"
    SHAPE_DRIFT = "shape_drift"
    CONTEXT_DEPENDENCE = "context_dependence"
    OVERFIT = "overfit"
    UNDERFIT = "underfit"
    ARTIFACT = "artifact"


# {
#   責務: [RetrainKnob: 再学習で調整の候補になる設定の種類を表す列挙]
#   フィールド: [rank_alpha: LoRA の rank と alpha, learning_rate: 学習率, steps_epochs: ステップ数・エポック数, caption_policy: キャプションの方針, dataset_subset: 学習データの選び方, regularization: 正則化, synthetic_expansion: 合成画像による拡張, duplicate_removal: 重複画像の除去]
# }
class RetrainKnob(str, Enum):
    RANK_ALPHA = "rank_alpha"
    LEARNING_RATE = "learning_rate"
    STEPS_EPOCHS = "steps_epochs"
    CAPTION_POLICY = "caption_policy"
    DATASET_SUBSET = "dataset_subset"
    REGULARIZATION = "regularization"
    SYNTHETIC_EXPANSION = "synthetic_expansion"
    DUPLICATE_REMOVAL = "duplicate_removal"


# {
#   責務: [AdviceDirection: 助言が設定を増やす・減らす向きを表す列挙（逆向きの助言を混ぜないために使う）]
#   フィールド: [up: 設定を上げる・増やす・強める, down: 設定を下げる・減らす, neutral: 向きを持たない（選び方・書き方など）]
# }
class AdviceDirection(str, Enum):
    UP = "up"
    DOWN = "down"
    NEUTRAL = "neutral"


# {
#   責務: [MetricSpec: 検証指標1つの定義（表示名・向き・合格の境界・失敗理由）を保持する不変のデータ]
#   フィールド: [key: 指標の識別子, label: 表示名, higher_is_better: 値が大きいほど良いか, threshold: 合格の境界（0〜1）, failure: 基準を外れた時の失敗理由]
# }
@dataclass(frozen=True)
class MetricSpec:
    key: str
    label: str
    higher_is_better: bool
    threshold: float
    failure: FailureReason


# {
#   責務: [MetricJudgement: 指標1つの判定結果（値・合否・失敗理由）を保持する不変のデータ]
#   フィールド: [key: 指標の識別子, value: 測定値（0〜1）, passed: 合格か, failure: 不合格の時の失敗理由（合格なら None）]
# }
@dataclass(frozen=True)
class MetricJudgement:
    key: str
    value: float
    passed: bool
    failure: FailureReason | None


# {
#   責務: [ValidationSummary: 1回の検証結果の要約（指標ごとの判定・総合点・失敗理由・再学習候補）を保持する不変のデータ]
#   フィールド: [target_type: 用途の種類, strategy: 学習の方式（lora または full）, preset_version: 指標定義の版, judgements: 指標ごとの判定, overall: 良い方向に揃えた値の平均（0〜1）, passed: 全指標が合格か, failures: 不合格の失敗理由（指標の順）, suggestions: 再学習候補]
# }
@dataclass(frozen=True)
class ValidationSummary:
    target_type: str
    strategy: str
    preset_version: int
    judgements: tuple[MetricJudgement, ...]
    overall: float
    passed: bool
    failures: tuple[FailureReason, ...]
    suggestions: tuple[RetrainingSuggestion, ...]


# {
#   責務: [RetrainingSuggestion: 再学習で調整する候補1件（設定の種類・助言・根拠の失敗理由）を保持する不変のデータ]
#   フィールド: [knob: 調整の候補になる設定, advice: 助言の文, reasons: 根拠になった失敗理由]
# }
@dataclass(frozen=True)
class RetrainingSuggestion:
    knob: RetrainKnob
    advice: str
    reasons: tuple[FailureReason, ...]


# 用途ごとの検証指標。値は 0〜1 の範囲で、良い方向の向き（higher_is_better）を持つ。
# 過学習・学習不足・破綻は「問題の多さ」なので値が小さいほど良い。
# 合格の境界は初期値であり、実モデルでの検証結果により調整する。
VALIDATION_PRESETS: dict[str, tuple[MetricSpec, ...]] = {
    "character": (
        MetricSpec("identity", "同一性", True, 0.6, FailureReason.IDENTITY_DRIFT),
        MetricSpec("outfit", "衣装の追従", True, 0.6, FailureReason.OUTFIT_NOT_FOLLOWED),
        MetricSpec("pose_diversity", "ポーズの多様性", True, 0.5, FailureReason.POSE_COLLAPSE),
        MetricSpec("expression", "表情の変化", True, 0.5, FailureReason.EXPRESSION_FLAT),
        MetricSpec(
            "background_independence", "背景からの独立", True, 0.6, FailureReason.BACKGROUND_LEAK
        ),
    ),
    "style": (
        MetricSpec("style_strength", "画風の強さ", True, 0.6, FailureReason.STYLE_TOO_WEAK),
        MetricSpec("content_preservation", "内容の保持", True, 0.6, FailureReason.CONTENT_LOST),
        MetricSpec(
            "prompt_flexibility", "プロンプトの柔軟性", True, 0.5, FailureReason.PROMPT_IGNORED
        ),
    ),
    "object": (
        MetricSpec("object_identity", "物体の同一性", True, 0.6, FailureReason.IDENTITY_DRIFT),
        MetricSpec(
            "viewpoint_diversity", "視点の多様性", True, 0.5, FailureReason.VIEWPOINT_COLLAPSE
        ),
        MetricSpec("shape_consistency", "形状の一貫性", True, 0.6, FailureReason.SHAPE_DRIFT),
        MetricSpec(
            "context_generalization", "文脈への汎化", True, 0.5, FailureReason.CONTEXT_DEPENDENCE
        ),
    ),
    "general": (
        MetricSpec(
            "prompt_adherence", "プロンプトへの追従", True, 0.6, FailureReason.PROMPT_IGNORED
        ),
        MetricSpec("overfit", "過学習の兆候", False, 0.3, FailureReason.OVERFIT),
        MetricSpec("underfit", "学習不足の兆候", False, 0.3, FailureReason.UNDERFIT),
        MetricSpec("artifact_frequency", "破綻の頻度", False, 0.2, FailureReason.ARTIFACT),
    ),
}

# 失敗理由ごとの再学習候補（設定の種類・助言・助言の向き）。同じ設定でも向きが逆の助言は分けて提示する。
FAILURE_RULES: dict[FailureReason, tuple[tuple[RetrainKnob, str, AdviceDirection], ...]] = {
    FailureReason.IDENTITY_DRIFT: (
        (RetrainKnob.DATASET_SUBSET, "同一性の高い画像を選び直す", AdviceDirection.NEUTRAL),
        (
            RetrainKnob.DUPLICATE_REMOVAL,
            "近い重複画像を除き、特定の構図への偏りを減らす",
            AdviceDirection.NEUTRAL,
        ),
    ),
    FailureReason.OUTFIT_NOT_FOLLOWED: (
        (
            RetrainKnob.CAPTION_POLICY,
            "衣装のタグを毎回キャプションに明示する",
            AdviceDirection.NEUTRAL,
        ),
        (RetrainKnob.DATASET_SUBSET, "衣装の違う画像を増やす", AdviceDirection.NEUTRAL),
    ),
    FailureReason.POSE_COLLAPSE: (
        (RetrainKnob.SYNTHETIC_EXPANSION, "ポーズの違う画像で拡張する", AdviceDirection.NEUTRAL),
        (RetrainKnob.DATASET_SUBSET, "ポーズの偏った画像を減らす", AdviceDirection.NEUTRAL),
    ),
    FailureReason.EXPRESSION_FLAT: (
        (RetrainKnob.DATASET_SUBSET, "表情の違う画像を増やす", AdviceDirection.NEUTRAL),
        (RetrainKnob.CAPTION_POLICY, "表情のタグを明示する", AdviceDirection.NEUTRAL),
    ),
    FailureReason.BACKGROUND_LEAK: (
        (
            RetrainKnob.CAPTION_POLICY,
            "背景のタグを明示し、対象と分けて書く",
            AdviceDirection.NEUTRAL,
        ),
        (RetrainKnob.DUPLICATE_REMOVAL, "同じ背景の画像の重複を除く", AdviceDirection.NEUTRAL),
    ),
    FailureReason.STYLE_TOO_WEAK: (
        (RetrainKnob.RANK_ALPHA, "alpha を上げるか rank を上げる", AdviceDirection.UP),
        (RetrainKnob.STEPS_EPOCHS, "ステップ数を増やす", AdviceDirection.UP),
    ),
    FailureReason.CONTENT_LOST: (
        (RetrainKnob.RANK_ALPHA, "alpha を下げて元の内容を残す", AdviceDirection.DOWN),
        (RetrainKnob.REGULARIZATION, "正則化の画像を加える", AdviceDirection.NEUTRAL),
    ),
    FailureReason.PROMPT_IGNORED: (
        (
            RetrainKnob.CAPTION_POLICY,
            "キャプションの書き方をプロンプトの語彙に揃える",
            AdviceDirection.NEUTRAL,
        ),
    ),
    FailureReason.VIEWPOINT_COLLAPSE: (
        (RetrainKnob.SYNTHETIC_EXPANSION, "視点の違う画像で拡張する", AdviceDirection.NEUTRAL),
        (RetrainKnob.DATASET_SUBSET, "視点の偏った画像を減らす", AdviceDirection.NEUTRAL),
    ),
    FailureReason.SHAPE_DRIFT: (
        (RetrainKnob.DATASET_SUBSET, "形状のはっきりした画像を選ぶ", AdviceDirection.NEUTRAL),
        (RetrainKnob.SYNTHETIC_EXPANSION, "形状の違う画像で補う", AdviceDirection.NEUTRAL),
    ),
    FailureReason.CONTEXT_DEPENDENCE: (
        (RetrainKnob.CAPTION_POLICY, "文脈のタグを分けて書く", AdviceDirection.NEUTRAL),
        (RetrainKnob.DATASET_SUBSET, "文脈の違う画像を増やす", AdviceDirection.NEUTRAL),
    ),
    FailureReason.OVERFIT: (
        (RetrainKnob.STEPS_EPOCHS, "ステップ数を減らす", AdviceDirection.DOWN),
        (RetrainKnob.RANK_ALPHA, "rank を下げる", AdviceDirection.DOWN),
        (RetrainKnob.REGULARIZATION, "正則化を強める", AdviceDirection.UP),
    ),
    FailureReason.UNDERFIT: (
        (RetrainKnob.STEPS_EPOCHS, "ステップ数を増やす", AdviceDirection.UP),
        (RetrainKnob.LEARNING_RATE, "学習率を上げる", AdviceDirection.UP),
    ),
    FailureReason.ARTIFACT: (
        (RetrainKnob.LEARNING_RATE, "学習率を下げる", AdviceDirection.DOWN),
        (RetrainKnob.REGULARIZATION, "正則化を加える", AdviceDirection.UP),
    ),
}


# {
#   責務: [validation_preset: 用途の種類に対応する検証指標の定義を返す]
#   処理: [1: 用途の種類が対応しているか確かめる, 2: 指標の定義の組を返す]
#   引数: [target_type: 用途の種類（character・style・object・general）]
#   戻り値: [tuple[MetricSpec, ...]: 指標の定義（表示順）]
#   エラー: [対応していない用途の種類は ValueError]
# }
def validation_preset(target_type: str) -> tuple[MetricSpec, ...]:
    # 対応していない用途は、指標が決まらないので拒む
    if target_type not in VALIDATION_PRESETS:
        raise ValueError(f"対応していない用途の種類です: {target_type}")
    return VALIDATION_PRESETS[target_type]


# {
#   責務: [judge_metric: 指標1つの測定値を合格の境界と比べて判定する]
#   処理: [1: 値が0〜1の有限数か確かめる, 2: 向きに応じて境界と比べる, 3: 不合格なら指標の失敗理由を付ける]
#   引数: [spec: 指標の定義, value: 測定値（0〜1）]
#   戻り値: [MetricJudgement: 判定結果]
#   エラー: [値が範囲外・有限でない場合は ValueError]
# }
def judge_metric(spec: MetricSpec, value: float) -> MetricJudgement:
    # NaN・無限大・範囲外は測定の失敗なので判定しない
    if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"指標 {spec.key} の値は 0〜1 の有限数にしてください: {value}")
    # 向きに応じて、良い方向に境界を超えているかを見る
    if spec.higher_is_better:
        passed = value >= spec.threshold
    else:
        passed = value <= spec.threshold
    return MetricJudgement(
        key=spec.key,
        value=float(value),
        passed=passed,
        failure=None if passed else spec.failure,
    )


# 学習の方式ごとに、その方式では適用できない設定の種類。LoRA の rank・alpha は全重みの学習には無い。
STRATEGY_EXCLUDED_KNOBS: dict[str, frozenset[RetrainKnob]] = {
    "lora": frozenset(),
    "full": frozenset({RetrainKnob.RANK_ALPHA}),
}


# {
#   責務: [suggest_retraining: 不合格の失敗理由から再学習の候補を作る（学習の方式で適用できない設定の助言は外す）]
#   処理: [1: 失敗理由ごとの候補を順に集める, 2: 方式で適用できない設定の候補を外す, 3: 同じ設定かつ同じ向きの助言だけ1件にまとめて根拠を並べる（向きが逆の助言は分ける）, 4: 候補の組を返す]
#   引数: [failures: 不合格の失敗理由（指標の順）, strategy: 学習の方式（lora または full。既定は lora）]
#   戻り値: [tuple[RetrainingSuggestion, ...]: 候補（初出順）。失敗が無ければ空]
#   エラー: [未対応の学習の方式は ValueError]
# }
def suggest_retraining(
    failures: tuple[FailureReason, ...], strategy: str = "lora"
) -> tuple[RetrainingSuggestion, ...]:
    # 方式が未対応なら、適用できない助言を外す基準が無いので拒む
    if strategy not in STRATEGY_EXCLUDED_KNOBS:
        raise ValueError(f"対応していない学習の方式です: {strategy}")
    excluded = STRATEGY_EXCLUDED_KNOBS[strategy]
    # 設定と向きの組ごとに、助言と根拠の失敗理由を集める（挿入順を保つ）
    collected: dict[tuple[RetrainKnob, AdviceDirection], tuple[str, list[FailureReason]]] = {}
    for reason in failures:
        for knob, advice, direction in FAILURE_RULES.get(reason, ()):
            # 学習の方式で使えない設定（例: full の rank・alpha）の助言は提示しない
            if knob in excluded:
                continue
            key = (knob, direction)
            if key not in collected:
                collected[key] = (advice, [])
            # 同じ失敗理由は1回だけ根拠に入れる
            if reason not in collected[key][1]:
                collected[key][1].append(reason)
    return tuple(
        RetrainingSuggestion(knob=knob, advice=advice, reasons=tuple(reasons))
        for (knob, _direction), (advice, reasons) in collected.items()
    )


# {
#   責務: [evaluate_validation: 1回の検証結果（指標ごとの測定値）を判定して要約する]
#   処理: [1: 用途と方式が対応しているか確かめる, 2: 指標の過不足を確かめる, 3: 指標ごとに判定する, 4: 良い方向に揃えた平均と全体の合否を求める, 5: 失敗理由と再学習候補を付けて要約を返す]
#   引数: [target_type: 用途の種類, strategy: 学習の方式（lora または full）, scores: 指標の識別子から測定値（0〜1）への対応]
#   戻り値: [ValidationSummary: 検証結果の要約]
#   エラー: [未対応の用途・方式、指標の過不足、値の範囲外は ValueError]
# }
def evaluate_validation(
    target_type: str, strategy: str, scores: Mapping[str, float]
) -> ValidationSummary:
    # 学習の方式は既存の学習計画と同じ集合に限る
    if strategy not in METHODS:
        raise ValueError(f"対応していない学習の方式です: {strategy}")
    specs = validation_preset(target_type)
    # 測定の漏れ・余分な指標は、結果を誤って合格にしないよう拒む
    expected = {spec.key for spec in specs}
    missing = sorted(expected - set(scores))
    extra = sorted(set(scores) - expected)
    if missing or extra:
        raise ValueError(f"指標が一致しません。不足: {missing} 余分: {extra}")
    judgements = tuple(judge_metric(spec, scores[spec.key]) for spec in specs)
    # 良い方向に揃えてから平均する（問題の多さは 1 から引く）
    aligned = [
        judgement.value if spec.higher_is_better else 1.0 - judgement.value
        for spec, judgement in zip(specs, judgements, strict=True)
    ]
    failures = tuple(j.failure for j in judgements if j.failure is not None)
    return ValidationSummary(
        target_type=target_type,
        strategy=strategy,
        preset_version=PRESET_VERSION,
        judgements=judgements,
        overall=sum(aligned) / len(aligned),
        passed=not failures,
        failures=failures,
        suggestions=suggest_retraining(failures, strategy),
    )


# {
#   責務: [summary_to_dict: 検証結果の要約を保存しやすい辞書に変換する]
#   処理: [1: 判定を指標ごとの辞書にする, 2: 失敗理由と候補を文字列にする, 3: 版と方式を添えて返す]
#   引数: [summary: 検証結果の要約]
#   戻り値: [dict: JSON に変換できる要約]
# }
def summary_to_dict(summary: ValidationSummary) -> dict:
    return {
        "preset_version": summary.preset_version,
        "target_type": summary.target_type,
        "strategy": summary.strategy,
        "overall": round(summary.overall, 4),
        "passed": summary.passed,
        "judgements": [
            {
                "key": j.key,
                "value": j.value,
                "passed": j.passed,
                "failure": j.failure.value if j.failure is not None else None,
            }
            for j in summary.judgements
        ],
        "failures": [reason.value for reason in summary.failures],
        "suggestions": [
            {
                "knob": s.knob.value,
                "advice": s.advice,
                "reasons": [reason.value for reason in s.reasons],
            }
            for s in summary.suggestions
        ],
    }
