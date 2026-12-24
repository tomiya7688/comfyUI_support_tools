"""PixAI Tagger出力の確率列から閾値以上のタグを決定的な順序で取り出す純粋ロジック。

ONNX読込や推論は行わない。呼び出し元が得た確率列とラベル表を入力にする。
"""

from __future__ import annotations

import math
import numbers
from collections.abc import Iterable

from .contracts.inspector_contracts import ScoredLabel


# {
#   責務: [_validate_threshold: 閾値が0以上1以下の有限な実数かを検証する]
#   処理: [bool・非数・範囲外を除外する]
#   引数: [threshold: 検証する閾値]
#   戻り値: [float: 検証済みの閾値]
#   エラー: [ValueError: 閾値が不正な場合]
# }
def _validate_threshold(threshold: object) -> float:
    if isinstance(threshold, bool) or not isinstance(threshold, numbers.Real):
        raise ValueError("thresholdは0〜1の実数で指定してください")
    value = float(threshold)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError("thresholdは0〜1の実数で指定してください")
    return value


# {
#   責務: [_validate_label: ラベル名を検証して前後の空白を除いた名前を返す]
#   処理: [文字列型・空でないこと・制御文字を含まないことを確認する]
#   引数: [label: 検証するラベル名]
#   戻り値: [str: 前後の空白を除いたラベル名]
#   エラー: [ValueError: ラベル名が不正な場合]
# }
def _validate_label(label: object) -> str:
    if not isinstance(label, str):
        raise ValueError("ラベルは文字列で指定してください")
    name = label.strip()
    if not name or any(ord(char) < 32 for char in name):
        raise ValueError("ラベル名が空、または制御文字を含みます")
    return name


# {
#   責務: [_validate_probability: 確率値が0以上1以下の有限な実数かを検証する]
#   処理: [bool・非数・NaN・無限大・範囲外を除外する]
#   引数: [probability: 検証する確率値]
#   戻り値: [float: 検証済みの確率値]
#   エラー: [ValueError: 確率値が不正な場合]
# }
def _validate_probability(probability: object) -> float:
    if isinstance(probability, bool) or not isinstance(probability, numbers.Real):
        raise ValueError("確率値は0〜1の実数で指定してください")
    value = float(probability)
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError("確率値は0〜1の実数で指定してください")
    return value


# {
#   責務: [select_threshold_tags: ラベル表と確率列から閾値以上のタグを確定的な順序で返す]
#   処理: [
#     1: 閾値を検証する
#     2: ラベル数と確率数の一致を確認する
#     3: ラベル名と確率値を検証する
#     4: 確率が閾値以上の要素を抽出する
#     5: 確率の降順、同確率はラベル名の昇順、最後は元の位置の昇順で並べる
#     6: ScoredLabelのtupleとして返す
#   ]
#   引数: [
#     labels: ラベル名の列（確率列と同じ順序）
#     probabilities: 各ラベルの確率値の列（0〜1）
#     threshold: 採用する下限値（この値以上のタグを採用する、0〜1）
#   ]
#   戻り値: [tuple[ScoredLabel, ...]: 閾値以上のタグ（確率の降順、同確率はラベル名の昇順）]
#   エラー: [
#     ValueError: 閾値・ラベル・確率値が不正、またはラベル数と確率数が一致しない場合
#   ]
# }
def select_threshold_tags(
    labels: Iterable[object],
    probabilities: Iterable[object],
    threshold: object,
) -> tuple[ScoredLabel, ...]:
    limit = _validate_threshold(threshold)
    label_list = list(labels)
    probability_list = list(probabilities)
    if len(label_list) != len(probability_list):
        raise ValueError("ラベル数と確率値の数が一致しません")

    candidates: list[tuple[float, str, int]] = []
    for index, (label, probability) in enumerate(zip(label_list, probability_list, strict=True)):
        name = _validate_label(label)
        score = _validate_probability(probability)
        if score >= limit:
            candidates.append((score, name, index))

    # 確率の降順、同確率はラベル名の昇順、最後は元の位置で並べ、結果を一意にする
    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    return tuple(ScoredLabel(name, score) for score, name, _ in candidates)
