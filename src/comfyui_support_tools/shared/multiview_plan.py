"""複数視点の入力から、補完対象の視点と視点間の矛盾の警告を決める純粋ロジック。

各視点の記述（視点名・実画像か推定画像か・信頼度・マスク面積比）だけを入力にし、
画像・モデル・外部コマンド・GUIは扱わない。
実画像がある視点は実画像を優先し、実画像が無い必要視点だけを補完対象にする。
警告は信頼度の低い視点、推定画像の多さ、視点名の重複や欠落を一覧で返す。
同じ入力からは必ず同じ結果を返す。
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

# 警告の種類: 視点名の重複。
WARNING_DUPLICATE_NAME = "duplicate_name"

# 警告の種類: 必要視点の欠落（入力に視点名が1件も無い）。
WARNING_MISSING_REQUIRED = "missing_required"

# 警告の種類: 信頼度が下限未満の視点。
WARNING_LOW_CONFIDENCE = "low_confidence"

# 警告の種類: 推定画像の割合が上限を超えている。
WARNING_ESTIMATED_MAJORITY = "estimated_majority"


# {
#   責務: [ViewRecord: 1視点分の入力記述（視点名・実画像か・信頼度・マスク面積比）を表す]
#   フィールド: [
#     name: 視点を識別する空でない文字列（例: front, side, back）
#     is_real: 実画像ならTrue、推定画像ならFalse
#     confidence: 視点の信頼度（0以上1以下の有限な数値）
#     mask_area_ratio: 画像全体に対するマスク面積の比（0以上1以下の有限な数値）
#   ]
#   処理: [
#     1: 生成直後に各フィールドの型と値の範囲を検証する
#   ]
#   エラー: [ValueError: nameが空、is_realがbool以外、数値が不正な場合]
# }
@dataclass(frozen=True)
class ViewRecord:
    name: str
    is_real: bool
    confidence: float
    mask_area_ratio: float

    # {
    #   責務: [__post_init__: 視点記述の値を検証する]
    #   処理: [
    #     1: nameが空でない文字列か確認する
    #     2: is_realがbool型か確認する
    #     3: confidenceとmask_area_ratioが0以上1以下の有限な数値か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name は空でない文字列で指定してください")
        if not isinstance(self.is_real, bool):
            raise ValueError("is_real は bool で指定してください")
        _check_ratio("confidence", self.confidence)
        _check_ratio("mask_area_ratio", self.mask_area_ratio)


# {
#   責務: [ViewCompletionPlan: 補完計画の結果（実画像を使う視点・補完対象・推定画像の再利用候補）を表す]
#   フィールド: [
#     use_real: 実画像を使う必要視点の名前。必要視点の入力順
#     complete_targets: 実画像が無く補完が必要な必要視点の名前。必要視点の入力順
#     reusable_estimated: 補完対象のうち推定画像が既にある視点の名前。補完対象の入力順
#   ]
# }
@dataclass(frozen=True)
class ViewCompletionPlan:
    use_real: tuple[str, ...]
    complete_targets: tuple[str, ...]
    reusable_estimated: tuple[str, ...]


# {
#   責務: [ViewWarning: 視点間の矛盾1件（警告の種類・対象の視点名・理由）を表す]
#   フィールド: [
#     code: 警告の種類（WARNING_* のいずれか）
#     view_name: 警告の対象となる視点名。全体に関する警告はNone
#     message: 警告の理由を示す日本語の文字列
#   ]
# }
@dataclass(frozen=True)
class ViewWarning:
    code: str
    view_name: str | None
    message: str


# {
#   責務: [_check_ratio: 0以上1以下の有限な数値であることを確認する]
#   処理: [
#     1: boolでなく数値であることを確認する
#     2: 有限かつ0以上1以下であることを確認する
#   ]
#   引数: [
#     field_name: エラーメッセージに出す値の名前
#     value: 確認する値
#   ]
#   戻り値: [なし]
#   エラー: [ValueError: 数値でない、有限でない、または範囲外の場合]
# }
def _check_ratio(field_name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} は数値で指定してください")
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{field_name} は0以上1以下の有限な数値で指定してください")


# {
#   責務: [_check_names: 必要視点名の列が空でない文字列で、重複が無いことを確認する]
#   処理: [
#     1: 列が1件以上あることを確認する
#     2: 各要素が空でない文字列であることを確認する
#     3: 同じ名前が2回以上ないことを確認する
#   ]
#   引数: [
#     required_views: 必要視点名の列
#   ]
#   戻り値: [なし]
#   エラー: [ValueError: 空の列、不正な要素、重複がある場合]
# }
def _check_names(required_views: Sequence[str]) -> None:
    if not required_views:
        raise ValueError("required_views は1件以上必要です")
    for name in required_views:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("required_views の要素は空でない文字列で指定してください")
    if len(set(required_views)) != len(required_views):
        raise ValueError("required_views に重複した視点名があります")


# {
#   責務: [plan_view_completion: 必要視点ごとに実画像を優先し、実画像が無い視点だけを補完対象にする]
#   処理: [
#     1: required_viewsの名前を検証する
#     2: 各視点記述の型と値を確認する（ViewRecordの生成時に検証済み）
#     3: 必要視点ごとに、実画像のうち信頼度が最も高い記述を探す（同点は入力順で先頭）
#     4: 実画像がある視点はuse_realに、無い視点はcomplete_targetsに入れる
#     5: 補完対象のうち推定画像が既にある視点をreusable_estimatedに入れる
#   ]
#   引数: [
#     views: 入力された視点記述の列（必要視点以外の名前は無視する）
#     required_views: 揃えたい必要視点名の列（順序が計画の順序になる）
#   ]
#   戻り値: [ViewCompletionPlan: 実画像を使う視点・補完対象・推定画像の再利用候補]
#   エラー: [ValueError: required_viewsが空、不正、または重複している場合]
#   補足: [生成・補完の実行は行わない純粋関数]
# }
def plan_view_completion(
    views: Sequence[ViewRecord],
    required_views: Sequence[str],
) -> ViewCompletionPlan:
    _check_names(required_views)
    best_real: dict[str, ViewRecord] = {}
    estimated_names: set[str] = set()
    for record in views:
        if record.is_real:
            current = best_real.get(record.name)
            # 信頼度が厳密に高い時だけ置き換え、同点は先に現れた記述を残す。
            if current is None or record.confidence > current.confidence:
                best_real[record.name] = record
        else:
            estimated_names.add(record.name)

    use_real: list[str] = []
    complete_targets: list[str] = []
    reusable_estimated: list[str] = []
    for name in required_views:
        if name in best_real:
            use_real.append(name)
            continue
        complete_targets.append(name)
        if name in estimated_names:
            reusable_estimated.append(name)
    return ViewCompletionPlan(
        use_real=tuple(use_real),
        complete_targets=tuple(complete_targets),
        reusable_estimated=tuple(reusable_estimated),
    )


# {
#   責務: [collect_view_warnings: 視点間の矛盾（重複・欠落・低信頼・推定画像の多さ）を警告の一覧にする]
#   処理: [
#     1: 閾値と必要視点名を検証する
#     2: 同じ視点名が2件以上ある場合、名前ごとに重複の警告を出す（入力順）
#     3: 必要視点名のうち入力に1件も無いものを欠落の警告にする（必要視点の順）
#     4: 信頼度がmin_confidence未満の視点ごとに低信頼の警告を出す（入力順）
#     5: 推定画像の割合がmax_estimated_ratioを超える時、全体の推定過多の警告を1件出す
#   ]
#   引数: [
#     views: 入力された視点記述の列
#     required_views: 揃えたい必要視点名の列
#     min_confidence: この値未満の信頼度を低信頼とみなす閾値（0以上1以下）
#     max_estimated_ratio: 推定画像の割合の上限（0以上1以下）
#   ]
#   戻り値: [tuple[ViewWarning, ...]: 検出した警告の一覧。矛盾が無ければ空]
#   エラー: [ValueError: required_viewsが不正、または閾値が0以上1以下の有限な数値でない場合]
#   補足: [警告の一覧を返すだけで、入力の修正や除外は行わない純粋関数]
# }
def collect_view_warnings(
    views: Sequence[ViewRecord],
    required_views: Sequence[str],
    *,
    min_confidence: float = 0.5,
    max_estimated_ratio: float = 0.5,
) -> tuple[ViewWarning, ...]:
    _check_names(required_views)
    _check_ratio("min_confidence", min_confidence)
    _check_ratio("max_estimated_ratio", max_estimated_ratio)

    warnings: list[ViewWarning] = []

    counts: dict[str, int] = {}
    for record in views:
        counts[record.name] = counts.get(record.name, 0) + 1
    for name, count in counts.items():
        if count >= 2:
            warnings.append(
                ViewWarning(WARNING_DUPLICATE_NAME, name, f"視点名 {name!r} が {count} 件あります")
            )

    for name in required_views:
        if name not in counts:
            warnings.append(
                ViewWarning(
                    WARNING_MISSING_REQUIRED, name, f"必要な視点 {name!r} が入力にありません"
                )
            )

    for record in views:
        if record.confidence < min_confidence:
            warnings.append(
                ViewWarning(
                    WARNING_LOW_CONFIDENCE,
                    record.name,
                    f"視点 {record.name!r} の信頼度 {record.confidence} が下限 {min_confidence} 未満です",
                )
            )

    if views:
        estimated_count = sum(1 for record in views if not record.is_real)
        estimated_ratio = estimated_count / len(views)
        if estimated_ratio > max_estimated_ratio:
            warnings.append(
                ViewWarning(
                    WARNING_ESTIMATED_MAJORITY,
                    None,
                    f"推定画像の割合 {estimated_ratio:.2f} が上限 {max_estimated_ratio} を超えています",
                )
            )
    return tuple(warnings)
