"""LoRA学習前のデータセットを検査し、阻止エラーと主要リスクを純粋ロジックで判定する。

ファイル読込・画像解析・GUI・学習実行を行わない。呼び出し側が集計済みの数値を渡す。
判定の閾値は本モジュールの定数で定義し、処理本体へ数値を散在させない。
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum

from comfyui_support_tools.shared.model_family_registry import UNKNOWN_FAMILY

# 有効枚数がこの値未満なら、少数データによる過学習の危険があるとみなす。
SMALL_SAMPLE_THRESHOLD = 20
# 有効枚数がこの値を超えると、固定ステップでは学習量が不足しやすいとみなす。
LARGE_SAMPLE_THRESHOLD = 1000
# 重複画像の比率（重複数 / 画像数）がこの値以上なら、重複の支配とみなす。
DUPLICATE_RATIO_THRESHOLD = 0.3
# キャプション欠落の比率がこの値以上なら、キャプション品質の問題とみなす。
MISSING_CAPTION_RATIO_THRESHOLD = 0.1
# 背景の漏れ込み比率がこの値以上なら、背景リークの危険とみなす。
BACKGROUND_LEAK_RATIO_THRESHOLD = 0.3
# 多様性スコア（0〜1）がこの値未満なら、多様性不足とみなす。
DIVERSITY_SCORE_THRESHOLD = 0.4
# 最大クラスの占有率がこの値以上なら（2クラス以上のとき）、クラス偏りとみなす。
DOMINANT_CLASS_SHARE_THRESHOLD = 0.8
# 系統ごとの推奨最短辺（px）。未知の系統は sd1.5 の値を使う。
MIN_SHORT_SIDE_BY_FAMILY: Mapping[str, int] = {"sd1.5": 512, "sdxl": 1024}
DEFAULT_MIN_SHORT_SIDE = 512


# {
#   責務: [RiskKind: 学習前に可視化する主要リスクの種類を表す]
#   フィールド: [
#     value: リスクの文字列値（overfitting など）
#   ]
#   補足: [
#     OVERFITTING: 有効枚数が少なく過学習しやすい
#     UNDERFITTING: 有効枚数が多く固定ステップでは学習が足りにくい
#     BACKGROUND_LEAKAGE: 背景が学習対象へ漏れ込んでいる
#     INSUFFICIENT_DIVERSITY: 画像の多様性が不足している
#     DUPLICATE_DOMINANCE: 重複画像が学習を支配している
#     CAPTION_QUALITY: キャプションが欠落している
#     INSUFFICIENT_RESOLUTION: 最短辺が系統の推奨解像度に届いていない
#     CLASS_IMBALANCE: 特定のクラスに偏っている
#   ]
# }
class RiskKind(str, Enum):
    """学習前に提示するリスクの種類。"""

    OVERFITTING = "overfitting"
    UNDERFITTING = "underfitting"
    BACKGROUND_LEAKAGE = "background_leakage"
    INSUFFICIENT_DIVERSITY = "insufficient_diversity"
    DUPLICATE_DOMINANCE = "duplicate_dominance"
    CAPTION_QUALITY = "caption_quality"
    INSUFFICIENT_RESOLUTION = "insufficient_resolution"
    CLASS_IMBALANCE = "class_imbalance"


# {
#   責務: [DatasetSummary: 学習前に集計済みのデータセット情報を保持し、値の範囲を検証する]
#   フィールド: [
#     image_count: 学習対象の画像枚数
#     duplicate_count: 重複とみなした画像枚数（画像数以下）
#     target_type: 検出済みの学習対象の種類（character / style / object / unknown など）
#     model_family: 検出済みのモデル系統（sd1.5 / sdxl / unknown など）
#     median_short_side: 画像の短辺の中央値（px）。不明なら None
#     caption_missing_count: キャプションが無い画像枚数
#     background_leak_ratio: 背景の漏れ込み比率（0〜1）。不明なら None
#     diversity_score: 多様性スコア（0〜1）。不明なら None
#     class_counts: クラス名から画像枚数への対応。空なら偏り判定を行わない
#   ]
#   処理: [
#     1: 整数・比率・有限性を検証する
#     2: 重複枚数が画像枚数を超えないか検証する
#     3: 有効枚数（画像枚数から重複枚数を引いた値）を提供する
#   ]
#   エラー: [ValueError: 型・範囲・枚数の整合が不正な場合]
# }
@dataclass(frozen=True)
class DatasetSummary:
    image_count: int
    duplicate_count: int = 0
    target_type: str = UNKNOWN_FAMILY
    model_family: str = UNKNOWN_FAMILY
    median_short_side: int | None = None
    caption_missing_count: int = 0
    background_leak_ratio: float | None = None
    diversity_score: float | None = None
    class_counts: Mapping[str, int] = field(default_factory=dict)

    # {
    #   責務: [__post_init__: 生成直後に集計値の型・範囲・整合性を検証する]
    #   処理: [
    #     1: 枚数系の値が0以上の整数か検証する
    #     2: 重複枚数が画像枚数以下か検証する
    #     3: 比率・スコアが0以上1以下の有限な数か検証する
    #     4: 短辺が指定されている場合は正の整数か検証する
    #     5: クラス別枚数が0以上の整数か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        _require_non_negative_int("image_count", self.image_count)
        _require_non_negative_int("duplicate_count", self.duplicate_count)
        _require_non_negative_int("caption_missing_count", self.caption_missing_count)
        if self.duplicate_count > self.image_count:
            raise ValueError("duplicate_count は image_count 以下で指定してください")
        if self.caption_missing_count > self.image_count:
            raise ValueError("caption_missing_count は image_count 以下で指定してください")
        if self.median_short_side is not None:
            if _is_bool(self.median_short_side) or self.median_short_side <= 0:
                raise ValueError("median_short_side は正の整数で指定してください")
        _require_unit_interval_or_none("background_leak_ratio", self.background_leak_ratio)
        _require_unit_interval_or_none("diversity_score", self.diversity_score)
        for class_name, count in self.class_counts.items():
            _require_non_negative_int(f"class_counts[{class_name!r}]", count)

    # {
    #   責務: [effective_sample_count: 重複を除いた有効な学習枚数を返す]
    #   処理: [1: 画像枚数から重複枚数を引いて返す]
    #   引数: []
    #   戻り値: [有効枚数（整数）]
    # }
    @property
    def effective_sample_count(self) -> int:
        return self.image_count - self.duplicate_count


# {
#   責務: [RiskItem: 検出された1件のリスクと、その理由の説明を保持する]
#   フィールド: [
#     kind: リスクの種類
#     reason: 利用者へ示す判定理由（数値を含む文字列）
#   ]
# }
@dataclass(frozen=True)
class RiskItem:
    kind: RiskKind
    reason: str


# {
#   責務: [DatasetAssessment: 学習前のデータ検査結果（阻止エラーと主要リスク）を保持する]
#   フィールド: [
#     blocking_errors: 学習を開始できない理由（hard error）の一覧。空なら開始可能
#     risks: 検出されたリスク（warning）の一覧。学習は止めない
#   ]
#   処理: [
#     1: 阻止エラーが1件以上あるかを返す
#   ]
#   補足: [hard error は学習を止め、warning は理由を添えて提示するだけで学習は止めない]
# }
@dataclass(frozen=True)
class DatasetAssessment:
    blocking_errors: tuple[str, ...] = field(default_factory=tuple)
    risks: tuple[RiskItem, ...] = field(default_factory=tuple)

    # {
    #   責務: [is_blocked: 阻止エラーがあり学習を開始できないかを返す]
    #   処理: [1: blocking_errorsが空でないかを返す]
    #   引数: []
    #   戻り値: [阻止エラーがあれば True]
    # }
    @property
    def is_blocked(self) -> bool:
        return len(self.blocking_errors) > 0


# {
#   責務: [assess_dataset: 集計済みのデータセットを検査し、阻止エラーと主要リスクを返す]
#   処理: [
#     1: 画像が0枚なら阻止エラーを記録する
#     2: 各リスクの閾値を順に判定し、該当するものを記録する
#     3: 阻止エラーとリスクをまとめた検査結果を返す
#   ]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [DatasetAssessment（阻止エラーとリスクの一覧）]
#   補足: [リスクの並びは RiskKind の定義順になる。決定的な判定である]
# }
def assess_dataset(summary: DatasetSummary) -> DatasetAssessment:
    if summary.image_count == 0:
        # 画像が無い時は比率が定義できないため、リスク判定を行わず阻止エラーだけを返す
        return DatasetAssessment(blocking_errors=("学習画像が0枚です",))

    checks = (
        _check_overfitting,
        _check_underfitting,
        _check_background_leakage,
        _check_diversity,
        _check_duplicate_dominance,
        _check_caption_quality,
        _check_resolution,
        _check_class_imbalance,
    )
    risks = tuple(risk for risk in (check(summary) for check in checks) if risk is not None)
    return DatasetAssessment(risks=risks)


# {
#   責務: [_check_overfitting: 有効枚数が少なく過学習しやすいかを判定する]
#   処理: [1: 有効枚数が SMALL_SAMPLE_THRESHOLD 未満ならリスクを返す]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [該当すれば RiskItem、該当しなければ None]
# }
def _check_overfitting(summary: DatasetSummary) -> RiskItem | None:
    effective = summary.effective_sample_count
    if effective < SMALL_SAMPLE_THRESHOLD:
        return RiskItem(
            RiskKind.OVERFITTING,
            f"有効枚数が {effective} 枚で、{SMALL_SAMPLE_THRESHOLD} 枚未満のため過学習しやすいです",
        )
    return None


# {
#   責務: [_check_underfitting: 有効枚数が多く固定ステップでは学習が足りにくいかを判定する]
#   処理: [1: 有効枚数が LARGE_SAMPLE_THRESHOLD を超えるならリスクを返す]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [該当すれば RiskItem、該当しなければ None]
# }
def _check_underfitting(summary: DatasetSummary) -> RiskItem | None:
    effective = summary.effective_sample_count
    if effective > LARGE_SAMPLE_THRESHOLD:
        return RiskItem(
            RiskKind.UNDERFITTING,
            f"有効枚数が {effective} 枚で多く、固定ステップでは学習量が不足しやすいです",
        )
    return None


# {
#   責務: [_check_background_leakage: 背景が学習対象へ漏れ込んでいるかを判定する]
#   処理: [1: 漏れ込み比率が不明でなく閾値以上ならリスクを返す]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [該当すれば RiskItem、該当しなければ None]
# }
def _check_background_leakage(summary: DatasetSummary) -> RiskItem | None:
    ratio = summary.background_leak_ratio
    if ratio is not None and ratio >= BACKGROUND_LEAK_RATIO_THRESHOLD:
        return RiskItem(
            RiskKind.BACKGROUND_LEAKAGE,
            f"背景の漏れ込みが {ratio:.0%} あり、学習対象と背景が混ざりやすいです",
        )
    return None


# {
#   責務: [_check_diversity: 画像の多様性が不足しているかを判定する]
#   処理: [1: 多様性スコアが不明でなく閾値未満ならリスクを返す]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [該当すれば RiskItem、該当しなければ None]
# }
def _check_diversity(summary: DatasetSummary) -> RiskItem | None:
    score = summary.diversity_score
    if score is not None and score < DIVERSITY_SCORE_THRESHOLD:
        return RiskItem(
            RiskKind.INSUFFICIENT_DIVERSITY,
            f"多様性スコアが {score:.2f} で、構図や背景の変化が少ないです",
        )
    return None


# {
#   責務: [_check_duplicate_dominance: 重複画像が学習を支配しているかを判定する]
#   処理: [1: 重複比率が閾値以上ならリスクを返す]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [該当すれば RiskItem、該当しなければ None]
# }
def _check_duplicate_dominance(summary: DatasetSummary) -> RiskItem | None:
    ratio = summary.duplicate_count / summary.image_count
    if ratio >= DUPLICATE_RATIO_THRESHOLD:
        return RiskItem(
            RiskKind.DUPLICATE_DOMINANCE,
            f"重複画像が {summary.duplicate_count} 枚（{ratio:.0%}）あり、学習を偏らせやすいです",
        )
    return None


# {
#   責務: [_check_caption_quality: キャプションの欠落が多いかを判定する]
#   処理: [1: キャプション欠落比率が閾値以上ならリスクを返す]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [該当すれば RiskItem、該当しなければ None]
# }
def _check_caption_quality(summary: DatasetSummary) -> RiskItem | None:
    ratio = summary.caption_missing_count / summary.image_count
    if ratio >= MISSING_CAPTION_RATIO_THRESHOLD:
        return RiskItem(
            RiskKind.CAPTION_QUALITY,
            f"キャプションが無い画像が {summary.caption_missing_count} 枚（{ratio:.0%}）あります",
        )
    return None


# {
#   責務: [_check_resolution: 画像の短辺が系統の推奨解像度に届いているかを判定する]
#   処理: [
#     1: 短辺が不明なら判定を行わない
#     2: 系統の推奨最短辺を求める（未知の系統は既定値）
#     3: 短辺が推奨最短辺未満ならリスクを返す
#   ]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [該当すれば RiskItem、該当しなければ None]
# }
def _check_resolution(summary: DatasetSummary) -> RiskItem | None:
    if summary.median_short_side is None:
        return None
    minimum = MIN_SHORT_SIDE_BY_FAMILY.get(summary.model_family, DEFAULT_MIN_SHORT_SIDE)
    if summary.median_short_side < minimum:
        return RiskItem(
            RiskKind.INSUFFICIENT_RESOLUTION,
            f"短辺の中央値が {summary.median_short_side}px で、推奨の {minimum}px に届いていません",
        )
    return None


# {
#   責務: [_check_class_imbalance: 特定のクラスへ画像が偏っているかを判定する]
#   処理: [
#     1: クラスが2つ未満なら判定を行わない
#     2: 最大クラスの占有率を求める（合計が0なら判定を行わない）
#     3: 占有率が閾値以上ならリスクを返す
#   ]
#   引数: [summary: 集計済みのデータセット情報]
#   戻り値: [該当すれば RiskItem、該当しなければ None]
# }
def _check_class_imbalance(summary: DatasetSummary) -> RiskItem | None:
    counts = list(summary.class_counts.values())
    if len(counts) < 2:
        return None
    total = sum(counts)
    if total == 0:
        return None
    share = max(counts) / total
    if share >= DOMINANT_CLASS_SHARE_THRESHOLD:
        return RiskItem(
            RiskKind.CLASS_IMBALANCE,
            f"最大クラスが全体の {share:.0%} を占め、クラス間で偏っています",
        )
    return None


# {
#   責務: [_require_non_negative_int: 値が0以上の整数（bool除く）であることを検証する]
#   処理: [1: 型と範囲を検証し、不正なら ValueError を送出する]
#   引数: [
#     name: エラー表示に使う項目名
#     value: 検証する値
#   ]
#   戻り値: []
#   エラー: [ValueError: 整数でない、または負の場合]
# }
def _require_non_negative_int(name: str, value: object) -> None:
    if _is_bool(value) or not isinstance(value, int):
        raise ValueError(f"{name} は整数で指定してください")
    if value < 0:
        raise ValueError(f"{name} は 0 以上で指定してください")


# {
#   責務: [_require_unit_interval_or_none: 値が未指定か、0以上1以下の有限な数であることを検証する]
#   処理: [
#     1: None なら検証を終える
#     2: 数値（bool除く）で有限かを検証する
#     3: 0以上1以下かを検証する
#   ]
#   引数: [
#     name: エラー表示に使う項目名
#     value: 検証する値（未指定は None）
#   ]
#   戻り値: []
#   エラー: [ValueError: 数値でない、有限でない、または範囲外の場合]
# }
def _require_unit_interval_or_none(name: str, value: object) -> None:
    if value is None:
        return
    if _is_bool(value) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} は 0 以上 1 以下の有限な数で指定してください")


# {
#   責務: [_is_bool: 値が bool か判定する（bool は int の部分型のため別扱いにする）]
#   処理: [1: isinstance で bool かを返す]
#   引数: [value: 判定する値]
#   戻り値: [bool なら True]
# }
def _is_bool(value: object) -> bool:
    return isinstance(value, bool)
