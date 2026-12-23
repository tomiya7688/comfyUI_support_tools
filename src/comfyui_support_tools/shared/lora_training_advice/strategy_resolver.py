"""データセットから推奨の学習戦略を決め、Auto / Manual / Advanced の上書きを解決する純粋ロジック。

外部へ公開する入口は advice モジュールの facade とし、GUI は本モジュールへ直接依存しない。
学習の実行・ファイル入出力・UI を行わない。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any

from comfyui_support_tools.shared.lora_training_advice.dataset_risk import (
    LARGE_SAMPLE_THRESHOLD,
    SMALL_SAMPLE_THRESHOLD,
    DatasetSummary,
)

# 戦略名。有効枚数の区分ごとに1つ決まる。
STRATEGY_SMALL_SET = "small_set"
STRATEGY_STANDARD = "standard"
STRATEGY_LARGE_SET = "large_set"

# 系統ごとの推奨解像度（px）。未知の系統は既定値を使う。
RECOMMENDED_RESOLUTION_BY_FAMILY: Mapping[str, int] = {"sd1.5": 512, "sdxl": 1024}
DEFAULT_RESOLUTION = 512

# 入力値の許容範囲。範囲外は学習計画へ渡さず ValueError にする。
MAX_REPEATS = 100
MAX_EPOCHS = 1000
MAX_NETWORK_RANK = 256
MIN_RESOLUTION = 256
MAX_RESOLUTION = 2048
RESOLUTION_STEP = 64

# 上書きできる項目。Manual は回数だけ、Advanced は全項目を変更できる。
OPTION_FIELDS = (
    "repeats",
    "epochs",
    "network_rank",
    "learning_rate",
    "resolution",
)
MANUAL_OVERRIDABLE_FIELDS = frozenset({"repeats", "epochs"})
ADVANCED_OVERRIDABLE_FIELDS = frozenset(OPTION_FIELDS)


# {
#   責務: [TrainingMode: 学習設定の決め方（Auto / Manual / Advanced）を表す]
#   フィールド: [
#     value: 区分の文字列値（auto / manual / advanced）
#   ]
#   補足: [
#     AUTO: 推奨戦略をそのまま採用し、上書きを受け付けない
#     MANUAL: 回数（repeats / epochs）だけを上書きできる
#     ADVANCED: 全項目を上書きできる
#   ]
# }
class TrainingMode(str, Enum):
    """学習設定の決め方を表す区分。"""

    AUTO = "auto"
    MANUAL = "manual"
    ADVANCED = "advanced"


# {
#   責務: [TrainingOptions: 学習設定の値（回数・ランク・学習率・解像度）を保持し、範囲を検証する]
#   フィールド: [
#     repeats: 1枚あたりの反復回数
#     epochs: 学習の周回数
#     network_rank: LoRA のランク
#     learning_rate: 学習率（0より大きく1以下）
#     resolution: 学習解像度（px、64の倍数）
#   ]
#   処理: [
#     1: 整数・有限な数であることを検証する
#     2: 各項目が許容範囲内か検証する
#   ]
#   エラー: [ValueError: 型が不正、または範囲外の場合]
# }
@dataclass(frozen=True)
class TrainingOptions:
    repeats: int
    epochs: int
    network_rank: int
    learning_rate: float
    resolution: int

    # {
    #   責務: [__post_init__: 生成直後に各項目の型と範囲を検証する]
    #   処理: [
    #     1: repeats / epochs / network_rank が範囲内の整数か検証する
    #     2: learning_rate が 0 より大きく 1 以下の有限な数か検証する
    #     3: resolution が範囲内で RESOLUTION_STEP の倍数か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        _require_int_in_range("repeats", self.repeats, 1, MAX_REPEATS)
        _require_int_in_range("epochs", self.epochs, 1, MAX_EPOCHS)
        _require_int_in_range("network_rank", self.network_rank, 1, MAX_NETWORK_RANK)
        if (
            isinstance(self.learning_rate, bool)
            or not isinstance(self.learning_rate, (int, float))
            or not math.isfinite(self.learning_rate)
            or not 0 < self.learning_rate <= 1
        ):
            raise ValueError("learning_rate は 0 より大きく 1 以下の数で指定してください")
        _require_int_in_range("resolution", self.resolution, MIN_RESOLUTION, MAX_RESOLUTION)
        if self.resolution % RESOLUTION_STEP != 0:
            raise ValueError(f"resolution は {RESOLUTION_STEP} の倍数で指定してください")


# {
#   責務: [StrategyRecommendation: 推奨の戦略名・推奨設定・推奨理由を保持する]
#   フィールド: [
#     strategy: 推奨戦略の名前（small_set / standard / large_set）
#     options: 推奨の学習設定
#     reasons: 推奨理由の説明文の一覧
#   ]
# }
@dataclass(frozen=True)
class StrategyRecommendation:
    strategy: str
    options: TrainingOptions
    reasons: tuple[str, ...] = field(default_factory=tuple)


# {
#   責務: [ResolvedTrainingProfile: Auto / Manual / Advanced の結果として確定した学習設定と、各項目の由来を保持する]
#   フィールド: [
#     mode: 決め方（TrainingMode）
#     options: 確定した学習設定
#     sources: 項目名から由来（auto / manual / advanced）への対応
#   ]
#   処理: [1: 項目名・値・由来の行を表示用に並べて返す]
# }
@dataclass(frozen=True)
class ResolvedTrainingProfile:
    mode: TrainingMode
    options: TrainingOptions
    sources: Mapping[str, str]

    # {
    #   責務: [preview_rows: 学習設定のプレビュー行（項目・値・由来）を項目順に返す]
    #   処理: [
    #     1: OPTION_FIELDS の順に項目を取り出す
    #     2: 値を表示用の文字列へ変換する
    #     3: 由来と組にして返す
    #   ]
    #   引数: []
    #   戻り値: [(項目名, 値の文字列, 由来) の tuple]
    # }
    def preview_rows(self) -> tuple[tuple[str, str, str], ...]:
        rows: list[tuple[str, str, str]] = []
        for name in OPTION_FIELDS:
            value = getattr(self.options, name)
            text = f"{value:g}" if name == "learning_rate" else str(value)
            rows.append((name, text, self.sources[name]))
        return tuple(rows)


# 戦略名ごとの基本の学習設定（解像度を除く）。数値は初期値であり、実機での検証後に調整する。
_OPTIONS_BY_STRATEGY: Mapping[str, Mapping[str, Any]] = {
    STRATEGY_SMALL_SET: {"repeats": 10, "epochs": 10, "network_rank": 16, "learning_rate": 1e-4},
    STRATEGY_STANDARD: {"repeats": 5, "epochs": 10, "network_rank": 32, "learning_rate": 1e-4},
    STRATEGY_LARGE_SET: {"repeats": 2, "epochs": 10, "network_rank": 64, "learning_rate": 1e-4},
}


# {
#   責務: [recommend_strategy: 有効枚数と系統から推奨の戦略・学習設定・理由を決める]
#   処理: [
#     1: 有効枚数で戦略（少数・標準・多数）を選ぶ
#     2: 戦略の基本設定を取り、系統から推奨解像度を決める
#     3: 戦略・学習対象・解像度の理由を文字列にする
#   ]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [StrategyRecommendation（推奨戦略・設定・理由）]
# }
def recommend_strategy(summary: DatasetSummary) -> StrategyRecommendation:
    effective = summary.effective_sample_count
    if effective < SMALL_SAMPLE_THRESHOLD:
        strategy, label = STRATEGY_SMALL_SET, "少数セット向けの設定（ランクを下げて過学習を抑える）"
    elif effective > LARGE_SAMPLE_THRESHOLD:
        strategy, label = (
            STRATEGY_LARGE_SET,
            "多数セット向けの設定（ランクを上げて学習量を確保する）",
        )
    else:
        strategy, label = STRATEGY_STANDARD, "標準の設定"

    family = summary.model_family
    if family in RECOMMENDED_RESOLUTION_BY_FAMILY:
        resolution = RECOMMENDED_RESOLUTION_BY_FAMILY[family]
        resolution_reason = f"系統 {family} の推奨解像度 {resolution}px を使用します"
    else:
        resolution = DEFAULT_RESOLUTION
        resolution_reason = f"系統が不明のため既定の {resolution}px を使用します"

    options = TrainingOptions(resolution=resolution, **_OPTIONS_BY_STRATEGY[strategy])
    reasons = (
        f"有効枚数 {effective} 枚のため {label} を選びました",
        f"学習対象は {summary.target_type} と判定されました",
        resolution_reason,
    )
    return StrategyRecommendation(strategy=strategy, options=options, reasons=reasons)


# {
#   責務: [resolve_training_profile: 推奨設定に Manual / Advanced の上書きを適用し、確定した学習設定を返す]
#   処理: [
#     1: Auto で上書きが指定されていないかを確認する
#     2: 決め方が許す項目だけを上書きできるか確認する
#     3: 推奨設定に上書きを重ね、各項目の由来を記録する
#     4: 確定した設定を範囲検証付きで組み立てる
#   ]
#   引数: [
#     recommendation: 推奨戦略（StrategyRecommendation）
#     mode: 決め方（TrainingMode、文字列の "auto" 等も可）
#     overrides: 上書きする項目名と値の対応。未指定なら空
#   ]
#   戻り値: [ResolvedTrainingProfile（確定した設定と由来）]
#   エラー: [ValueError: Auto で上書きを指定した、許されない項目を上書きした、または値が範囲外の場合]
# }
def resolve_training_profile(
    recommendation: StrategyRecommendation,
    mode: TrainingMode | str,
    overrides: Mapping[str, Any] | None = None,
) -> ResolvedTrainingProfile:
    resolved_mode = TrainingMode(mode)
    changes = dict(overrides or {})
    if resolved_mode is TrainingMode.AUTO and changes:
        raise ValueError("Auto では上書きできません。Manual か Advanced を選んでください")

    allowed = _allowed_fields(resolved_mode)
    not_allowed = sorted(set(changes) - allowed)
    if not_allowed:
        raise ValueError(f"この決め方では上書きできない項目です: {', '.join(not_allowed)}")

    sources = {name: "auto" for name in OPTION_FIELDS}
    for name in changes:
        sources[name] = resolved_mode.value
    options = replace(recommendation.options, **changes)
    return ResolvedTrainingProfile(mode=resolved_mode, options=options, sources=sources)


# {
#   責務: [_allowed_fields: 決め方ごとに上書きを許す項目名の集合を返す]
#   処理: [1: AUTO は空、MANUAL は回数のみ、ADVANCED は全項目を返す]
#   引数: [mode: 決め方（TrainingMode）]
#   戻り値: [上書きを許す項目名の集合]
# }
def _allowed_fields(mode: TrainingMode) -> frozenset[str]:
    if mode is TrainingMode.MANUAL:
        return MANUAL_OVERRIDABLE_FIELDS
    if mode is TrainingMode.ADVANCED:
        return ADVANCED_OVERRIDABLE_FIELDS
    return frozenset()


# {
#   責務: [_require_int_in_range: 値が bool を除く整数で、指定範囲に収まることを検証する]
#   処理: [1: 型を検証し、範囲外なら ValueError を送出する]
#   引数: [
#     name: エラー表示に使う項目名
#     value: 検証する値
#     minimum: 許容する最小値
#     maximum: 許容する最大値
#   ]
#   戻り値: []
#   エラー: [ValueError: 整数でない、または範囲外の場合]
# }
def _require_int_in_range(name: str, value: object, minimum: int, maximum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} は整数で指定してください")
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} は {minimum} 以上 {maximum} 以下で指定してください")
