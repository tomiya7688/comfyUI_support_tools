"""CL Tagger系Built-in backend向けのタグ結果正規化（純粋ロジック、モデル読込・推論なし）。"""

from __future__ import annotations

import math
from collections.abc import Iterable

from comfyui_support_tools.shared.contracts.inspector_contracts import ScoredLabel

MAX_TAG_CHARS = 256


# {
#   責務: [
#     _validate_threshold: 信頼度の閾値が0以上1以下の有限な数値か検証する
#   ]
#   処理: [
#     1: boolとnumber以外を拒否する
#     2: NaNと無限大を拒否する
#     3: 0以上1以下の範囲外を拒否する
#     4: 検証した閾値をfloatで返す
#   ]
#   引数: [
#     threshold: 検証対象の信頼度閾値
#     name: エラーメッセージに使う閾値の名前
#   ]
#   戻り値: [
#     value: 検証済みの閾値（float）
#   ]
#   エラー: [
#     ValueError: 閾値が不正な場合
#   ]
# }
def _validate_threshold(threshold: object, name: str) -> float:
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise ValueError(f"{name} must be a number")
    value = float(threshold)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be between 0 and 1")
    return value


# {
#   責務: [
#     _validate_label: タグ名と信頼度を検証し、タグ名の前後空白を除去したScoredLabelを作る
#   ]
#   処理: [
#     1: タグ名が空でない文字列か検証する
#     2: タグ名の長さと制御文字を検証する
#     3: 信頼度がbool以外の有限な0以上1以下の数値か検証する
#     4: タグ名の前後空白を除去してScoredLabelを作る
#   ]
#   引数: [
#     name: タグ名
#     score: 信頼度
#   ]
#   戻り値: [
#     label: 検証済みのScoredLabel
#   ]
#   エラー: [
#     ValueError: タグ名または信頼度が不正な場合
#   ]
# }
def _validate_label(name: object, score: object) -> ScoredLabel:
    if not isinstance(name, str):
        raise ValueError("Tag name must be a string")
    stripped = name.strip()
    if not stripped or len(stripped) > MAX_TAG_CHARS or any(ord(char) < 32 for char in stripped):
        raise ValueError("Invalid tag name")
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        raise ValueError("Tag confidence must be a number")
    value = float(score)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError("Tag confidence must be between 0 and 1")
    return ScoredLabel(stripped, value)


# {
#   責務: [
#     normalize_tag_scores: タグ候補を検証、重複除去、閾値フィルタ、決定的な並べ替えにかけて返す
#   ]
#   処理: [
#     1: 閾値を検証する
#     2: 各候補のタグ名と信頼度を検証し、タグ名の前後空白を除去する
#     3: 同名タグは最も高い信頼度の候補を残す
#     4: 信頼度が閾値以上の候補だけを残す
#     5: 信頼度の高い順、同点はタグ名の昇順で並べる
#   ]
#   引数: [
#     entries: (タグ名, 信頼度) の反復可能オブジェクト
#     threshold: この値以上の信頼度だけを残す閾値（0以上1以下）
#   ]
#   戻り値: [
#     labels: 正規化済みのScoredLabelのタプル
#   ]
#   エラー: [
#     ValueError: 閾値またはいずれかの候補が不正な場合
#   ]
# }
def normalize_tag_scores(
    entries: Iterable[tuple[object, object]], threshold: float
) -> tuple[ScoredLabel, ...]:
    limit = _validate_threshold(threshold, "threshold")
    best: dict[str, ScoredLabel] = {}
    for name, score in entries:
        label = _validate_label(name, score)
        current = best.get(label.name)
        if current is None or label.score > current.score:
            best[label.name] = label
    kept = [label for label in best.values() if label.score >= limit]
    kept.sort(key=lambda label: (-label.score, label.name))
    return tuple(kept)


# {
#   責務: [
#     tag_names: 正規化済みタグ名の並びだけを取り出す
#   ]
#   処理: [
#     1: ScoredLabelの列からタグ名だけを順番どおりに取り出す
#   ]
#   引数: [
#     labels: normalize_tag_scoresの戻り値
#   ]
#   戻り値: [
#     names: タグ名のタプル
#   ]
# }
def tag_names(labels: Iterable[ScoredLabel]) -> tuple[str, ...]:
    return tuple(label.name for label in labels)
