"""LoRA学習前の推奨表示に使う facade。GUI はこのモジュールだけを呼び、戦略解決の内部へ直接依存しない。

データセットの検査（dataset_risk）と推奨（strategy_resolver）を組み合わせ、表示用の結果にまとめる。
画面描画・学習実行・ファイル入出力は行わない。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from comfyui_support_tools.shared.lora_training_advice.dataset_risk import (
    DatasetSummary,
    RiskItem,
    assess_dataset,
)
from comfyui_support_tools.shared.lora_training_advice.strategy_resolver import (
    ResolvedTrainingProfile,
    StrategyRecommendation,
    TrainingMode,
    recommend_strategy,
    resolve_training_profile,
)


# {
#   責務: [TrainingAdvice: 学習前に表示する推奨・リスク・阻止エラーをまとめた結果を保持する]
#   フィールド: [
#     image_count: 学習対象の画像枚数
#     effective_sample_count: 重複を除いた有効枚数
#     target_type: 検出された学習対象の種類
#     model_family: 検出されたモデル系統
#     blocking_errors: 学習を開始できない理由（hard error）の一覧
#     risks: 検出された主要リスク（warning）の一覧
#     recommendation: 推奨戦略。阻止エラーがあるとき None
#   ]
#   処理: [1: 阻止エラーがあるかを返す]
# }
@dataclass(frozen=True)
class TrainingAdvice:
    image_count: int
    effective_sample_count: int
    target_type: str
    model_family: str
    blocking_errors: tuple[str, ...] = field(default_factory=tuple)
    risks: tuple[RiskItem, ...] = field(default_factory=tuple)
    recommendation: StrategyRecommendation | None = None

    # {
    #   責務: [is_blocked: 阻止エラーがあり学習を開始できないかを返す]
    #   処理: [1: blocking_errors が空でないかを返す]
    #   引数: []
    #   戻り値: [阻止エラーがあれば True]
    # }
    @property
    def is_blocked(self) -> bool:
        return len(self.blocking_errors) > 0


# {
#   責務: [build_training_advice: 集計済みのデータセットから学習前の推奨・リスク表示用の結果を作る]
#   処理: [
#     1: データセットを検査して阻止エラーとリスクを得る
#     2: 阻止エラーが無ければ推奨戦略を決める
#     3: 表示用の結果にまとめて返す
#   ]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [TrainingAdvice（表示用の結果）]
# }
def build_training_advice(summary: DatasetSummary) -> TrainingAdvice:
    assessment = assess_dataset(summary)
    recommendation = None if assessment.is_blocked else recommend_strategy(summary)
    return TrainingAdvice(
        image_count=summary.image_count,
        effective_sample_count=summary.effective_sample_count,
        target_type=summary.target_type,
        model_family=summary.model_family,
        blocking_errors=assessment.blocking_errors,
        risks=assessment.risks,
        recommendation=recommendation,
    )


# {
#   責務: [build_resolved_profile: 表示用の結果に Auto / Manual / Advanced の上書きを適用し、確定した学習設定を返す]
#   処理: [
#     1: 阻止エラーがあれば学習設定を確定させず ValueError にする
#     2: 推奨設定へ決め方と上書きを適用する
#   ]
#   引数: [
#     advice: build_training_advice の結果
#     mode: 決め方（TrainingMode、文字列も可）
#     overrides: 上書きする項目名と値の対応。未指定なら空
#   ]
#   戻り値: [ResolvedTrainingProfile（確定した設定と由来）]
#   エラー: [ValueError: 阻止エラーがある、または上書きが不正な場合]
# }
def build_resolved_profile(
    advice: TrainingAdvice,
    mode: TrainingMode | str,
    overrides: Mapping[str, Any] | None = None,
) -> ResolvedTrainingProfile:
    if advice.recommendation is None:
        raise ValueError(
            "阻止エラーがあるため学習設定を確定できません: " + " / ".join(advice.blocking_errors)
        )
    return resolve_training_profile(advice.recommendation, mode, overrides)
