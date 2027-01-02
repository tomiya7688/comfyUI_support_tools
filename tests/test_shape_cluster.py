"""shape_cluster の決定性・多峰性・代表選択・入力検証を確認するテスト。"""

import unittest

from comfyui_support_tools.shared.shape_cluster import ShapeCluster, cluster_shape_features


# {
#   責務: [
#     TestShapeCluster: cluster_shape_features の振る舞いを検証する
#   ]
#   処理: [
#     1: 決定性を確認する, 2: 離れた群を分けることを確認する, 3: 代表の選び方を確認する,
#     4: 空clusterの除外を確認する, 5: 入力検証を確認する
#   ]
#   フィールド: []
# }
class TestShapeCluster(unittest.TestCase):
    # {
    #   責務: [ _two_groups: 離れた2群の特徴ベクトルを作る ]
    #   処理: [ 1: 原点付近の3点を作る, 2: 遠方の3点を作る, 3: 結合して返す ]
    #   引数: []
    #   戻り値: [ features: 6件の2次元特徴ベクトル列 ]
    # }
    def _two_groups(self):
        near = [[0.0, 0.0], [0.1, 0.0], [0.0, 0.1]]
        far = [[10.0, 10.0], [10.1, 10.0], [10.0, 10.1]]
        return near + far

    # {
    #   責務: [ test_same_seed_gives_same_result: 同じ入力・同じシードなら同じ結果になることを確認する ]
    #   処理: [ 1: 同じ入力とシードで2回実行する, 結果が一致するか比べる ]
    #   引数: [ self: テストケース ]
    #   戻り値: [ なし（assertで判定） ]
    # }
    def test_same_seed_gives_same_result(self):
        features = self._two_groups()
        first = cluster_shape_features(features, k=2, seed=7)
        second = cluster_shape_features(features, k=2, seed=7)
        self.assertEqual(first, second)

    # {
    #   責務: [ test_separates_two_far_groups: 離れた2群が2つのclusterに分かれ、所属項目が全件を分割することを確認する ]
    #   処理: [ 1: 2群の入力で2clusterを作る, 所属項目が0〜5を分割するか確認する ]
    #   引数: [ self: テストケース ]
    #   戻り値: [ なし（assertで判定） ]
    # }
    def test_separates_two_far_groups(self):
        clusters = cluster_shape_features(self._two_groups(), k=2, seed=0)
        self.assertEqual(len(clusters), 2)
        self.assertEqual(clusters[0].member_indices, (0, 1, 2))
        self.assertEqual(clusters[1].member_indices, (3, 4, 5))
        all_members = sorted(i for c in clusters for i in c.member_indices)
        self.assertEqual(all_members, list(range(6)))

    # {
    #   責務: [ test_keeps_multimodal_clusters: 3群ある場合に1つへ潰さず、3つのclusterを保持することを確認する（多峰性） ]
    #   処理: [ 1: 3群の入力でk=3を指定する, 3clusterに各2件が入るか確認する ]
    #   引数: [ self: テストケース ]
    #   戻り値: [ なし（assertで判定） ]
    # }
    def test_keeps_multimodal_clusters(self):
        features = [
            [0.0, 0.0],
            [0.1, 0.1],
            [20.0, 0.0],
            [20.1, 0.1],
            [0.0, 20.0],
            [0.1, 20.1],
        ]
        clusters = cluster_shape_features(features, k=3, seed=3)
        self.assertEqual(len(clusters), 3)
        self.assertEqual(sorted(len(c.member_indices) for c in clusters), [2, 2, 2])

    # {
    #   責務: [ test_representative_is_closest_to_centroid: 代表は重心に最も近い項目であり、所属項目に含まれることを確認する ]
    #   処理: [ 1: 各clusterについて代表が所属項目かつ重心に最も近いか確認する ]
    #   引数: [ self: テストケース ]
    #   戻り値: [ なし（assertで判定） ]
    # }
    def test_representative_is_closest_to_centroid(self):
        features = [[0.0], [1.0], [2.0], [100.0]]
        clusters = cluster_shape_features(features, k=2, seed=0)
        for cluster in clusters:
            self.assertIn(cluster.representative_index, cluster.member_indices)
            distances = {
                i: (features[i][0] - cluster.centroid[0]) ** 2 for i in cluster.member_indices
            }
            self.assertEqual(distances[cluster.representative_index], min(distances.values()))

    # {
    #   責務: [ test_representative_tie_uses_lowest_index: 重心までの距離が同じ項目では、小さいindexを代表にすることを確認する ]
    #   処理: [ 1: 対称な2点でk=1を実行する, 重心が0で代表indexが0か確認する ]
    #   引数: [ self: テストケース ]
    #   戻り値: [ なし（assertで判定） ]
    # }
    def test_representative_tie_uses_lowest_index(self):
        features = [[-1.0], [1.0]]
        clusters = cluster_shape_features(features, k=1, seed=0)
        self.assertEqual(len(clusters), 1)
        self.assertEqual(clusters[0].centroid, (0.0,))
        self.assertEqual(clusters[0].representative_index, 0)

    # {
    #   責務: [ test_k_one_returns_single_cluster: k=1 では全項目が1つのclusterに入ることを確認する ]
    #   処理: [ 1: k=1で実行する, 全項目が1clusterに入るか確認する ]
    #   引数: [ self: テストケース ]
    #   戻り値: [ なし（assertで判定） ]
    # }
    def test_k_one_returns_single_cluster(self):
        clusters = cluster_shape_features(self._two_groups(), k=1, seed=5)
        self.assertEqual(len(clusters), 1)
        self.assertEqual(clusters[0].member_indices, tuple(range(6)))
        self.assertIsInstance(clusters[0], ShapeCluster)
        self.assertEqual(clusters[0].cluster_index, 0)

    # {
    #   責務: [ test_empty_clusters_are_dropped: 全項目が同一の場合、空clusterは除かれ、1clusterだけ返ることを確認する ]
    #   処理: [ 1: 同一点3件をk=2で実行する, 空clusterが除かれるか確認する ]
    #   引数: [ self: テストケース ]
    #   戻り値: [ なし（assertで判定） ]
    # }
    def test_empty_clusters_are_dropped(self):
        features = [[1.0, 1.0], [1.0, 1.0], [1.0, 1.0]]
        clusters = cluster_shape_features(features, k=2, seed=0)
        self.assertEqual(len(clusters), 1)
        self.assertEqual(clusters[0].member_indices, (0, 1, 2))
        self.assertEqual(clusters[0].representative_index, 0)

    # {
    #   責務: [ test_invalid_values_raise_value_error: 空入力・次元不一致・非有限値・k範囲外・max_iterations不正をValueErrorにすることを確認する ]
    #   処理: [ 1: 不正な値ごとにcluster_shape_featuresを呼ぶ, ValueErrorを確認する ]
    #   引数: [ self: テストケース ]
    #   戻り値: [ なし（assertで判定） ]
    # }
    def test_invalid_values_raise_value_error(self):
        with self.assertRaises(ValueError):
            cluster_shape_features([], k=1, seed=0)
        with self.assertRaises(ValueError):
            cluster_shape_features([[1.0], [1.0, 2.0]], k=1, seed=0)
        with self.assertRaises(ValueError):
            cluster_shape_features([[float("nan")]], k=1, seed=0)
        with self.assertRaises(ValueError):
            cluster_shape_features([[1.0], [2.0]], k=3, seed=0)
        with self.assertRaises(ValueError):
            cluster_shape_features([[1.0], [2.0]], k=0, seed=0)
        with self.assertRaises(ValueError):
            cluster_shape_features([[1.0], [2.0]], k=1, seed=0, max_iterations=0)
        with self.assertRaises(ValueError):
            cluster_shape_features([[]], k=1, seed=0)

    # {
    #   責務: [ test_invalid_types_raise_type_error: 型が不正（bool、文字列、非整数のk/seed）ならTypeErrorにすることを確認する ]
    #   処理: [ 1: 不正な型ごとにcluster_shape_featuresを呼ぶ, TypeErrorを確認する ]
    #   引数: [ self: テストケース ]
    #   戻り値: [ なし（assertで判定） ]
    # }
    def test_invalid_types_raise_type_error(self):
        with self.assertRaises(TypeError):
            cluster_shape_features([[True]], k=1, seed=0)
        with self.assertRaises(TypeError):
            cluster_shape_features([["1.0"]], k=1, seed=0)
        with self.assertRaises(TypeError):
            cluster_shape_features([[1.0]], k=True, seed=0)
        with self.assertRaises(TypeError):
            cluster_shape_features([[1.0]], k=1, seed=1.5)


if __name__ == "__main__":
    unittest.main()
