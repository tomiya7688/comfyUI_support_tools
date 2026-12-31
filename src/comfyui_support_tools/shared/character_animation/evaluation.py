"""生成フレームの評価（固定領域の画素ずれ・同一性の部位別ずれ）を行う純粋ロジック。

生成モデルや埋め込みモデルを呼ばない。画素と特徴量は呼び出し側が用意した数値として受け取る。
「見た目が似ている」だけで合格にせず、固定領域の画素ずれと部位別の同一性ずれを両方見て hard reject を決める。
"""

from __future__ import annotations

import math
import numbers
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

# 既定の閾値。平均画素差は 0〜1（0が完全一致）、同一性の距離は 0〜2 のコサイン距離。
DEFAULT_PIXEL_DRIFT_LIMIT = 0.02
DEFAULT_IDENTITY_DISTANCE_LIMIT = 0.15
MAX_CHANNEL_VALUE = 255


# {
#   責務: [FrameEvaluation: 1フレームの評価結果（画素ずれ・部位ずれ・hard reject・理由）を保持する]
#   フィールド: [
#     pixel_drift: 固定領域の平均画素ずれ（0〜1）
#     identity_distances: 部位名から同一性のコサイン距離への辞書
#     drifted_parts: 閾値を超えた部位名の tuple（昇順）
#     hard_reject: 画素ずれか同一性ずれのどちらかが閾値を超えたら True
#     score: 比較用のスコア（小さいほど良い。画素ずれと同一性距離の平均の和）
#     reasons: hard reject の理由文の tuple
#   ]
# }
@dataclass(frozen=True)
class FrameEvaluation:
    pixel_drift: float
    identity_distances: dict[str, float]
    drifted_parts: tuple[str, ...]
    hard_reject: bool
    score: float
    reasons: tuple[str, ...]


# {
#   責務: [fixed_region_pixel_drift: 固定領域（マスク内）の平均画素ずれを 0〜1 で返す]
#   処理: [
#     1: 参照画素・出力画素・マスクの長さが一致するか確認する
#     2: 画素値が 0〜255 の整数か、マスクが bool か確認する
#     3: マスクが真の位置の画素差（絶対値）を集め、255 で割って平均する
#   ]
#   引数: [
#     reference: 正準画像の画素値（平坦な int 列）
#     output: 生成フレームの画素値（reference と同じ長さ）
#     fixed_mask: 変更を許さない位置のマスク（reference と同じ長さの bool 列）
#   ]
#   戻り値: [平均画素ずれ（0〜1）。マスクが全て False の場合は 0.0]
#   エラー: [ValueError: 長さ不一致、画素値やマスクの型が不正な場合]
# }
def fixed_region_pixel_drift(
    reference: Sequence[int], output: Sequence[int], fixed_mask: Sequence[bool]
) -> float:
    if not len(reference) == len(output) == len(fixed_mask):
        raise ValueError("参照画素・出力画素・マスクの長さが一致しません")
    total = 0
    count = 0
    for ref_value, out_value, fixed in zip(reference, output, fixed_mask, strict=True):
        if not isinstance(fixed, bool):
            raise ValueError("マスクは bool で指定してください")
        for value in (ref_value, out_value):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= MAX_CHANNEL_VALUE
            ):
                raise ValueError("画素値は 0〜255 の整数で指定してください")
        if fixed:
            total += abs(ref_value - out_value)
            count += 1
    if count == 0:
        return 0.0
    return total / (count * MAX_CHANNEL_VALUE)


