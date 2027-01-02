"""数値で与えた形状・属性・ランドマークの参考記述を、決定的に重み付き統合する純粋関数を提供するモジュール。

画像読み込み・モデル・GUI・外部コマンドは使わない。同じ入力には常に同じ Prior 辞書を返す。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

# {
#   責務: [
#     REFERENCE_SMOOTHING: 総重みから参考の信頼度を求める平滑化定数を保持する
#   ]
#   フィールド: [
#     正の実数。総重みがこの値と同じ時、信頼度の基準値は 0.5 になる。少数参考で過信しないための定数
#   ]
# }
REFERENCE_SMOOTHING: float = 3.0

# {
#   責務: [
#     ALLOWED_DESCRIPTION_KEYS: 参考記述の1件が持てるキーの集合を保持する
#   ]
#   フィールド: [
#     weight, shape, attributes, landmarks の4つ。これ以外のキーは ValueError にする
#   ]
# }
ALLOWED_DESCRIPTION_KEYS: frozenset[str] = frozenset({"weight", "shape", "attributes", "landmarks"})


# {
#   責務: [
#     _as_weight: 参考1件の重みを検証して正の実数にする
#   ]
#   処理: [
#     1: None の場合は既定値 1.0 とする, 2: bool と非数値は TypeError にする,
#     3: 有限かつ正でない値は ValueError にする
#   ]
#   引数: [
#     raw: 参考の重み（None、または正の有限な実数）
#   ]
#   戻り値: [
#     weight: 検証済みの正の実数
#   ]
#   副作用: [ なし ]
#   エラー: [
#     TypeError: 数値でない場合（boolを含む）,
#     ValueError: 有限でない、または0以下の場合
#   ]
# }
def _as_weight(raw: Any) -> float:
    if raw is None:
        return 1.0
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise TypeError("weight は数値で指定してください")
    weight = float(raw)
    if not math.isfinite(weight) or weight <= 0.0:
        raise ValueError("weight は有限な正の数で指定してください")
    return weight


# {
#   責務: [
#     _normalize_shape: 形状スコアを合計1の分布に正規化する
#   ]
#   処理: [
#     1: 空の場合は未観測を表す None を使うよう ValueError にする, 2: 各スコアが有限な非負数であることを確認する,
#     3: 合計で割り、ラベル順に並べた分布を返す
#   ]
#   引数: [
#     shape: ラベル名から非負のスコアへの対応
#   ]
#   戻り値: [
#     distribution: ラベル名から合計1の確率への対応（ラベルの昇順）
#   ]
#   副作用: [ なし ]
#   エラー: [
#     TypeError: 値が数値でない場合（boolを含む）,
#     ValueError: 空、非有限、負、または合計が0以下の場合
#   ]
# }
def _normalize_shape(shape: Mapping[str, Any]) -> dict[str, float]:
    if not shape:
        raise ValueError("shape は空にできません。未観測は None で表してください")
    scores: dict[str, float] = {}
    for label in sorted(shape):
        raw = shape[label]
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise TypeError("shape のスコアは数値で指定してください")
        score = float(raw)
        if not math.isfinite(score) or score < 0.0:
            raise ValueError("shape のスコアは有限な非負の数で指定してください")
        scores[label] = score
    total = sum(scores.values())
    if total <= 0.0:
        raise ValueError("shape のスコア合計は正である必要があります")
    return {label: scores[label] / total for label in sorted(scores)}


# {
#   責務: [
#     _normalize_landmarks: ランドマーク座標の対応を検証し、欠けた項目を None のまま保つ
#   ]
#   処理: [
#     1: 各値が None か有限な (x, y) の数値組であることを確認する, 2: 名前の昇順に並べ直す
#   ]
#   引数: [
#     landmarks: ランドマーク名から (x, y) または None への対応
#   ]
#   戻り値: [
#     points: ランドマーク名から (x, y) の float 組または None への対応（名前の昇順）
#   ]
#   副作用: [ なし ]
#   エラー: [
#     TypeError: 座標が2要素の数値組でない場合（boolを含む）,
#     ValueError: 座標が有限でない場合
#   ]
# }
def _normalize_landmarks(
    landmarks: Mapping[str, Any],
) -> dict[str, tuple[float, float] | None]:
    points: dict[str, tuple[float, float] | None] = {}
    for name in sorted(landmarks):
        raw = landmarks[name]
        if raw is None:
            points[name] = None
            continue
        if not isinstance(raw, (tuple, list)) or len(raw) != 2:
            raise TypeError("landmarks の値は (x, y) の組または None で指定してください")
        xy: list[float] = []
        for value in raw:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError("landmarks の座標は数値で指定してください")
            xy.append(float(value))
        if not all(math.isfinite(value) for value in xy):
            raise ValueError("landmarks の座標は有限な数で指定してください")
        points[name] = (xy[0], xy[1])
    return points


# {
#   責務: [
#     _normalize_attributes: 属性値の対応を検証し、欠けた属性を None のまま保つ
#   ]
#   処理: [
#     1: 各値が None か文字列であることを確認する, 2: 属性名の昇順に並べ直す
#   ]
#   引数: [
#     attributes: 属性名から属性値（文字列）または None への対応
#   ]
#   戻り値: [
#     values: 属性名から属性値または None への対応（属性名の昇順）
#   ]
#   副作用: [ なし ]
#   エラー: [
#     TypeError: 値が文字列でも None でもない場合
#   ]
# }
def _normalize_attributes(attributes: Mapping[str, Any]) -> dict[str, str | None]:
    values: dict[str, str | None] = {}
    for name in sorted(attributes):
        raw = attributes[name]
        if raw is not None and not isinstance(raw, str):
            raise TypeError("attributes の値は文字列または None で指定してください")
        values[name] = raw
    return values


# {
#   責務: [
#     integrate_reference_prior: 数値で与えた参考記述を重み付きで統合し、決定的な Prior 辞書を作る
#   ]
#   処理: [
#     1: 各参考記述の未知キー・重み・形状・属性・ランドマークを検証する,
#     2: 総重みから信頼度係数 reliance = 総重み / (総重み + smoothing) を求める（参考が少ないほど低い）,
#     3: 形状は観測された参考の重み付き平均分布にする,
#     4: 属性は重み付き多数決で値を決める（同点は値の文字列順で決める）,
#     5: ランドマークは観測された参考の重み付き平均座標にする,
#     6: 各項目の信頼度は「観測された重みの割合 × reliance」（属性は勝者の重みの割合 × reliance）にする,
#     7: 観測が1件もない項目は None にする
#   ]
#   引数: [
#     descriptions: 参考記述の列。各要素は次のキーを持つ辞書。
#       weight（任意、正の数、既定 1.0）, shape（任意、ラベルから非負スコアへの辞書、または None）,
#       attributes（任意、属性名から文字列または None への辞書）, landmarks（任意、名前から (x, y) または None への辞書）,
#     smoothing: 信頼度係数の平滑化定数（正の数、既定は REFERENCE_SMOOTHING）
#   ]
#   戻り値: [
#     prior: 次のキーを持つ辞書。
#       reference_count（参考件数）, total_weight（総重み）, reliance（信頼度係数）,
#       shape（{"labels": ラベルから確率への辞書, "confidence": 信頼度} または None）,
#       attributes（属性名から {"value", "confidence"} または None への辞書）,
#       landmarks（名前から {"x", "y", "confidence"} または None への辞書）
#   ]
#   副作用: [ なし。引数の辞書は変更しない ]
#   エラー: [
#     TypeError: 参考記述が辞書でない、または数値・文字列の型が合わない場合,
#     ValueError: 未知のキー、非有効な重み・スコア・座標、空の形状、または smoothing が正でない場合
#   ]
#   補足: [
#     同じ入力には常に同じ結果を返す（辞書のキー順に依存しない）。
#     参考が0件の場合は reliance = 0.0 とし、全項目を None にする。
#   ]
# }
def integrate_reference_prior(
    descriptions: Sequence[Mapping[str, Any]],
    *,
    smoothing: float = REFERENCE_SMOOTHING,
) -> dict[str, Any]:
    if isinstance(smoothing, bool) or not isinstance(smoothing, (int, float)):
        raise TypeError("smoothing は数値で指定してください")
    if not math.isfinite(float(smoothing)) or float(smoothing) <= 0.0:
        raise ValueError("smoothing は有限な正の数で指定してください")
    smoothing = float(smoothing)

    # 1件ずつ検証し、正規化済みの記述を作る
    parsed: list[
        tuple[
            float,
            dict[str, float] | None,
            dict[str, str | None],
            dict[str, tuple[float, float] | None],
        ]
    ] = []
    for description in descriptions:
        if not isinstance(description, Mapping):
            raise TypeError("参考記述は辞書で指定してください")
        unknown = set(description) - ALLOWED_DESCRIPTION_KEYS
        if unknown:
            raise ValueError(f"未知のキーがあります: {sorted(unknown)}")
        weight = _as_weight(description.get("weight"))
        raw_shape = description.get("shape")
        shape = None if raw_shape is None else _normalize_shape(raw_shape)
        attributes = _normalize_attributes(description.get("attributes") or {})
        landmarks = _normalize_landmarks(description.get("landmarks") or {})
        parsed.append((weight, shape, attributes, landmarks))

    # 総重みと信頼度係数。参考が少ないほど reliance は小さくなる
    total_weight = sum(item[0] for item in parsed)
    reliance = total_weight / (total_weight + smoothing) if total_weight > 0.0 else 0.0

    # 形状: 形状を観測した参考だけの重み付き平均分布
    shape_weight = sum(item[0] for item in parsed if item[1] is not None)
    shape_out: dict[str, Any] | None = None
    if shape_weight > 0.0:
        labels = sorted({label for _, dist, _, _ in parsed if dist is not None for label in dist})
        labels_out = {
            label: sum(
                weight * dist.get(label, 0.0) for weight, dist, _, _ in parsed if dist is not None
            )
            / shape_weight
            for label in labels
        }
        shape_out = {"labels": labels_out, "confidence": (shape_weight / total_weight) * reliance}

    # 属性: 重み付き多数決。同点は値の文字列順で先のものを採る
    attribute_names = sorted({name for _, _, attrs, _ in parsed for name in attrs})
    attributes_out: dict[str, dict[str, Any] | None] = {}
    for name in attribute_names:
        votes: dict[str, float] = {}
        for weight, _, attrs, _ in parsed:
            value = attrs.get(name)
            if value is not None:
                votes[value] = votes.get(value, 0.0) + weight
        if not votes:
            attributes_out[name] = None
            continue
        winner = min(votes, key=lambda value: (-votes[value], value))
        attributes_out[name] = {
            "value": winner,
            "confidence": (votes[winner] / total_weight) * reliance,
        }

    # ランドマーク: 観測された参考だけの重み付き平均座標
    landmark_names = sorted({name for _, _, _, points in parsed for name in points})
    landmarks_out: dict[str, dict[str, Any] | None] = {}
    for name in landmark_names:
        observed = [
            (weight, point)
            for weight, _, _, points in parsed
            if (point := points.get(name)) is not None
        ]
        observed_weight = sum(weight for weight, _ in observed)
        if observed_weight <= 0.0:
            landmarks_out[name] = None
            continue
        landmarks_out[name] = {
            "x": sum(weight * point[0] for weight, point in observed) / observed_weight,
            "y": sum(weight * point[1] for weight, point in observed) / observed_weight,
            "confidence": (observed_weight / total_weight) * reliance,
        }

    return {
        "reference_count": len(parsed),
        "total_weight": total_weight,
        "reliance": reliance,
        "shape": shape_out,
        "attributes": attributes_out,
        "landmarks": landmarks_out,
    }
