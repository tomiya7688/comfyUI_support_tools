"""数値の形状特徴ベクトルを、シード指定で決定的にクラスタリングする純粋関数を提供するモジュール。

画像読み込み・ファイル入出力・モデル・外部コマンドは使わない（第1段階）。
単一clusterへ潰さず、多峰性を保持した複数clusterを返す。
"""

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass


# {
#   責務: [
#     ShapeCluster: 1つの形状clusterの所属項目・重心・代表項目を保持する
#   ]
#   フィールド: [
#     cluster_index: clusterの番号（0始まり。最小の所属項目indexの昇順で振られる）,
#     member_indices: 所属項目のindex（昇順）,
#     centroid: clusterの重心ベクトル,
#     representative_index: 重心に最も近い所属項目のindex（同距離なら小さいindex）
#   ]
#   補足: [ 生成後に変更しない（frozen）。代表項目は必ずmember_indicesに含まれる ]
# }
@dataclass(frozen=True)
class ShapeCluster:
    cluster_index: int
    member_indices: tuple[int, ...]
    centroid: tuple[float, ...]
    representative_index: int


# {
#   責務: [
#     _to_vectors: 入力の特徴ベクトル列を検証し、float tupleの列へ変換する
#   ]
#   処理: [
#     1: 空でないsequenceか確認する, 2: 各要素が数値（bool除く）か確認する,
#     3: 有限値か確認する, 4: 全ベクトルの次元が同じか確認する, 5: float tupleの列を返す
#   ]
#   引数: [
#     features: 形状特徴ベクトルの列
#   ]
#   戻り値: [
#     vectors: 検証済みのfloat tupleの列
#   ]
#   エラー: [
#     TypeError: 数値以外の要素がある場合,
#     ValueError: 空、次元不一致、0次元、NaN/無限大を含む場合
#   ]
# }
def _to_vectors(features: Sequence[Sequence[float]]) -> list[tuple[float, ...]]:
    if len(features) == 0:
        raise ValueError("features は1件以上必要です")
    vectors: list[tuple[float, ...]] = []
    for row in features:
        values: list[float] = []
        for value in row:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError("特徴量は int または float で指定してください")
            if not math.isfinite(value):
                raise ValueError("特徴量に NaN や無限大は使えません")
            values.append(float(value))
        vectors.append(tuple(values))
    dimension = len(vectors[0])
    if dimension == 0:
        raise ValueError("特徴ベクトルは1次元以上必要です")
    if any(len(vector) != dimension for vector in vectors):
        raise ValueError("全ての特徴ベクトルの次元を揃えてください")
    return vectors


