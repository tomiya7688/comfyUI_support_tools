"""AnimeTimm系Taggerの出力（ラベルと信頼度の組）を正規化する純粋ロジック。

モデルの読込や推論は行わず、閾値の適用・ラベル名の正規化・決定的な並び作りだけを担当する。
既存の tag_result_normalizer.py は変更せず、本モジュールは独立して利用する。
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

# カテゴリ名。並びはこの順（general → character → rating）で固定する。
CATEGORY_GENERAL = "general"
CATEGORY_CHARACTER = "character"
CATEGORY_RATING = "rating"
CATEGORY_ORDER = (CATEGORY_GENERAL, CATEGORY_CHARACTER, CATEGORY_RATING)

# 入力の上限。PixAI backend側の上限と同程度に揃え、異常に大きな入力を拒否する。
MAX_LABEL_CHARS = 256
MAX_LABELS_PER_CATEGORY = 2000

_WHITESPACE = re.compile(r"\s+")


# {
#   責務: [ScoredTag: 正規化済みラベル1件と信頼度・カテゴリの組を保持する]
#   フィールド: [
#     category: general / character / rating のいずれか
#     name: 正規化済みのラベル名
#     score: 信頼度（0以上1以下の有限数）
#   ]
#   処理: [
#     1: 生成直後にカテゴリ・ラベル名・信頼度の値を検証する
#   ]
#   引数: []
#   戻り値: []
#   エラー: [ValueError: カテゴリ、ラベル名、信頼度のいずれかが不正な場合]
# }
@dataclass(frozen=True)
class ScoredTag:
    category: str
    name: str
    score: float

    # {
    #   責務: [__post_init__: 生成直後にフィールドの値を検証する]
    #   処理: [
    #     1: categoryが既知のカテゴリか検証する
    #     2: nameが正規化済みの形か検証する
    #     3: scoreが0以上1以下の有限数か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if self.category not in CATEGORY_ORDER:
            raise ValueError("未知のTagカテゴリです")
        if normalize_label(self.name) != self.name:
            raise ValueError("ラベル名が正規化されていません")
        validate_score(self.score)


# {
#   責務: [TagThresholds: カテゴリごとの採用閾値を保持する]
#   フィールド: [
#     general: general カテゴリの採用閾値（0以上1以下）
#     character: character カテゴリの採用閾値（0以上1以下）
#     rating: rating カテゴリの採用閾値（0以上1以下）
#   ]
#   処理: [
#     1: 生成直後に各閾値が0以上1以下の有限数か検証する
#   ]
#   引数: []
#   戻り値: []
#   エラー: [ValueError: 閾値が範囲外または有限数でない場合]
# }
@dataclass(frozen=True)
class TagThresholds:
    general: float = 0.35
    character: float = 0.85
    rating: float = 0.0

    # {
    #   責務: [__post_init__: 生成直後に各カテゴリの閾値を検証する]
    #   処理: [
    #     1: general・character・ratingの各閾値を順に検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの閾値が不正な場合]
    # }
    def __post_init__(self) -> None:
        for value in (self.general, self.character, self.rating):
            validate_score(value)


# {
#   責務: [normalize_label: 生のラベル名を比較可能な正規形へ変換する]
#   処理: [
#     1: 文字列か検証する
#     2: 連続する空白を1つの空白にまとめて前後を除去する
#     3: アンダースコアを空白へ置換する（例: blue_sky → blue sky）
#     4: 制御文字と上限を超える長さを拒否する
#     5: 小文字へ統一する
#   ]
#   引数: [raw: 生のラベル名]
#   戻り値: [正規化済みのラベル名（空でない文字列）]
#   エラー: [ValueError: 文字列でない、空、制御文字を含む、上限超過の場合]
# }
def normalize_label(raw: object) -> str:
    if not isinstance(raw, str):
        raise ValueError("ラベル名は文字列で指定してください")
    collapsed = _WHITESPACE.sub(" ", raw.replace("_", " ")).strip().lower()
    if not collapsed:
        raise ValueError("ラベル名が空です")
    if len(collapsed) > MAX_LABEL_CHARS or any(
        ord(char) < 32 or ord(char) == 127 for char in collapsed
    ):
        raise ValueError("ラベル名が不正です")
    return collapsed


# {
#   責務: [validate_score: 信頼度または閾値が0以上1以下の有限数か検証する]
#   処理: [
#     1: boolを含む数値以外を拒否する
#     2: NaNや無限大を拒否する
#     3: 0以上1以下の範囲を確認する
#   ]
#   引数: [score: 検証する信頼度または閾値]
#   戻り値: [float型に変換した値]
#   エラー: [ValueError: 数値でない、有限でない、範囲外の場合]
# }
def validate_score(score: object) -> float:
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        raise ValueError("信頼度は数値で指定してください")
    value = float(score)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError("信頼度は0以上1以下の有限数にしてください")
    return value


# {
#   責務: [select_labels: 1カテゴリ分のラベル・信頼度の組を正規化・重複排除・閾値適用して並べる]
#   処理: [
#     1: カテゴリと閾値を検証する
#     2: 件数上限を確認し、各要素を（ラベル名, 信頼度）の組として検証する
#     3: 正規化後のラベル名が重複する場合は信頼度の高い方を残す
#     4: 閾値以上の信頼度のラベルだけを残す
#     5: 信頼度の降順、同点はラベル名の昇順で並べる
#   ]
#   引数: [
#     entries: （ラベル名, 信頼度）の組の列
#     category: カテゴリ名（general / character / rating）
#     threshold: 採用する閾値（0以上1以下）
#   ]
#   戻り値: [採用されたScoredTagの不変タプル（決定的な順序）]
#   エラー: [ValueError: カテゴリ、閾値、件数、要素、ラベル名、信頼度のいずれかが不正な場合]
# }
def select_labels(
    entries: Sequence[tuple[str, float]],
    category: str,
    threshold: float,
) -> tuple[ScoredTag, ...]:
    if category not in CATEGORY_ORDER:
        raise ValueError("未知のTagカテゴリです")
    limit = validate_score(threshold)
    if len(entries) > MAX_LABELS_PER_CATEGORY:
        raise ValueError("ラベル数が上限を超えています")
    best: dict[str, float] = {}
    for entry in entries:
        if not isinstance(entry, (tuple, list)) or len(entry) != 2:
            raise ValueError("ラベルは（名前, 信頼度）の組で指定してください")
        name = normalize_label(entry[0])
        score = validate_score(entry[1])
        if name not in best or score > best[name]:
            best[name] = score
    selected = [ScoredTag(category, name, score) for name, score in best.items() if score >= limit]
    selected.sort(key=lambda tag: (-tag.score, tag.name))
    return tuple(selected)


# {
#   責務: [normalize_tagger_output: AnimeTimm系の全カテゴリ出力を閾値付きの決定的な一覧へ変換する]
#   処理: [
#     1: 未知のカテゴリ名が含まれないか検証する
#     2: 固定のカテゴリ順（general → character → rating）で各カテゴリを処理する
#     3: 出力に存在するカテゴリだけselect_labelsで正規化・閾値適用する
#     4: カテゴリ順に連結して返す
#   ]
#   引数: [
#     groups: カテゴリ名をキーとし、（ラベル名, 信頼度）の組の列を値とする対応表
#     thresholds: カテゴリごとの閾値（省略時は既定値）
#   ]
#   戻り値: [ScoredTagの不変タプル（カテゴリ順、同カテゴリ内は信頼度の降順・ラベル名の昇順）]
#   エラー: [ValueError: 未知のカテゴリ、または要素・ラベル・信頼度が不正な場合]
# }
def normalize_tagger_output(
    groups: Mapping[str, Sequence[tuple[str, float]]],
    thresholds: TagThresholds | None = None,
) -> tuple[ScoredTag, ...]:
    unknown = [key for key in groups if key not in CATEGORY_ORDER]
    if unknown:
        raise ValueError("未知のTagカテゴリが含まれています")
    limits = thresholds if thresholds is not None else TagThresholds()
    result: list[ScoredTag] = []
    for category in CATEGORY_ORDER:
        if category not in groups:
            continue
        result.extend(select_labels(groups[category], category, getattr(limits, category)))
    return tuple(result)
