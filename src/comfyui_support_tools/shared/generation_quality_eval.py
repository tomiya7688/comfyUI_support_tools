from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

# 判定: 閾値を満たす良好な状態
VERDICT_PASS = "pass"
# 判定: 注意が必要だが失敗ではない状態
VERDICT_WARN = "warn"
# 判定: 閾値を下回る失敗の状態
VERDICT_FAIL = "fail"
# 判定の重さの順序（後ろほど悪い。画像全体の判定は最も重い判定を採用する）
_VERDICT_SEVERITY: tuple[str, ...] = (VERDICT_PASS, VERDICT_WARN, VERDICT_FAIL)

# 指標: 鮮明度（0〜1、高いほど良い）
METRIC_SHARPNESS = "sharpness"
# 指標: 色域の健全性（0〜1、高いほど良い）
METRIC_COLOR_GAMUT = "color_gamut"
# 指標: 破綻の無さ（0〜1、高いほど破綻が少ない）
METRIC_ARTIFACT_FREE = "artifact_free"

# 鮮明度: これ未満なら warn
SHARPNESS_WARN_BELOW = 0.5
# 鮮明度: これ未満なら fail
SHARPNESS_FAIL_BELOW = 0.3
# 色域: これ未満なら warn
COLOR_GAMUT_WARN_BELOW = 0.6
# 色域: これ未満なら fail
COLOR_GAMUT_FAIL_BELOW = 0.4
# 破綻の無さ: これ未満なら warn
ARTIFACT_FREE_WARN_BELOW = 0.7
# 破綻の無さ: これ未満なら fail
ARTIFACT_FREE_FAIL_BELOW = 0.5

# 指標名ごとの既定閾値（(warn_below, fail_below)）。読み取り専用
DEFAULT_THRESHOLDS: Mapping[str, tuple[float, float]] = MappingProxyType(
    {
        METRIC_SHARPNESS: (SHARPNESS_WARN_BELOW, SHARPNESS_FAIL_BELOW),
        METRIC_COLOR_GAMUT: (COLOR_GAMUT_WARN_BELOW, COLOR_GAMUT_FAIL_BELOW),
        METRIC_ARTIFACT_FREE: (ARTIFACT_FREE_WARN_BELOW, ARTIFACT_FREE_FAIL_BELOW),
    }
)

# 信頼度: 中程度と判定する最小サンプル数
CONFIDENCE_MIN_SAMPLES_MEDIUM = 10
# 信頼度: 高いと判定する最小サンプル数
CONFIDENCE_MIN_SAMPLES_HIGH = 30
# 信頼度ラベル: サンプル数が少ない
CONFIDENCE_LOW = "low"
# 信頼度ラベル: サンプル数が中程度
CONFIDENCE_MEDIUM = "medium"
# 信頼度ラベル: サンプル数が十分
CONFIDENCE_HIGH = "high"

# 高リスク条件: 集計対象とする最小サンプル数
HIGH_RISK_MIN_SAMPLES = 10
# 高リスク条件: 破綻率（fail件数/サンプル数）がこの値以上なら高リスク
HIGH_RISK_FAIL_RATE = 0.3

# Wilson区間の z 値（95%信頼区間）
WILSON_Z_95 = 1.96
# 生成条件の値が未設定の時に集計で使う表示名
UNSET_CONDITION_LABEL = "(未設定)"


# {
# 責務: [ _validate_threshold_pair: 指標の閾値組が0〜1かつ fail_below <= warn_below かを検証する ]
# 処理: [ 1: 両方が有限の実数で0〜1の範囲かを確認する, 2: fail_below が warn_below 以下かを確認する ]
# 引数: [ metric_name: 閾値の対象指標名, warn_below: warn判定の境界, fail_below: fail判定の境界 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 閾値が不正な場合 ]
# }
def _validate_threshold_pair(metric_name: str, warn_below: float, fail_below: float) -> None:
    for label, value in (("warn_below", warn_below), ("fail_below", fail_below)):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{metric_name}の{label}は数値で指定してください")
        if not math.isfinite(value) or not 0.0 <= value <= 1.0:
            raise ValueError(f"{metric_name}の{label}は0〜1の有限値で指定してください: {value}")
    if fail_below > warn_below:
        raise ValueError(f"{metric_name}のfail_belowはwarn_below以下で指定してください")


