"""画像一覧から解析・戦略決定・プロファイル・リスク・表示文までを一度に組み立てる Dataset-aware Training Mode の入口モジュール。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from comfyui_support_tools.shared.dataset_analysis import (
    DatasetAnalysis,
    ImageFact,
    analyze_dataset,
)
from comfyui_support_tools.shared.pseudo_expansion import is_expansion_enabled
from comfyui_support_tools.shared.training_profiles import TrainingProfile, resolve_training_profile
from comfyui_support_tools.shared.training_risk import (
    RiskItem,
    estimate_risks,
    format_recommendation,
)
from comfyui_support_tools.shared.training_strategy_resolver import (
    StrategyDecision,
    resolve_training_strategy,
)


# {
#   責務: [
#     TrainingPlan: 学習前の計画一式（解析・戦略・プロファイル・リスク・表示文）を保持する
#   ]
#   処理: [ なし（値の保持のみ） ]
#   フィールド: [
#     analysis: データセット解析の結果, decision: 戦略の決定結果, profile: 学習プロファイル,
#     risks: リスク項目の列, expansion_enabled: 擬似データ拡張を使うか, report: ユーザーへ表示する文
#   ]
# }
@dataclass(frozen=True)
class TrainingPlan:
    analysis: DatasetAnalysis
    decision: StrategyDecision
    profile: TrainingProfile
    risks: tuple[RiskItem, ...]
    expansion_enabled: bool
    report: str


# {
#   責務: [
#     plan_dataset_training: 画像の事実情報から学習計画を一度に組み立てる
#   ]
#   処理: [
#     1: analyze_dataset で解析する, 2: resolve_training_strategy で戦略を決める,
#     3: advanced の場合だけ個別設定を渡してプロファイルを組み立てる（それ以外は上書きなし）,
#     4: estimate_risks でリスクを推定する, 5: 擬似データ拡張の利用可否を決める,
#     6: format_recommendation で表示文を作る
#   ]
#   引数: [
#     facts: ImageFact の列（1件以上）, target_type: 対象の種類, model_family: モデル系統,
#     mode: auto / manual / advanced, manual_strategy: manual の場合の戦略名（それ以外はNone）,
#     advanced_overrides: advanced の場合の個別設定（それ以外はNone）,
#     expansion_opt_in: 利用者が擬似データ拡張を選んだか
#   ]
#   戻り値: [ TrainingPlan: 組み立てた計画 ]
#   副作用: [ なし ]
#   エラー: [ ValueError: 不正な入力、または advanced 以外で個別設定を渡した場合 ]
#   補足: [ 同じ入力には常に同じ結果を返す ]
# }
def plan_dataset_training(
    facts: Sequence[ImageFact],
    target_type: str,
    model_family: str,
    mode: str = "auto",
    manual_strategy: str | None = None,
    advanced_overrides: Mapping[str, Any] | None = None,
    expansion_opt_in: bool = False,
) -> TrainingPlan:
    if advanced_overrides is not None and mode != "advanced":
        raise ValueError("advanced_overrides は mode が advanced の時だけ指定できます")
    analysis = analyze_dataset(facts)
    decision = resolve_training_strategy(analysis, target_type, mode, manual_strategy)
    profile = resolve_training_profile(
        decision.strategy,
        target_type,
        model_family,
        advanced_overrides if mode == "advanced" else None,
    )
    risks = estimate_risks(analysis, decision)
    return TrainingPlan(
        analysis=analysis,
        decision=decision,
        profile=profile,
        risks=risks,
        expansion_enabled=is_expansion_enabled(decision.strategy, expansion_opt_in),
        report=format_recommendation(analysis, decision, risks),
    )
