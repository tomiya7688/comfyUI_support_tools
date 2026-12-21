"""画像特徴量（外部から与える数値ベクトル）から重複候補と多様性指標を決定的に求める純粋ロジック。

画像の読み込み、モデル推論、GUI、I/O は行わない。
有効データ数は、単位ベクトル同士の余弦類似度を要素とする半正定値の類似度行列 K から、
2次Rényi型の有効個数 n^2 / sum(K_ij^2) として求める（固有値分解を使わない簡易推定）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# 重複候補とみなす余弦類似度の既定の下限。
DEFAULT_DUPLICATE_THRESHOLD = 0.98


# {
#   責務: [ImageFeature: 1枚の画像の識別子と特徴量ベクトルを保持し、値の妥当性を検証する]
#   フィールド: [
#     image_id: 画像の識別子（同一解析内で一意）
#     vector: 特徴量ベクトル（有限の実数の列、ノルムは0より大きい）
#   ]
#   処理: [
#     1: image_idが空でない文字列か検証する
#     2: vectorを tuple[float, ...] へ正規化し、空でなく有限な値か検証する
#     3: ノルムが0でないか検証する
#   ]
#   エラー: [ValueError: 識別子・ベクトルが不正な場合]
# }
@dataclass(frozen=True)
class ImageFeature:
    image_id: str
    vector: tuple[float, ...]

    # {
    #   責務: [__post_init__: 生成直後に識別子とベクトルを検証し、ベクトルを不変なtupleへ揃える]
    #   処理: [
    #     1: image_idが空でない文字列か検証する
    #     2: vectorを有限な実数のtupleへ変換する
    #     3: ベクトルが空でなくノルムが0より大きいか検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 識別子・ベクトルが不正な場合]
    # }
    def __post_init__(self) -> None:
        # 空の識別子は重複判定と出力の並びを曖昧にするため許可しない
        if not isinstance(self.image_id, str) or not self.image_id:
            raise ValueError("image_id は空でない文字列である必要があります")
        values = tuple(float(value) for value in self.vector)
        if not values:
            raise ValueError(f"{self.image_id}: 特徴量ベクトルが空です")
        if not all(math.isfinite(value) for value in values):
            raise ValueError(f"{self.image_id}: 特徴量ベクトルに有限でない値があります")
        # 0ベクトルは余弦類似度が定義できないため拒否する
        if all(value == 0.0 for value in values):
            raise ValueError(f"{self.image_id}: ノルムが0の特徴量ベクトルは扱えません")
        object.__setattr__(self, "vector", values)


# {
#   責務: [DiversityRequest: 解析対象の特徴量群と重複候補の閾値を保持し、範囲を検証する]
#   フィールド: [
#     features: 解析対象の画像特徴量の列
#     duplicate_threshold: 重複候補とみなす余弦類似度の下限（0より大きく1以下）
#   ]
#   処理: [
#     1: featuresがImageFeatureのみで、識別子が一意か検証する
#     2: 全ベクトルの次元が一致するか検証する
#     3: duplicate_thresholdが範囲内か検証する
#   ]
#   エラー: [ValueError: 特徴量の型・次元・識別子の重複、または閾値が範囲外の場合]
# }
@dataclass(frozen=True)
class DiversityRequest:
    features: tuple[ImageFeature, ...]
    duplicate_threshold: float = DEFAULT_DUPLICATE_THRESHOLD

    # {
    #   責務: [__post_init__: 生成直後に解析入力の整合性を検証する]
    #   処理: [
    #     1: featuresをtupleへ揃え、各要素がImageFeatureか検証する
    #     2: image_idが一意か検証する
    #     3: 全ベクトルの次元が一致するか検証する
    #     4: duplicate_thresholdが0より大きく1以下の有限値か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 入力の整合性が取れない場合]
    # }
    def __post_init__(self) -> None:
        features = tuple(self.features)
        if not all(isinstance(feature, ImageFeature) for feature in features):
            raise ValueError("features は ImageFeature の列である必要があります")
        ids = [feature.image_id for feature in features]
        if len(set(ids)) != len(ids):
            raise ValueError("image_id が重複しています")
        dimensions = {len(feature.vector) for feature in features}
        if len(dimensions) > 1:
            raise ValueError("特徴量ベクトルの次元が一致していません")
        threshold = self.duplicate_threshold
        if not math.isfinite(threshold) or not 0.0 < threshold <= 1.0:
            raise ValueError("duplicate_threshold は 0 より大きく 1 以下である必要があります")
        object.__setattr__(self, "features", features)


# {
#   責務: [DuplicatePair: 重複候補として検出された2枚の組と類似度を保持する]
#   フィールド: [
#     left_id: 組の小さい方の画像識別子（識別子の昇順）
#     right_id: 組の大きい方の画像識別子
#     similarity: 余弦類似度
#   ]
# }
@dataclass(frozen=True)
class DuplicatePair:
    left_id: str
    right_id: str
    similarity: float


# {
#   責務: [DiversityReport: 解析結果（重複候補・グループ・有効データ数・多様性指標）を保持する]
#   フィールド: [
#     image_count: 解析した画像枚数
#     duplicate_pairs: 閾値以上の重複候補の組（識別子の昇順）
#     duplicate_groups: 推移的に結ばれた重複グループ（2枚以上、各グループ内も識別子の昇順）
#     unique_count: 各重複グループを代表1枚へ畳んだ後の枚数
#     effective_dataset_size: 有効データ数の推定値（1以上 image_count 以下、空入力は0.0）
#     diversity_index: 有効データ数を枚数で割った多様性指標（0より大きく1以下、空入力は0.0）
#   ]
# }
@dataclass(frozen=True)
class DiversityReport:
    image_count: int
    duplicate_pairs: tuple[DuplicatePair, ...]
    duplicate_groups: tuple[tuple[str, ...], ...]
    unique_count: int
    effective_dataset_size: float
    diversity_index: float


# {
#   責務: [analyze_dataset_diversity: 特徴量群から重複候補・グループ・有効データ数を決定的に求める]
#   処理: [
#     1: 入力を image_id の昇順へ並べ替え、入力順に依存しないようにする
#     2: 全組の余弦類似度を計算し、類似度行列を作る
#     3: 閾値以上の組を重複候補として抽出する
#     4: 重複候補を推移的に結び、重複グループを作る
#     5: 類似度行列の二乗和から有効データ数と多様性指標を求める
#     6: 結果を不変の DiversityReport として返す
#   ]
#   引数: [
#     request: 解析対象の特徴量群と重複候補の閾値
#   ]
#   戻り値: [
#     report: 重複候補、グループ、有効データ数、多様性指標を含む解析結果
#   ]
#   エラー: [ValueError: request が不正な場合（DiversityRequest の検証で発生）]
# }
def analyze_dataset_diversity(request: DiversityRequest) -> DiversityReport:
    # image_id の昇順に並べ、同じ集合なら入力順に関係なく同じ結果にする
    features = tuple(sorted(request.features, key=lambda feature: feature.image_id))
    count = len(features)
    if count == 0:
        return DiversityReport(
            image_count=0,
            duplicate_pairs=(),
            duplicate_groups=(),
            unique_count=0,
            effective_dataset_size=0.0,
            diversity_index=0.0,
        )

    unit_vectors = [_normalize(feature.vector) for feature in features]
    similarity = _build_similarity_matrix(unit_vectors)
    pairs = _find_duplicate_pairs(features, similarity, request.duplicate_threshold)
    groups = _group_duplicates(tuple(feature.image_id for feature in features), pairs)
    # 各グループは代表1枚を残して畳むため、グループの余剰枚数を差し引く
    redundant = sum(len(group) - 1 for group in groups)
    effective = _effective_size(similarity)
    return DiversityReport(
        image_count=count,
        duplicate_pairs=pairs,
        duplicate_groups=groups,
        unique_count=count - redundant,
        effective_dataset_size=effective,
        diversity_index=effective / count,
    )


# {
#   責務: [_normalize: ベクトルを単位ベクトルへ正規化する]
#   処理: [
#     1: ベクトルのユークリッドノルムを求める
#     2: 各成分をノルムで割る
#   ]
#   引数: [
#     vector: 0ベクトルでない特徴量ベクトル
#   ]
#   戻り値: [
#     unit: ノルムが1の単位ベクトル
#   ]
# }
def _normalize(vector: tuple[float, ...]) -> tuple[float, ...]:
    norm = math.sqrt(sum(value * value for value in vector))
    return tuple(value / norm for value in vector)


# {
#   責務: [_build_similarity_matrix: 単位ベクトル同士の余弦類似度行列を作る]
#   処理: [
#     1: 対角成分を1とする
#     2: 上三角の各組について内積を求め、対称に写す
#   ]
#   引数: [
#     unit_vectors: 単位ベクトルの列（画像の並び順）
#   ]
#   戻り値: [
#     matrix: n x n の余弦類似度行列
#   ]
# }
def _build_similarity_matrix(unit_vectors: list[tuple[float, ...]]) -> list[list[float]]:
    count = len(unit_vectors)
    matrix = [[0.0] * count for _ in range(count)]
    for i in range(count):
        matrix[i][i] = 1.0
        for j in range(i + 1, count):
            # 単位ベクトルの内積が余弦類似度になる
            value = math.fsum(a * b for a, b in zip(unit_vectors[i], unit_vectors[j], strict=True))
            matrix[i][j] = value
            matrix[j][i] = value
    return matrix


# {
#   責務: [_find_duplicate_pairs: 閾値以上の余弦類似度を持つ画像の組を抽出する]
#   処理: [
#     1: 識別子の昇順に並んだ上三角の組を順に走査する
#     2: 類似度が閾値以上の組を DuplicatePair にする
#   ]
#   引数: [
#     features: 識別子の昇順に並んだ画像特徴量の列
#     similarity: 余弦類似度行列
#     threshold: 重複候補とみなす類似度の下限
#   ]
#   戻り値: [
#     pairs: 重複候補の組（left_id / right_id は昇順、組は走査順）
#   ]
# }
def _find_duplicate_pairs(
    features: tuple[ImageFeature, ...],
    similarity: list[list[float]],
    threshold: float,
) -> tuple[DuplicatePair, ...]:
    pairs: list[DuplicatePair] = []
    count = len(features)
    for i in range(count):
        for j in range(i + 1, count):
            if similarity[i][j] >= threshold:
                pairs.append(
                    DuplicatePair(
                        left_id=features[i].image_id,
                        right_id=features[j].image_id,
                        similarity=similarity[i][j],
                    )
                )
    return tuple(pairs)


# {
#   責務: [_group_duplicates: 重複候補の組を推移的に結び、2枚以上のグループを作る]
#   処理: [
#     1: 各画像を単独のグループとして初期化する（Union-Find）
#     2: 各重複候補の組の両端を結合する
#     3: 2枚以上のグループを、識別子の昇順で並べて返す
#   ]
#   引数: [
#     image_ids: 識別子の昇順に並んだ全画像の識別子
#     pairs: 重複候補の組
#   ]
#   戻り値: [
#     groups: 2枚以上の重複グループ（各グループは識別子の昇順、グループは先頭識別子の昇順）
#   ]
# }
def _group_duplicates(
    image_ids: tuple[str, ...],
    pairs: tuple[DuplicatePair, ...],
) -> tuple[tuple[str, ...], ...]:
    parent = {image_id: image_id for image_id in image_ids}

    for pair in pairs:
        root_left = _find_root(parent, pair.left_id)
        root_right = _find_root(parent, pair.right_id)
        if root_left != root_right:
            # 識別子の小さい方を代表にして、結果の並びを決定的にする
            if root_left < root_right:
                parent[root_right] = root_left
            else:
                parent[root_left] = root_right

    members: dict[str, list[str]] = {}
    for image_id in image_ids:
        members.setdefault(_find_root(parent, image_id), []).append(image_id)
    groups = [tuple(sorted(ids)) for ids in members.values() if len(ids) >= 2]
    return tuple(sorted(groups, key=lambda group: group[0]))


# {
#   責務: [_find_root: Union-Findの木をたどり、要素の代表を求める]
#   処理: [
#     1: 親を順にたどって根の要素を求める
#     2: 途中の要素の親を祖父へ付け替えて経路を縮約する
#   ]
#   引数: [
#     parent: 要素から親要素への対応
#     node: 代表を求める要素の識別子
#   ]
#   戻り値: [
#     root: 要素が属する集合の代表の識別子
#   ]
# }
def _find_root(parent: dict[str, str], node: str) -> str:
    # 根に達するまで親をたどり、経路を縮約しながら代表を求める
    while parent[node] != node:
        parent[node] = parent[parent[node]]
        node = parent[node]
    return node


# {
#   責務: [_effective_size: 類似度行列から有効データ数を求める]
#   処理: [
#     1: 類似度行列の全成分の二乗和を求める
#     2: n^2 を二乗和で割って有効データ数とする
#   ]
#   引数: [
#     similarity: n x n の余弦類似度行列（半正定値）
#   ]
#   戻り値: [
#     effective: 1 以上 n 以下の有効データ数の推定値
#   ]
# }
def _effective_size(similarity: list[list[float]]) -> float:
    count = len(similarity)
    # 正規化した行列 K/n の固有値の二乗和は sum(K_ij^2) / n^2 に等しい
    square_sum = math.fsum(value * value for row in similarity for value in row)
    return (count * count) / square_sum