# {
# 責務: [ _resolve_threshold: 指標の閾値組を取り出して検証する ]
# 処理: [ 1: 指定の閾値表から指標名を探す, 2: 見つからなければ例外にする, 3: 閾値組を検証して返す ]
# 引数: [ metric_name: 指標名, thresholds: 指標名から(warn_below, fail_below)への対応表 ]
# 戻り値: [ tuple[float, float]: (warn_below, fail_below) ]
# エラー: [ ValueError: 指標の閾値が無い、または閾値が不正な場合 ]
# }
def _resolve_threshold(
    metric_name: str, thresholds: Mapping[str, tuple[float, float]]
) -> tuple[float, float]:
    if metric_name not in thresholds:
        raise ValueError(f"閾値が指定されていない指標です: {metric_name}")
    warn_below, fail_below = thresholds[metric_name]
    _validate_threshold_pair(metric_name, warn_below, fail_below)
    return warn_below, fail_below


# {
# 責務: [ _validate_metric_value: 指標値が0〜1の有限な実数かを検証して float で返す ]
# 処理: [ 1: boolでない実数かを確認する, 2: 有限かつ0〜1の範囲かを確認する, 3: float に変換して返す ]
# 引数: [ metric_name: 指標名, value: 検証する指標値 ]
# 戻り値: [ float: 検証済みの指標値 ]
# エラー: [ ValueError: 型が不正、または範囲外の場合 ]
# }
def _validate_metric_value(metric_name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{metric_name}の値は数値で指定してください")
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise ValueError(f"{metric_name}の値は0〜1の有限値で指定してください: {value}")
    return number


# {
# 責務: [ classify_metric: 1つの指標値を閾値で pass / warn / fail に分類する ]
# 処理: [ 1: 指標値を検証する, 2: 閾値を解決する, 3: fail_below未満ならfail、warn_below未満ならwarn、それ以外はpassを返す ]
# 引数: [ metric_name: 指標名, value: 0〜1の指標値（高いほど良い）, thresholds: 指標名から(warn_below, fail_below)への対応表。Noneなら DEFAULT_THRESHOLDS ]
# 戻り値: [ str: VERDICT_PASS / VERDICT_WARN / VERDICT_FAIL のいずれか ]
# エラー: [ ValueError: 値や閾値が不正な場合 ]
# 補足: [ 境界値は warn_below・fail_below ちょうどなら上位の判定（pass側）になる ]
# }
def classify_metric(
    metric_name: str,
    value: object,
    thresholds: Mapping[str, tuple[float, float]] | None = None,
) -> str:
    number = _validate_metric_value(metric_name, value)
    table = DEFAULT_THRESHOLDS if thresholds is None else thresholds
    warn_below, fail_below = _resolve_threshold(metric_name, table)
    if number < fail_below:
        return VERDICT_FAIL
    if number < warn_below:
        return VERDICT_WARN
    return VERDICT_PASS


# {
# 責務: [ GenerationRecord: 1枚の生成画像の生成条件と指標値を保持する ]
# フィールド: [
#   image_id: 画像を識別する空でない文字列,
#   conditions: seed・steps・checkpoint等の生成条件（条件名から値への対応）,
#   metrics: 指標名から0〜1の指標値への対応（高いほど良い）
# ]
# 処理: [ 1: image_idを検証する, 2: 指標値を検証する, 3: 条件と指標を読み取り専用で保持する ]
# 補足: [ 指標値は生成器に依存しない0〜1の正規化済み値を想定する ]
# }
@dataclass(frozen=True)
class GenerationRecord:
    image_id: str
    conditions: Mapping[str, object]
    metrics: Mapping[str, float]

    # {
    # 責務: [ __post_init__: 生成記録の入力を検証し、コピーを読み取り専用で保持する ]
    # 処理: [ 1: image_idが空でない文字列か確認する, 2: 指標が1件以上あり各値が有効か確認する, 3: 条件と指標を読み取り専用の辞書に差し替える ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # エラー: [ ValueError: image_idや指標が不正な場合 ]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.image_id, str) or not self.image_id:
            raise ValueError("image_idは空でない文字列で指定してください")
        if not self.metrics:
            raise ValueError(f"指標が1件もありません: {self.image_id}")
        metrics = {
            str(name): _validate_metric_value(str(name), value)
            for name, value in self.metrics.items()
        }
        object.__setattr__(self, "conditions", MappingProxyType(dict(self.conditions)))
        object.__setattr__(self, "metrics", MappingProxyType(metrics))


# {
# 責務: [ ImageQualityResult: 1枚の画像の指標ごとの判定と総合判定を保持する ]
# フィールド: [
#   image_id: 画像ID,
#   verdict: 最も重い指標判定（画像全体の判定）,
#   metric_verdicts: 指標名から pass / warn / fail への対応,
#   conditions: 生成条件の読み取り専用コピー
# ]
# 処理: [ 1: 判定結果を読み取り専用で保持する ]
# }
@dataclass(frozen=True)
class ImageQualityResult:
    image_id: str
    verdict: str
    metric_verdicts: Mapping[str, str]
    conditions: Mapping[str, object]


# {
# 責務: [ classify_record: 生成記録の全指標を分類し、画像全体の判定を決める ]
# 処理: [ 1: 各指標を閾値で分類する, 2: 最も重い判定を画像全体の判定にする, 3: 判定結果を返す ]
# 引数: [ record: 生成記録, thresholds: 指標名から(warn_below, fail_below)への対応表。Noneなら DEFAULT_THRESHOLDS ]
# 戻り値: [ ImageQualityResult: 画像ごとの判定結果 ]
# エラー: [ ValueError: 閾値が無い指標がある、または閾値が不正な場合 ]
# 補足: [ 指標が1つでも fail なら画像全体は fail になる（hard reject の初期方針） ]
# }
def classify_record(
    record: GenerationRecord,
    thresholds: Mapping[str, tuple[float, float]] | None = None,
) -> ImageQualityResult:
    metric_verdicts = {
        name: classify_metric(name, value, thresholds) for name, value in record.metrics.items()
    }
    worst = max(metric_verdicts.values(), key=_VERDICT_SEVERITY.index)
    return ImageQualityResult(
        image_id=record.image_id,
        verdict=worst,
        metric_verdicts=MappingProxyType(metric_verdicts),
        conditions=record.conditions,
    )


# {
# 責務: [ wilson_interval: 二項比率のWilson 95%信頼区間を計算する ]
# 処理: [ 1: 比率と件数から中心と半幅を計算する, 2: 0〜1の範囲に収めて下限と上限を返す ]
# 引数: [ fail_count: 失敗件数, sample_count: サンプル数（1以上）]
# 戻り値: [ tuple[float, float]: (下限, 上限) ]
# エラー: [ ValueError: sample_countが1未満、またはfail_countが範囲外の場合 ]
# }
def _wilson_interval(fail_count: int, sample_count: int) -> tuple[float, float]:
    if sample_count < 1:
        raise ValueError("sample_countは1以上で指定してください")
    if not 0 <= fail_count <= sample_count:
        raise ValueError("fail_countはサンプル数の範囲で指定してください")
    rate = fail_count / sample_count
    z2 = WILSON_Z_95 * WILSON_Z_95
    denominator = 1.0 + z2 / sample_count
    center = (rate + z2 / (2.0 * sample_count)) / denominator
    half_width = (
        WILSON_Z_95
        * math.sqrt(rate * (1.0 - rate) / sample_count + z2 / (4.0 * sample_count**2))
        / denominator
    )
    return max(0.0, center - half_width), min(1.0, center + half_width)


# {
# 責務: [ confidence_level: サンプル数から信頼度ラベルを決める ]
# 処理: [ 1: 高信頼の最小件数以上ならhighを返す, 2: 中程度の最小件数以上ならmediumを返す, 3: それ未満はlowを返す ]
# 引数: [ sample_count: サンプル数 ]
# 戻り値: [ str: CONFIDENCE_LOW / CONFIDENCE_MEDIUM / CONFIDENCE_HIGH のいずれか ]
# }
def confidence_level(sample_count: int) -> str:
    if sample_count >= CONFIDENCE_MIN_SAMPLES_HIGH:
        return CONFIDENCE_HIGH
    if sample_count >= CONFIDENCE_MIN_SAMPLES_MEDIUM:
        return CONFIDENCE_MEDIUM
    return CONFIDENCE_LOW


# {
# 責務: [ ConditionSummary: 1つの生成条件の値についての判定件数・破綻率・信頼度を保持する ]
# フィールド: [
#   condition_key: 集計した生成条件名,
#   condition_label: 条件値の表示名（未設定はUNSET_CONDITION_LABEL）,
#   sample_count: 元データ件数,
#   pass_count: pass件数,
#   warn_count: warn件数,
#   fail_count: fail件数,
#   fail_rate: fail件数/サンプル数,
#   fail_rate_low: fail_rateのWilson 95%下限,
#   fail_rate_high: fail_rateのWilson 95%上限,
#   confidence: サンプル数に基づく信頼度ラベル
# ]
# 処理: [ 1: 件数と比率を保持する, 2: 信頼区間と信頼度を保持する ]
# }
@dataclass(frozen=True)
class ConditionSummary:
    condition_key: str
    condition_label: str
    sample_count: int
    pass_count: int
    warn_count: int
    fail_count: int
    fail_rate: float
    fail_rate_low: float
    fail_rate_high: float
    confidence: str


# {
# 責務: [ summarize_by_condition: 判定結果を指定の生成条件の値ごとに集計する ]
# 処理: [ 1: 条件値（未設定を含む）ごとに判定件数を数える, 2: 破綻率とWilson区間と信頼度を計算する, 3: 条件値の表示名順に並べて返す ]
# 引数: [ results: 画像ごとの判定結果の列, condition_key: 集計する生成条件名 ]
# 戻り値: [ tuple[ConditionSummary, ...]: 条件値ごとの集計結果。結果が空なら空のtuple ]
# 補足: [ 条件値が無い画像は UNSET_CONDITION_LABEL として集計する ]
# }
def summarize_by_condition(
    results: Sequence[ImageQualityResult],
    condition_key: str,
) -> tuple[ConditionSummary, ...]:
    buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {VERDICT_PASS: 0, VERDICT_WARN: 0, VERDICT_FAIL: 0}
    )
    for result in results:
        value = result.conditions.get(condition_key)
        label = UNSET_CONDITION_LABEL if value is None else str(value)
        buckets[label][result.verdict] += 1

    summaries: list[ConditionSummary] = []
    for label in sorted(buckets):
        counts = buckets[label]
        sample_count = sum(counts.values())
        fail_count = counts[VERDICT_FAIL]
        low, high = _wilson_interval(fail_count, sample_count)
        summaries.append(
            ConditionSummary(
                condition_key=condition_key,
                condition_label=label,
                sample_count=sample_count,
                pass_count=counts[VERDICT_PASS],
                warn_count=counts[VERDICT_WARN],
                fail_count=fail_count,
                fail_rate=fail_count / sample_count,
                fail_rate_low=low,
                fail_rate_high=high,
                confidence=confidence_level(sample_count),
            )
        )
    return tuple(summaries)