# {
#   責務: [
#     _squared_distance: 2つのベクトルの二乗ユークリッド距離を計算する
#   ]
#   処理: [
#     1: 各次元の差の二乗を足し合わせる, 2: 合計を返す
#   ]
#   引数: [
#     left: 比較元ベクトル, right: 比較先ベクトル（同じ次元）
#   ]
#   戻り値: [
#     distance: 二乗ユークリッド距離
#   ]
# }
def _squared_distance(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    return sum((a - b) * (a - b) for a, b in zip(left, right, strict=True))


# {
#   責務: [
#     _initial_centroid_indices: シードから決定的に初期重心の項目indexを選ぶ（k-means++風）
#   ]
#   処理: [
#     1: seedで乱数生成器を作り最初の項目を選ぶ, 2: 既存重心からの二乗距離に比例して次を選ぶ,
#     3: 全項目が既存重心と一致する場合は未選択の最小indexを選ぶ, 4: k個になるまで繰り返す
#   ]
#   引数: [
#     vectors: 検証済みの特徴ベクトル列, k: clusterの数（1以上、項目数以下）, seed: 乱数シード
#   ]
#   戻り値: [
#     indices: 初期重心に使う項目indexの列（k個、重複なし）
#   ]
# }
def _initial_centroid_indices(vectors: list[tuple[float, ...]], k: int, seed: int) -> list[int]:
    rng = random.Random(seed)
    chosen = [rng.randrange(len(vectors))]
    # 各項目から最も近い選択済み重心までの二乗距離
    nearest = [_squared_distance(vector, vectors[chosen[0]]) for vector in vectors]
    while len(chosen) < k:
        total = sum(nearest)
        if total <= 0.0:
            # 全項目が選択済み重心と一致するため、未選択の最小indexを使う
            next_index = next(i for i in range(len(vectors)) if i not in chosen)
        else:
            target = rng.random() * total
            cumulative = 0.0
            next_index = -1
            for i, distance in enumerate(nearest):
                if distance <= 0.0:
                    # 選択済みまたは重心と一致する項目は候補にしない
                    continue
                cumulative += distance
                next_index = i
                if cumulative >= target:
                    break
        chosen.append(next_index)
        for i, vector in enumerate(vectors):
            distance = _squared_distance(vector, vectors[next_index])
            if distance < nearest[i]:
                nearest[i] = distance
    return chosen


# {
#   責務: [
#     _assign: 各項目を最も近い重心のclusterへ割り当てる
#   ]
#   処理: [
#     1: 項目ごとに全重心との距離を比べる, 2: 同距離なら小さい重心indexを選ぶ, 3: 割当ての列を返す
#   ]
#   引数: [
#     vectors: 特徴ベクトル列, centroids: 現在の重心の列
#   ]
#   戻り値: [
#     assignments: 各項目の重心index列
#   ]
# }
def _assign(vectors: list[tuple[float, ...]], centroids: list[tuple[float, ...]]) -> list[int]:
    assignments: list[int] = []
    for vector in vectors:
        best_index = 0
        best_distance = _squared_distance(vector, centroids[0])
        for centroid_index in range(1, len(centroids)):
            distance = _squared_distance(vector, centroids[centroid_index])
            if distance < best_distance:
                best_index = centroid_index
                best_distance = distance
        assignments.append(best_index)
    return assignments


# {
#   責務: [
#     _update_centroids: 割当てに基づいて各clusterの重心を再計算する
#   ]
#   処理: [
#     1: clusterごとに所属項目の平均を取る, 2: 所属項目が無いclusterは直前の重心を保つ
#   ]
#   引数: [
#     vectors: 特徴ベクトル列, assignments: 各項目の重心index列, centroids: 直前の重心の列
#   ]
#   戻り値: [
#     centroids: 更新後の重心の列
#   ]
# }
def _update_centroids(
    vectors: list[tuple[float, ...]],
    assignments: list[int],
    centroids: list[tuple[float, ...]],
) -> list[tuple[float, ...]]:
    dimension = len(vectors[0])
    sums = [[0.0] * dimension for _ in centroids]
    counts = [0] * len(centroids)
    for vector, centroid_index in zip(vectors, assignments, strict=True):
        counts[centroid_index] += 1
        for d in range(dimension):
            sums[centroid_index][d] += vector[d]
    updated: list[tuple[float, ...]] = []
    for centroid_index, centroid in enumerate(centroids):
        if counts[centroid_index] == 0:
            updated.append(centroid)
        else:
            count = counts[centroid_index]
            updated.append(tuple(value / count for value in sums[centroid_index]))
    return updated


# {
#   責務: [
#     cluster_shape_features: 形状特徴ベクトルをシード指定で決定的にクラスタリングし、clusterごとの代表項目を返す
#   ]
#   処理: [
#     1: 入力ベクトルを検証する, 2: シードから初期重心を選ぶ,
#     3: 割当てと重心更新を重心が動かなくなるか最大回数まで繰り返す, 4: 最終割当てを作る,
#     5: 所属項目が空のclusterを除き、最小の所属項目indexの昇順で番号を振る,
#     6: 各clusterで重心に最も近い項目（同距離なら小さいindex）を代表にする
#   ]
#   引数: [
#     features: 形状特徴ベクトルの列（全て同じ次元の有限な数値）,
#     k: clusterの数（1以上、項目数以下）,
#     seed: 乱数シード（同じ入力・同じシードなら同じ結果）,
#     max_iterations: 割当て・重心更新の最大回数（1以上）
#   ]
#   戻り値: [
#     clusters: ShapeClusterの列。所属項目が空のclusterは含まない。単一clusterへ強制的に統合しない
#   ]
#   副作用: [ なし ]
#   エラー: [
#     TypeError: 特徴量や引数の型が不正な場合（bool除く）,
#     ValueError: 特徴量が空・次元不一致・非有限、kが範囲外、max_iterationsが1未満の場合
#   ]
#   補足: [
#     空clusterは結果から除かれるため、返るclusterの数はk以下になることがある。
#     代表項目を1つに決めるのではなく、各clusterの代表を返すことで #77/#81 が複数hypothesisを作れる。
#   ]
# }
def cluster_shape_features(
    features: Sequence[Sequence[float]],
    k: int,
    seed: int,
    max_iterations: int = 100,
) -> list[ShapeCluster]:
    if isinstance(k, bool) or not isinstance(k, int):
        raise TypeError("k は int で指定してください")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seed は int で指定してください")
    if isinstance(max_iterations, bool) or not isinstance(max_iterations, int):
        raise TypeError("max_iterations は int で指定してください")
    vectors = _to_vectors(features)
    if k < 1 or k > len(vectors):
        raise ValueError("k は 1 以上、項目数以下で指定してください")
    if max_iterations < 1:
        raise ValueError("max_iterations は 1 以上で指定してください")

    centroids = [vectors[i] for i in _initial_centroid_indices(vectors, k, seed)]
    for _ in range(max_iterations):
        assignments = _assign(vectors, centroids)
        updated = _update_centroids(vectors, assignments, centroids)
        if updated == centroids:
            break
        centroids = updated
    # 最終的な重心に対する割当てを使う
    assignments = _assign(vectors, centroids)

    members_by_centroid: dict[int, list[int]] = {}
    for item_index, centroid_index in enumerate(assignments):
        members_by_centroid.setdefault(centroid_index, []).append(item_index)
    # 所属項目が空のclusterは除き、最小の所属項目indexの昇順で並べる
    groups = sorted(members_by_centroid.values(), key=lambda members: members[0])

    clusters: list[ShapeCluster] = []
    for cluster_index, members in enumerate(groups):
        centroid = centroids[assignments[members[0]]]
        representative_index = members[0]
        best_distance = _squared_distance(vectors[members[0]], centroid)
        for item_index in members[1:]:
            distance = _squared_distance(vectors[item_index], centroid)
            if distance < best_distance:
                representative_index = item_index
                best_distance = distance
        clusters.append(
            ShapeCluster(
                cluster_index=cluster_index,
                member_indices=tuple(members),
                centroid=centroid,
                representative_index=representative_index,
            )
        )
    return clusters
