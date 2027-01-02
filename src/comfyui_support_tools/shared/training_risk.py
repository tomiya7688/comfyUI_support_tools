"""学習開始前のリスク（過学習・背景漏れ・多様性不足など）を推定し、推奨理由とともに表示文を作る純粋関数を提供するモジュール。"""

from __future__ import annotations

from dataclasses import dataclass

from comfyui_support_tools.shared.dataset_analysis import DatasetAnalysis
from comfyui_support_tools.shared.training_strategy_resolver import StrategyDecision

# リスクの段階（低・中・高）
RISK_LEVELS: tuple[str, ...] = ("low", "medium", "high")
_LEVEL_LABELS = {"low": "低", "medium": "中", "high": "高"}


# {
#   責務: [
#     RiskItem: リスク項目1件の名前・段階・理由を保持する
#   ]
#   処理: [ なし（値の保持のみ） ]
#   フィールド: [
#     name: リスク名（overfitting など）, level: 段階（low / medium / high）, reason: 判定の根拠の文
#   ]
# }
@dataclass(frozen=True)
class RiskItem:
    name: str
    level: str
    reason: str


# {
#   責務: [
#     _level_from_high_is_low: 値が下限を下回るほど危険とみなし、段階を求める
#   ]
#   処理: [ 1: 値が high_below 未満なら high, 2: medium_below 未満なら medium, 3: それ以外は low ]
#   引数: [ value: 判定する値, high_below: この値未満で high, medium_below: この値未満で medium ]
#   戻り値: [ str: 段階 ]
#   副作用: [ なし ]
# }
def _level_from_high_is_low(value: float, high_below: float, medium_below: float) -> str:
    if value < high_below:
        return "high"
    if value < medium_below:
        return "medium"
    return "low"


# {
#   責務: [
#     _level_from_high_is_high: 値が上限を上回るほど危険とみなし、段階を求める
#   ]
#   処理: [ 1: 値が high_from 以上なら high, 2: medium_from 以上なら medium, 3: それ以外は low ]
#   引数: [ value: 判定する値, high_from: この値以上で high, medium_from: この値以上で medium ]
#   戻り値: [ str: 段階 ]
#   副作用: [ なし ]
# }
def _level_from_high_is_high(value: float, high_from: float, medium_from: float) -> str:
    if value >= high_from:
        return "high"
    if value >= medium_from:
        return "medium"
    return "low"


# {
#   責務: [
#     estimate_risks: 解析結果と戦略決定から、学習前のリスク項目を推定する
#   ]
#   処理: [
#     1: 効果的サンプル数から過学習リスクを求める, 2: 戦略と キャプション被覆から学習不足リスクを求める,
#     3: 背景の偏りから背景漏れを求める, 4: 多様性スコアから多様性不足を求める,
#     5: 重複率から重複の偏りを求める, 6: キャプションの有無と品質からキャプション品質を求める,
#     7: 最短辺の中央値から解像度不足を求める, 8: クラスの偏りを求める
#   ]
#   引数: [ analysis: analyze_dataset の結果, decision: resolve_training_strategy の結果 ]
#   戻り値: [ tuple[RiskItem, ...]: リスク項目の列（上記の順） ]
#   副作用: [ なし ]
#   補足: [ 閾値は初期値であり、実学習での検証（GPU）で調整する ]
# }
def estimate_risks(analysis: DatasetAnalysis, decision: StrategyDecision) -> tuple[RiskItem, ...]:
    effective = analysis.effective_sample_count
    underfit_level = "low"
    if decision.strategy in ("large", "very_large") and analysis.caption_coverage < 0.5:
        underfit_level = "medium"
    caption_level = "low"
    if analysis.caption_coverage < 0.5:
        caption_level = "high"
    elif analysis.caption_quality < 0.5:
        caption_level = "medium"
    resolution_level = _level_from_high_is_low(analysis.median_min_side, 512, 768)
    items = (
        RiskItem(
            "overfitting",
            _level_from_high_is_low(effective, 3, 10),
            f"効果的サンプル数 {effective:.1f}",
        ),
        RiskItem(
            "underfitting",
            underfit_level,
            f"戦略 {decision.strategy} とキャプション被覆 {analysis.caption_coverage:.0%}",
        ),
        RiskItem(
            "background_leakage",
            _level_from_high_is_high(analysis.background_bias, 0.6, 0.4),
            f"最大背景の占有率 {analysis.background_bias:.0%}",
        ),
        RiskItem(
            "insufficient_diversity",
            _level_from_high_is_low(analysis.diversity_score, 0.3, 0.6),
            f"多様性スコア {analysis.diversity_score:.2f}",
        ),
        RiskItem(
            "duplicate_dominance",
            _level_from_high_is_high(analysis.duplicate_ratio, 0.5, 0.2),
            f"重複率 {analysis.duplicate_ratio:.0%}",
        ),
        RiskItem(
            "caption_quality",
            caption_level,
            f"キャプション被覆 {analysis.caption_coverage:.0%}、品質 {analysis.caption_quality:.2f}",
        ),
        RiskItem(
            "insufficient_resolution",
            resolution_level,
            f"最短辺の中央値 {analysis.median_min_side}px",
        ),
        RiskItem(
            "class_imbalance",
            _level_from_high_is_high(analysis.class_imbalance, 0.8, 0.6),
            f"最大クラスの占有率 {analysis.class_imbalance:.0%}",
        ),
    )
    return items


# {
#   責務: [
#     format_recommendation: 枚数・推奨戦略・推奨理由・リスクを、ユーザーへ表示する文字列にまとめる
#   ]
#   処理: [
#     1: 枚数・対象・推奨戦略を先頭に書く, 2: 推奨理由を列挙する,
#     3: リスク項目を名前・段階・根拠の順に列挙する
#   ]
#   引数: [
#     analysis: analyze_dataset の結果, decision: resolve_training_strategy の結果,
#     risks: estimate_risks の結果
#   ]
#   戻り値: [ str: 改行区切りの表示文 ]
#   副作用: [ なし ]
# }
def format_recommendation(
    analysis: DatasetAnalysis,
    decision: StrategyDecision,
    risks: tuple[RiskItem, ...],
) -> str:
    lines = [
        f"Images: {analysis.image_count}",
        f"Target: {decision.target_type}",
        f"Mode: {decision.mode}",
        f"Recommended strategy: {decision.strategy}",
        "Reasons:",
    ]
    lines.extend(f"- {reason}" for reason in decision.reasons)
    lines.append("Risk:")
    for risk in risks:
        label = _LEVEL_LABELS.get(risk.level, risk.level)
        lines.append(f"- {risk.name}: {label} ({risk.reason})")
    return "\n".join(lines)
