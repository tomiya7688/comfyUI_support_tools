from __future__ import annotations

import unittest

from comfyui_support_tools.shared.dataset_diversity.analysis import (
    DiversityRequest,
    ImageFeature,
    analyze_dataset_diversity,
)


# {
#   責務: [DatasetDiversityAnalysisTests: 重複検出・空入力・決定性・入力検証の純粋ロジックを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class DatasetDiversityAnalysisTests(unittest.TestCase):
    # {
    #   責務: [test_identical_vectors_are_detected_as_duplicate_group: 同一ベクトルの組が重複候補と重複グループになることを確認する]
    #   処理: [
    #     1: 同一ベクトルの2枚と、直交する1枚の特徴量を解析する
    #     2: 同一ベクトルの組が重複候補として1組だけ検出されることを確認する
    #     3: 重複グループが同一ベクトルの2枚だけになることを確認する
    #     4: 代表1枚へ畳んだ枚数が2になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_identical_vectors_are_detected_as_duplicate_group(self) -> None:
        request = DiversityRequest(
            features=(
                ImageFeature("img_b", (1.0, 0.0, 0.0)),
                ImageFeature("img_a", (2.0, 0.0, 0.0)),
                ImageFeature("img_c", (0.0, 1.0, 0.0)),
            )
        )
        report = analyze_dataset_diversity(request)
        self.assertEqual(report.image_count, 3)
        self.assertEqual(len(report.duplicate_pairs), 1)
        pair = report.duplicate_pairs[0]
        self.assertEqual((pair.left_id, pair.right_id), ("img_a", "img_b"))
        self.assertAlmostEqual(pair.similarity, 1.0)
        self.assertEqual(report.duplicate_groups, (("img_a", "img_b"),))
        self.assertEqual(report.unique_count, 2)

    # {
    #   責務: [test_empty_input_returns_zero_report: 空入力で全指標が0の結果を返すことを確認する]
    #   処理: [
    #     1: 特徴量が0件の解析要求を作る
    #     2: 枚数・組・グループ・有効データ数・多様性指標が空の値になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_input_returns_zero_report(self) -> None:
        report = analyze_dataset_diversity(DiversityRequest(features=()))
        self.assertEqual(report.image_count, 0)
        self.assertEqual(report.duplicate_pairs, ())
        self.assertEqual(report.duplicate_groups, ())
        self.assertEqual(report.unique_count, 0)
        self.assertEqual(report.effective_dataset_size, 0.0)
        self.assertEqual(report.diversity_index, 0.0)

    # {
    #   責務: [test_same_input_gives_same_result_regardless_of_order: 同じ入力は何度解析しても、入力順が違っても同じ結果になることを確認する]
    #   処理: [
    #     1: 近似重複を含む4枚の特徴量を作る
    #     2: 同じ要求を2回解析し、結果が一致することを確認する
    #     3: 入力順を逆にした要求を解析し、結果が一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_gives_same_result_regardless_of_order(self) -> None:
        features = (
            ImageFeature("p1", (1.0, 0.0, 0.2)),
            ImageFeature("p2", (1.0, 0.001, 0.2)),
            ImageFeature("p3", (0.0, 1.0, 0.0)),
            ImageFeature("p4", (0.3, 0.3, 1.0)),
        )
        first = analyze_dataset_diversity(DiversityRequest(features=features))
        second = analyze_dataset_diversity(DiversityRequest(features=features))
        reversed_order = analyze_dataset_diversity(
            DiversityRequest(features=tuple(reversed(features)))
        )
        self.assertEqual(first, second)
        self.assertEqual(first, reversed_order)

    # {
    #   責務: [test_orthogonal_vectors_have_full_effective_size: 互いに直交する特徴量の有効データ数が枚数と一致することを確認する]
    #   処理: [
    #     1: 互いに直交する3枚の特徴量を解析する
    #     2: 重複候補が無いことを確認する
    #     3: 有効データ数が3、多様性指標が1になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_orthogonal_vectors_have_full_effective_size(self) -> None:
        report = analyze_dataset_diversity(
            DiversityRequest(
                features=(
                    ImageFeature("x", (1.0, 0.0, 0.0)),
                    ImageFeature("y", (0.0, 1.0, 0.0)),
                    ImageFeature("z", (0.0, 0.0, 1.0)),
                )
            )
        )
        self.assertEqual(report.duplicate_pairs, ())
        self.assertEqual(report.duplicate_groups, ())
        self.assertAlmostEqual(report.effective_dataset_size, 3.0)
        self.assertAlmostEqual(report.diversity_index, 1.0)

    # {
    #   責務: [test_invalid_inputs_are_rejected: 不正な特徴量と閾値を ValueError で拒否することを確認する]
    #   処理: [
    #     1: 0ベクトル、空ベクトル、空の識別子を拒否することを確認する
    #     2: 次元の異なるベクトルと識別子の重複を拒否することを確認する
    #     3: 範囲外の閾値を拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ImageFeature("zero", (0.0, 0.0))
        with self.assertRaises(ValueError):
            ImageFeature("empty", ())
        with self.assertRaises(ValueError):
            ImageFeature("", (1.0,))
        with self.assertRaises(ValueError):
            DiversityRequest(
                features=(
                    ImageFeature("a", (1.0, 0.0)),
                    ImageFeature("b", (1.0, 0.0, 0.0)),
                )
            )
        with self.assertRaises(ValueError):
            DiversityRequest(
                features=(
                    ImageFeature("a", (1.0, 0.0)),
                    ImageFeature("a", (0.0, 1.0)),
                )
            )
        with self.assertRaises(ValueError):
            DiversityRequest(features=(), duplicate_threshold=0.0)
        with self.assertRaises(ValueError):
            DiversityRequest(features=(), duplicate_threshold=1.5)


if __name__ == "__main__":
    unittest.main()