# {
#   責務: [cosine_distance: 2つの特徴ベクトルのコサイン距離（1 - 類似度）を返す]
#   処理: [
#     1: 長さが一致し、空でないか確認する
#     2: 各要素が有限な数値か確認する
#     3: ノルムが 0 でないか確認する
#     4: 内積とノルムからコサイン距離を求める
#   ]
#   引数: [
#     a: 特徴ベクトル（参照側）
#     b: 特徴ベクトル（フレーム側）
#   ]
#   戻り値: [コサイン距離（0 が同一方向、2 が反対方向）]
#   エラー: [ValueError: 長さ不一致、空、非数値、非有限値、ゼロベクトルの場合]
# }
def cosine_distance(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not a:
        raise ValueError("特徴ベクトルの長さが一致しないか、空です")
    # 非数値（文字列・None など）は math.isfinite が TypeError を投げるため、先に ValueError にする
    if any(not isinstance(v, numbers.Real) for v in list(a) + list(b)):
        raise ValueError("特徴ベクトルは数値で指定してください")
    if any(not math.isfinite(v) for v in list(a) + list(b)):
        raise ValueError("特徴ベクトルは有限な数値で指定してください")
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        raise ValueError("ゼロベクトルの特徴量は比較できません")
    similarity = max(-1.0, min(1.0, dot / (norm_a * norm_b)))
    return 1.0 - similarity


# {
#   責務: [identity_distances_by_part: 部位ごと（顔・髪・服など）の同一性コサイン距離を返す]
#   処理: [
#     1: 参照とフレームの部位名が一致するか確認する
#     2: 部位名の昇順に cosine_distance を求める
#   ]
#   引数: [
#     reference_features: 部位名から参照特徴ベクトルへの辞書
#     frame_features: 部位名からフレームの特徴ベクトルへの辞書
#   ]
#   戻り値: [部位名から距離への辞書（部位名の昇順）]
#   エラー: [ValueError: 部位名の集合が一致しない、または特徴量が不正な場合]
# }
def identity_distances_by_part(
    reference_features: Mapping[str, Sequence[float]],
    frame_features: Mapping[str, Sequence[float]],
) -> dict[str, float]:
    if set(reference_features) != set(frame_features):
        raise ValueError("参照とフレームの部位名が一致しません")
    return {
        part: cosine_distance(reference_features[part], frame_features[part])
        for part in sorted(reference_features)
    }


# {
#   責務: [evaluate_frame: 固定領域の画素ずれと部位別同一性ずれから、フレームの hard reject を決める]
#   処理: [
#     1: 固定領域の平均画素ずれを求める
#     2: 部位別の同一性距離を求める
#     3: 画素ずれが閾値を超えたら理由を追加する
#     4: 閾値を超えた部位を集める
#     5: 比較用スコアを平均の和として求め、FrameEvaluation を作る
#   ]
#   引数: [
#     reference: 正準画像の画素値（平坦な int 列）
#     output: 生成フレームの画素値
#     fixed_mask: 変更を許さない位置のマスク
#     reference_features: 部位名から参照特徴ベクトルへの辞書
#     frame_features: 部位名からフレームの特徴ベクトルへの辞書
#     pixel_limit: 平均画素ずれの上限
#     identity_limit: 部位ごとのコサイン距離の上限
#   ]
#   戻り値: [FrameEvaluation]
#   エラー: [ValueError: 入力が不正な場合（各関数の仕様に従う）]
# }
def evaluate_frame(
    reference: Sequence[int],
    output: Sequence[int],
    fixed_mask: Sequence[bool],
    reference_features: Mapping[str, Sequence[float]],
    frame_features: Mapping[str, Sequence[float]],
    pixel_limit: float = DEFAULT_PIXEL_DRIFT_LIMIT,
    identity_limit: float = DEFAULT_IDENTITY_DISTANCE_LIMIT,
) -> FrameEvaluation:
    pixel_drift = fixed_region_pixel_drift(reference, output, fixed_mask)
    distances = identity_distances_by_part(reference_features, frame_features)
    reasons: list[str] = []
    if pixel_drift > pixel_limit:
        reasons.append(f"固定領域の画素ずれ {pixel_drift:.4f} が上限 {pixel_limit} を超えました")
    drifted = tuple(part for part, distance in distances.items() if distance > identity_limit)
    for part in drifted:
        reasons.append(
            f"部位 {part} の同一性ずれ {distances[part]:.4f} が上限 {identity_limit} を超えました"
        )
    mean_distance = sum(distances.values()) / len(distances) if distances else 0.0
    return FrameEvaluation(
        pixel_drift=pixel_drift,
        identity_distances=distances,
        drifted_parts=drifted,
        hard_reject=bool(reasons),
        score=pixel_drift + mean_distance,
        reasons=tuple(reasons),
    )
