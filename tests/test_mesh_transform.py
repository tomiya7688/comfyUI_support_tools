from __future__ import annotations

import math
import unittest

from comfyui_support_tools.shared.mesh_transform import (
    build_axis_matrix,
    build_coordinate_conversion,
    build_unit_matrix,
    identity_matrix,
    multiply_matrices,
    transform_point,
    transform_points,
    verify_round_trip,
)

_SAMPLE_POINTS = (
    (0.0, 0.0, 0.0),
    (1.0, 2.0, 3.0),
    (-0.5, 0.25, -4.0),
    (10.0, -20.0, 30.5),
)


# {
#   責務: [MeshTransformTests: Mesh の座標系（Y-up / Z-up）と単位（m / cm）変換が正しい行列と往復結果を返すことを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class MeshTransformTests(unittest.TestCase):
    # {
    #   責務: [assertPointAlmostEqual: 2つの頂点が許容誤差内で一致することを確認する]
    #   処理: [
    #     1: 各成分を math.isclose で比較する
    #   ]
    #   引数: [
    #     actual: 実際の頂点
    #     expected: 期待する頂点
    #   ]
    #   戻り値: [None]
    # }
    def assertPointAlmostEqual(self, actual, expected) -> None:
        for a, e in zip(actual, expected, strict=True):
            self.assertTrue(math.isclose(a, e, rel_tol=0.0, abs_tol=1e-9), (actual, expected))

    # {
    #   責務: [test_identity_matrix_keeps_points: 単位行列が頂点を変えないことを確認する]
    #   処理: [
    #     1: 単位行列で各サンプル頂点を変換し元の値と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_identity_matrix_keeps_points(self) -> None:
        for point in _SAMPLE_POINTS:
            self.assertPointAlmostEqual(transform_point(identity_matrix(), point), point)

    # {
    #   責務: [test_y_up_to_z_up_maps_axes: Y-up から Z-up への軸変換が (x, y, z) を (x, -z, y) へ写すことを確認する]
    #   処理: [
    #     1: Y-up から Z-up の行列で (1, 2, 3) を変換し (1, -3, 2) になることを確認する
    #     2: 同じ軸の指定が単位行列になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_y_up_to_z_up_maps_axes(self) -> None:
        matrix = build_axis_matrix("Y", "Z")
        self.assertPointAlmostEqual(transform_point(matrix, (1.0, 2.0, 3.0)), (1.0, -3.0, 2.0))
        self.assertEqual(build_axis_matrix("Z", "Z"), identity_matrix())

    # {
    #   責務: [test_z_up_to_y_up_maps_axes: Z-up から Y-up への軸変換が (x, y, z) を (x, z, -y) へ写すことを確認する]
    #   処理: [
    #     1: Z-up から Y-up の行列で (1, 2, 3) を変換し (1, 3, -2) になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_z_up_to_y_up_maps_axes(self) -> None:
        matrix = build_axis_matrix("Z", "Y")
        self.assertPointAlmostEqual(transform_point(matrix, (1.0, 2.0, 3.0)), (1.0, 3.0, -2.0))

    # {
    #   責務: [test_unit_matrix_converts_meters_and_centimeters: m と cm の換算係数が正しいことを確認する]
    #   処理: [
    #     1: m から cm への換算で (1, 0.5, 0) が (100, 50, 0) になることを確認する
    #     2: cm から m への換算で (100, 50, 0) が (1, 0.5, 0) になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_unit_matrix_converts_meters_and_centimeters(self) -> None:
        to_cm = build_unit_matrix("m", "cm")
        self.assertPointAlmostEqual(transform_point(to_cm, (1.0, 0.5, 0.0)), (100.0, 50.0, 0.0))
        to_m = build_unit_matrix("cm", "m")
        self.assertPointAlmostEqual(transform_point(to_m, (100.0, 50.0, 0.0)), (1.0, 0.5, 0.0))

    # {
    #   責務: [test_coordinate_conversion_round_trip: 座標系と単位を合わせた変換が往復で元に戻ることを確認する]
    #   処理: [
    #     1: Y-up/m から Z-up/cm への変換と逆変換の組を作る
    #     2: 全サンプル頂点で往復が許容誤差内で元に戻ることを確認する
    #     3: Z-up/cm から Y-up/m への組でも往復が元に戻ることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_coordinate_conversion_round_trip(self) -> None:
        forward = build_coordinate_conversion("Y", "Z", "m", "cm")
        backward = build_coordinate_conversion("Z", "Y", "cm", "m")
        self.assertTrue(verify_round_trip(forward, backward, _SAMPLE_POINTS))
        forward_back = build_coordinate_conversion("Z", "Y", "cm", "m")
        backward_back = build_coordinate_conversion("Y", "Z", "m", "cm")
        self.assertTrue(verify_round_trip(forward_back, backward_back, _SAMPLE_POINTS))

    # {
    #   責務: [test_verify_round_trip_detects_mismatch: 往復しない組を verify_round_trip が False にすることを確認する]
    #   処理: [
    #     1: 順変換と同じ行列を逆変換に渡すと往復が一致しないため False になることを確認する
    #   ]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_verify_round_trip_detects_mismatch(self) -> None:
        forward = build_coordinate_conversion("Y", "Z", "m", "cm")
        self.assertFalse(verify_round_trip(forward, forward, _SAMPLE_POINTS))

    # {
    #   責務: [test_transform_points_keeps_order: 複数頂点の変換が入力と同じ順序で結果を返すことを確認する]
    #   処理: [
    #     1: サンプル頂点の列を変換し、個別変換の結果と順序ごと一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_transform_points_keeps_order(self) -> None:
        matrix = build_coordinate_conversion("Y", "Z", "m", "cm")
        results = transform_points(matrix, _SAMPLE_POINTS)
        self.assertEqual(len(results), len(_SAMPLE_POINTS))
        for result, point in zip(results, _SAMPLE_POINTS, strict=True):
            self.assertPointAlmostEqual(result, transform_point(matrix, point))

    # {
    #   責務: [test_multiply_matrices_composes_transforms: 行列積が変換の合成として働くことを確認する]
    #   処理: [
    #     1: 単位換算と軸変換の積が build_coordinate_conversion と一致することを確認する
    #   ]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_multiply_matrices_composes_transforms(self) -> None:
        composed = multiply_matrices(build_unit_matrix("m", "cm"), build_axis_matrix("Y", "Z"))
        expected = build_coordinate_conversion("Y", "Z", "m", "cm")
        for row, expected_row in zip(composed, expected, strict=True):
            for a, e in zip(row, expected_row, strict=True):
                self.assertTrue(math.isclose(a, e, rel_tol=0.0, abs_tol=1e-9))

    # {
    #   責務: [test_invalid_inputs_are_rejected: 不正な軸・単位・行列・頂点を ValueError で拒否することを確認する]
    #   処理: [
    #     1: 未知の軸、未知の単位を拒否することを確認する
    #     2: 4x4でない行列、最終行が不正な行列を拒否することを確認する
    #     3: 頂点の要素数不足、bool、非有限値を拒否することを確認する
    #     4: 許容誤差が負の場合を拒否することを確認する
    #   ]
    #   引数: []
    #   戻り値: [None]
    # }
    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_axis_matrix("X", "Z")
        with self.assertRaises(ValueError):
            build_unit_matrix("mm", "m")
        with self.assertRaises(ValueError):
            transform_point([[1.0, 0.0, 0.0, 0.0]] * 3, (0.0, 0.0, 0.0))
        bad_last_row = [list(row) for row in identity_matrix()]
        bad_last_row[3] = [0.0, 0.0, 0.0, 2.0]
        with self.assertRaises(ValueError):
            transform_point(bad_last_row, (0.0, 0.0, 0.0))
        with self.assertRaises(ValueError):
            transform_point(identity_matrix(), (0.0, 0.0))
        with self.assertRaises(ValueError):
            transform_point(identity_matrix(), (True, 0.0, 0.0))
        with self.assertRaises(ValueError):
            transform_point(identity_matrix(), (math.nan, 0.0, 0.0))
        with self.assertRaises(ValueError):
            verify_round_trip(
                identity_matrix(), identity_matrix(), _SAMPLE_POINTS, abs_tolerance=-1.0
            )


if __name__ == "__main__":
    unittest.main()
