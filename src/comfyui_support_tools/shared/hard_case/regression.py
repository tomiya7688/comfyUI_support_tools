"""固定 regression set の再評価と、モデル・設定間の比較（純粋ロジック）。

ケースの軸（素材・照明・動きなど）を持つ固定集合に対し、各実行の結果から
Top-1 / Top-3 / Top-5 の包含率、catastrophic failure 率、校正誤差、高confidenceの誤りを集計する。
実行そのものは行わず、結果の列を受け取って評価する。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from comfyui_support_tools.shared.hard_case._validation import (
    require_int_at_least,
    require_non_negative,
    require_text,
    require_unit_interval,
)
from comfyui_support_tools.shared.hard_case.calibration import (
    CalibrationSample,
    expected_calibration_error,
    high_confidence_errors,
)

# regression set の許容する軸。
REGRESSION_AXES = frozenset(
    {
        "material",
        "alpha_transmission",
        "texture",
        "lighting",
        "motion",
        "blur",
        "compression",
        "object_category",
        "reference_count",
        "media_kind",
    }
)
# 比較で「高いほど良い」指標と「低いほど良い」指標。
HIGHER_IS_BETTER = ("top1_rate", "top3_rate", "top5_rate")
LOWER_IS_BETTER = ("catastrophic_rate", "calibration_ece")


# {
#   責務: [RegressionCase: 固定 regression set の1ケースと、その評価軸を保持する]
#   フィールド: [
#     case_id: ケースの一意なID
#     axes: 軸名から値への辞書（REGRESSION_AXES の範囲内）
#   ]
# }
@dataclass(frozen=True)
class RegressionCase:
    case_id: str
    axes: Mapping[str, str] = field(default_factory=dict)

    # {
    #   責務: [__post_init__: ケースIDと評価軸を検証し、辞書を複製して固定する]
    #   処理: [
    #     1: case_id が空でないか確認する
    #     2: 軸名が既知か、値が空でないかを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: IDや軸が不正な場合]
    # }
    def __post_init__(self) -> None:
        require_text("case_id", self.case_id)
        axes = dict(self.axes)
        for name, value in axes.items():
            if name not in REGRESSION_AXES:
                raise ValueError(f"未知の評価軸です: {name!r}")
            require_text(f"axes[{name}]", value)
        object.__setattr__(self, "axes", axes)


# {
#   責務: [RegressionSet: 固定した regression set の名前と、重複のないケース列を保持する]
#   フィールド: [
#     name: regression set の名前
#     cases: ケースの列（case_id は一意）
#   ]
# }
@dataclass(frozen=True)
class RegressionSet:
    name: str
    cases: tuple[RegressionCase, ...]

    # {
    #   責務: [__post_init__: 名前・ケース数・ケースIDの一意性を検証する]
    #   処理: [
    #     1: name が空でないか確認する
    #     2: ケースが1件以上あるか確認する
    #     3: case_id の重複が無いか確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 名前が空、ケースが無い、またはIDが重複する場合]
    # }
    def __post_init__(self) -> None:
        require_text("name", self.name)
        cases = tuple(self.cases)
        if not cases:
            raise ValueError("regression set には1件以上のケースが必要です")
        ids = [c.case_id for c in cases]
        if len(set(ids)) != len(ids):
            raise ValueError("regression set の case_id が重複しています")
        object.__setattr__(self, "cases", cases)

    # {
    #   責務: [case_ids: ケースIDの集合を返す]
    #   処理: [
    #     1: 各ケースのIDを集める
    #   ]
    #   引数: []
    #   戻り値: [ids: ケースIDの集合]
    # }
    @property
    def case_ids(self) -> frozenset[str]:
        return frozenset(c.case_id for c in self.cases)


# {
#   責務: [CaseResult: 1ケースの実行結果（正解の順位・catastrophic・confidence・時間）を保持する]
#   フィールド: [
#     case_id: 対応するケースID
#     correct_rank: 正解候補の順位（1始まり）。候補に含まれなければNone
#     catastrophic: 破綻（catastrophic failure）が起きたか
#     confidence: 予測のconfidence（0から1）
#     runtime_seconds: 実行時間（秒）
#   ]
# }
@dataclass(frozen=True)
class CaseResult:
    case_id: str
    correct_rank: int | None
    catastrophic: bool
    confidence: float
    runtime_seconds: float

    # {
    #   責務: [__post_init__: 結果の項目を検証する]
    #   処理: [
    #     1: case_id が空でないか確認する
    #     2: correct_rank が None または1以上か確認する
    #     3: confidence と runtime_seconds の範囲を確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        require_text("case_id", self.case_id)
        if self.correct_rank is not None:
            require_int_at_least("correct_rank", self.correct_rank, 1)
        require_unit_interval("confidence", self.confidence)
        require_non_negative("runtime_seconds", self.runtime_seconds)


# {
#   責務: [RunSummary: 1回の実行（モデル・設定）の regression 集計結果を保持する]
#   フィールド: [
#     regression_set: 評価した regression set の名前
#     model_version: モデルのバージョン
#     config_id: 実行設定のID
#     case_count: ケース数
#     top1_rate: Top-1 で正解した割合
#     top3_rate: 正解が上位3件に含まれた割合
#     top5_rate: 正解が上位5件に含まれた割合
#     catastrophic_rate: catastrophic failure の割合
#     mean_runtime_seconds: 平均実行時間（秒）
#     calibration_ece: expected calibration error
#     high_confidence_error_ids: 高confidenceで誤ったケースID（別枠）
#   ]
# }
@dataclass(frozen=True)
class RunSummary:
    regression_set: str
    model_version: str
    config_id: str
    case_count: int
    top1_rate: float
    top3_rate: float
    top5_rate: float
    catastrophic_rate: float
    mean_runtime_seconds: float
    calibration_ece: float
    high_confidence_error_ids: tuple[str, ...]


# {
#   責務: [summarize_run: 固定 regression set の結果を1回分の指標に集計する]
#   処理: [
#     1: 結果がケースIDと過不足なく一致し、重複が無いか確認する
#     2: Top-1 / Top-3 / Top-5 の包含率と catastrophic 率を求める
#     3: 平均実行時間を求める
#     4: 正解判定を Top-1 として校正誤差を求める
#     5: 閾値以上の confidence で Top-1 を外したケースを別枠に抽出する
#   ]
#   引数: [
#     regression_set: 固定 regression set,
#     results: ケースごとの実行結果の列,
#     model_version: モデルのバージョン,
#     config_id: 実行設定のID,
#     confidence_threshold: 高confidenceとみなす下限,
#     n_bins: 校正の区間数
#   ]
#   戻り値: [summary: 集計結果]
#   エラー: [ValueError: 結果の過不足・重複がある、または入力が不正な場合]
# }
def summarize_run(
    regression_set: RegressionSet,
    results: Sequence[CaseResult],
    model_version: str,
    config_id: str,
    confidence_threshold: float = 0.8,
    n_bins: int = 10,
) -> RunSummary:
    require_text("model_version", model_version)
    require_text("config_id", config_id)
    result_ids = [r.case_id for r in results]
    if len(set(result_ids)) != len(result_ids):
        raise ValueError("結果の case_id が重複しています")
    if set(result_ids) != regression_set.case_ids:
        raise ValueError("結果が regression set のケースと一致しません")

    total = len(results)
    ranks = [r.correct_rank for r in results]
    top1 = sum(1 for k in ranks if k == 1) / total
    top3 = sum(1 for k in ranks if k is not None and k <= 3) / total
    top5 = sum(1 for k in ranks if k is not None and k <= 5) / total
    catastrophic = sum(1 for r in results if r.catastrophic) / total
    mean_runtime = sum(r.runtime_seconds for r in results) / total

    samples = [
        CalibrationSample(case_id=r.case_id, confidence=r.confidence, correct=r.correct_rank == 1)
        for r in results
    ]
    errors = high_confidence_errors(samples, confidence_threshold)
    return RunSummary(
        regression_set=regression_set.name,
        model_version=model_version,
        config_id=config_id,
        case_count=total,
        top1_rate=top1,
        top3_rate=top3,
        top5_rate=top5,
        catastrophic_rate=catastrophic,
        mean_runtime_seconds=mean_runtime,
        calibration_ece=expected_calibration_error(samples, n_bins),
        high_confidence_error_ids=tuple(e.case_id for e in errors),
    )


# {
#   責務: [RunComparison: 基準と候補の実行の差分と、悪化した指標を保持する]
#   フィールド: [
#     deltas: 指標名から（候補 - 基準）の差
#     regressed_metrics: 基準より悪化した指標名の列
#     new_high_confidence_error_ids: 候補でのみ発生した高confidenceの誤り
#   ]
# }
@dataclass(frozen=True)
class RunComparison:
    deltas: Mapping[str, float]
    regressed_metrics: tuple[str, ...]
    new_high_confidence_error_ids: tuple[str, ...]


# {
#   責務: [compare_runs: 同じ regression set の2回の実行を比較する]
#   処理: [
#     1: 両者が同じ regression set・同じケース数か確認する
#     2: 指標ごとの差（候補 - 基準）を求める
#     3: 高いほど良い指標が下がった、低いほど良い指標が上がったものを悪化とする
#     4: 候補だけに現れる高confidenceの誤りを抽出する
#   ]
#   引数: [baseline: 基準の集計, candidate: 候補の集計]
#   戻り値: [comparison: 比較結果]
#   エラー: [ValueError: regression set またはケース数が一致しない場合]
# }
def compare_runs(baseline: RunSummary, candidate: RunSummary) -> RunComparison:
    if baseline.regression_set != candidate.regression_set:
        raise ValueError("異なる regression set は比較できません")
    if baseline.case_count != candidate.case_count:
        raise ValueError("ケース数が一致しないため比較できません")

    deltas: dict[str, float] = {}
    regressed: list[str] = []
    for metric in HIGHER_IS_BETTER + LOWER_IS_BETTER:
        delta = getattr(candidate, metric) - getattr(baseline, metric)
        deltas[metric] = delta
        if metric in HIGHER_IS_BETTER and delta < 0:
            regressed.append(metric)
        if metric in LOWER_IS_BETTER and delta > 0:
            regressed.append(metric)

    base_errors = set(baseline.high_confidence_error_ids)
    new_errors = tuple(i for i in candidate.high_confidence_error_ids if i not in base_errors)
    return RunComparison(
        deltas=deltas,
        regressed_metrics=tuple(regressed),
        new_high_confidence_error_ids=new_errors,
    )