# {
# 責務: [ find_high_risk_conditions: 集計結果から破綻率が高く十分なサンプルがある条件を抽出する ]
# 処理: [ 1: サンプル数が下限以上で破綻率が閾値以上の条件を選ぶ, 2: 破綻率の高い順、同率は条件名順に並べる ]
# 引数: [ summaries: summarize_by_condition の結果, min_samples: 最小サンプル数, fail_rate_threshold: 高リスクとする破綻率の下限 ]
# 戻り値: [ tuple[ConditionSummary, ...]: 高リスク条件の集計。該当が無ければ空のtuple ]
# エラー: [ ValueError: min_samplesが1未満、またはfail_rate_thresholdが0〜1の範囲外の場合 ]
# 補足: [ 結果は表示や隔離候補の提示に使い、自動削除には使わない ]
# }
def find_high_risk_conditions(
    summaries: Sequence[ConditionSummary],
    min_samples: int = HIGH_RISK_MIN_SAMPLES,
    fail_rate_threshold: float = HIGH_RISK_FAIL_RATE,
) -> tuple[ConditionSummary, ...]:
    if isinstance(min_samples, bool) or not isinstance(min_samples, int) or min_samples < 1:
        raise ValueError("min_samplesは1以上の整数で指定してください")
    if not 0.0 <= fail_rate_threshold <= 1.0:
        raise ValueError("fail_rate_thresholdは0〜1の範囲で指定してください")
    risky = [
        summary
        for summary in summaries
        if summary.sample_count >= min_samples and summary.fail_rate >= fail_rate_threshold
    ]
    risky.sort(key=lambda summary: (-summary.fail_rate, summary.condition_label))
    return tuple(risky)
