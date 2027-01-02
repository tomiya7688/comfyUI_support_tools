"""Mesh 座標系（Y-up / Z-up）と単位（m / cm）の変換を行う純粋ロジック。

4x4 のアフィン行列（行優先のタプル）だけで変換を表し、頂点は (x, y, z) の数値タプルとして扱う。
ファイル入出力、GLB の読み書き、モデル、ComfyUI、GUI には依存しない。
変換の往復（順変換して逆変換すると元に戻る）は verify_round_trip で確認できる。
"""

from __future__ import annotations

import math
from collections.abc import Sequence

Matrix4 = tuple[tuple[float, float, float, float], ...]
Point3 = tuple[float, float, float]

_UP_AXES = ("Y", "Z")
_UNIT_METERS_PER_UNIT = {"m": 1.0, "cm": 0.01}
_IDENTITY_ROWS = (
    (1.0, 0.0, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0, 0.0),
    (0.0, 0.0, 0.0, 1.0),
)


# {
#   責務: [identity_matrix: 単位行列（変換なし）を返す]
#   処理: [
#     1: 4x4 の単位行列を組み立てる
#   ]
#   引数: []
#   戻り値: [Matrix4: 4x4 の単位行列]
# }
def identity_matrix() -> Matrix4:
    return _IDENTITY_ROWS


# {
#   責務: [multiply_matrices: 2つの4x4行列を積 left @ right として計算する]
#   処理: [
#     1: 両方が4x4の数値行列か検証する
#     2: 行列積を行優先で計算する
#   ]
#   引数: [
#     left: 左側の4x4行列（後から適用される変換）
#     right: 右側の4x4行列（先に適用される変換）
#   ]
#   戻り値: [Matrix4: 積の4x4行列]
#   エラー: [ValueError: 4x4の数値行列でない場合]
# }
def multiply_matrices(left: Sequence[Sequence[float]], right: Sequence[Sequence[float]]) -> Matrix4:
    left_rows = _validate_matrix(left, "left")
    right_rows = _validate_matrix(right, "right")
    result = []
    for row in left_rows:
        result_row = []
        for column_index in range(4):
            value = sum(row[k] * right_rows[k][column_index] for k in range(4))
            result_row.append(float(value))
        result.append(tuple(result_row))
    return tuple(result)


# {
#   責務: [build_axis_matrix: 上方向軸（Y-up / Z-up）を別の上方向軸へ変換する回転行列を作る]
#   処理: [
#     1: source_up と target_up が "Y" か "Z" か検証する
#     2: 同じ軸なら単位行列を返す
#     3: Y-up から Z-up は (x, y, z) を (x, -z, y) へ、Z-up から Y-up は (x, y, z) を (x, z, -y) へ写す行列を返す
#   ]
#   引数: [
#     source_up: 変換元の上方向軸（"Y" または "Z"）
#     target_up: 変換先の上方向軸（"Y" または "Z"）
#   ]
#   戻り値: [Matrix4: 軸変換の4x4行列]
#   エラー: [ValueError: 上方向軸が "Y" / "Z" 以外の場合]
# }
def build_axis_matrix(source_up: str, target_up: str) -> Matrix4:
    _validate_up_axis(source_up, "source_up")
    _validate_up_axis(target_up, "target_up")
    if source_up == target_up:
        return identity_matrix()
    if source_up == "Y":
        # (x, y, z) -> (x, -z, y)
        return (
            (1.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, -1.0, 0.0),
            (0.0, 1.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        )
    # Z-up -> Y-up: (x, y, z) -> (x, z, -y)
    return (
        (1.0, 0.0, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, -1.0, 0.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


# {
#   責務: [build_unit_matrix: 単位（m / cm）を別の単位へ換算する一様スケール行列を作る]
#   処理: [
#     1: source_unit と target_unit が "m" か "cm" か検証する
#     2: 換算係数（変換元1単位のメートル数 ÷ 変換先1単位のメートル数）を求める
#     3: 係数を対角成分とする4x4行列を返す
#   ]
#   引数: [
#     source_unit: 変換元の単位（"m" または "cm"）
#     target_unit: 変換先の単位（"m" または "cm"）
#   ]
#   戻り値: [Matrix4: 単位換算の4x4行列]
#   エラー: [ValueError: 単位が "m" / "cm" 以外の場合]
# }
def build_unit_matrix(source_unit: str, target_unit: str) -> Matrix4:
    _validate_unit(source_unit, "source_unit")
    _validate_unit(target_unit, "target_unit")
    factor = _UNIT_METERS_PER_UNIT[source_unit] / _UNIT_METERS_PER_UNIT[target_unit]
    return (
        (factor, 0.0, 0.0, 0.0),
        (0.0, factor, 0.0, 0.0),
        (0.0, 0.0, factor, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )


# {
#   責務: [build_coordinate_conversion: 座標系と単位をまとめて変換する4x4行列を作る]
#   処理: [
#     1: 軸変換行列と単位換算行列を作る
#     2: 単位換算を後に適用する積を返す（一様スケールのため順序は結果に影響しない）
#   ]
#   引数: [
#     source_up: 変換元の上方向軸（"Y" または "Z"）
#     target_up: 変換先の上方向軸（"Y" または "Z"）
#     source_unit: 変換元の単位（"m" または "cm"）
#     target_unit: 変換先の単位（"m" または "cm"）
#   ]
#   戻り値: [Matrix4: 座標系と単位を合わせた変換の4x4行列]
#   エラー: [ValueError: 軸または単位の指定が不正な場合]
# }
def build_coordinate_conversion(
    source_up: str, target_up: str, source_unit: str, target_unit: str
) -> Matrix4:
    axis_matrix = build_axis_matrix(source_up, target_up)
    unit_matrix = build_unit_matrix(source_unit, target_unit)
    return multiply_matrices(unit_matrix, axis_matrix)


# {
#   責務: [transform_point: 1つの頂点 (x, y, z) に4x4アフィン行列を適用する]
#   処理: [
#     1: 行列が4x4の数値行列で最終行が (0, 0, 0, 1) か検証する
#     2: 頂点が有限の数値3つのタプルか検証する
#     3: 同次座標 (x, y, z, 1) に行列を掛けて (x', y', z') を求める
#   ]
#   引数: [
#     matrix: 4x4 のアフィン変換行列
#     point: 変換する頂点 (x, y, z)
#   ]
#   戻り値: [Point3: 変換後の頂点 (x', y', z')]
#   エラー: [ValueError: 行列が不正、または頂点が有限の数値3つでない場合]
# }
def transform_point(matrix: Sequence[Sequence[float]], point: Sequence[float]) -> Point3:
    rows = _validate_affine_matrix(matrix)
    x, y, z = _validate_point(point)
    homogeneous = (x, y, z, 1.0)
    result = tuple(float(sum(row[k] * homogeneous[k] for k in range(4))) for row in rows[:3])
    return (result[0], result[1], result[2])


# {
#   責務: [transform_points: 複数の頂点へ同じ4x4アフィン行列を適用する]
#   処理: [
#     1: 各頂点を transform_point で順に変換する
#   ]
#   引数: [
#     matrix: 4x4 のアフィン変換行列
#     points: 変換する頂点の列
#   ]
#   戻り値: [tuple[Point3, ...]: 変換後の頂点の列（入力と同じ順序）]
#   エラー: [ValueError: 行列または頂点が不正な場合]
# }
def transform_points(
    matrix: Sequence[Sequence[float]], points: Sequence[Sequence[float]]
) -> tuple[Point3, ...]:
    _validate_affine_matrix(matrix)
    return tuple(transform_point(matrix, point) for point in points)


# {
#   責務: [verify_round_trip: 順変換して逆変換すると元の頂点に戻ることを確認する]
#   処理: [
#     1: 順変換行列と逆変換行列、頂点の列、許容誤差を検証する
#     2: 各頂点を順変換してから逆変換する
#     3: 結果が元の頂点と全成分で許容誤差内に一致するか判定する
#   ]
#   引数: [
#     forward: 順変換の4x4アフィン行列
#     backward: 逆変換の4x4アフィン行列
#     points: 往復を確認する頂点の列
#     abs_tolerance: 許容する絶対誤差（0以上の有限値）
#   ]
#   戻り値: [bool: 全頂点が許容誤差内で元に戻る場合 True、それ以外 False]
#   エラー: [ValueError: 行列・頂点・許容誤差が不正な場合]
# }
def verify_round_trip(
    forward: Sequence[Sequence[float]],
    backward: Sequence[Sequence[float]],
    points: Sequence[Sequence[float]],
    abs_tolerance: float = 1e-9,
) -> bool:
    _validate_affine_matrix(forward)
    _validate_affine_matrix(backward)
    if isinstance(abs_tolerance, bool) or not isinstance(abs_tolerance, (int, float)):
        raise ValueError("abs_tolerance は数値で指定してください")
    if not math.isfinite(abs_tolerance) or abs_tolerance < 0:
        raise ValueError("abs_tolerance は0以上の有限値で指定してください")
    for point in points:
        original = _validate_point(point)
        restored = transform_point(backward, transform_point(forward, original))
        for before, after in zip(original, restored, strict=True):
            if not math.isclose(before, after, rel_tol=0.0, abs_tol=abs_tolerance):
                return False
    return True


# {
#   責務: [_validate_affine_matrix: 4x4 の数値行列で最終行が (0, 0, 0, 1) のアフィン行列か検証する]
#   処理: [
#     1: 4x4 の数値行列か検証する
#     2: 最終行が (0, 0, 0, 1) か検証する
#   ]
#   引数: [
#     matrix: 検証する行列
#   ]
#   戻り値: [tuple[tuple[float, ...], ...]: 検証済みの行列の行]
#   エラー: [ValueError: 4x4のアフィン行列でない場合]
# }
def _validate_affine_matrix(matrix: Sequence[Sequence[float]]) -> tuple[tuple[float, ...], ...]:
    rows = _validate_matrix(matrix, "matrix")
    if tuple(rows[3]) != (0.0, 0.0, 0.0, 1.0):
        raise ValueError("アフィン行列の最終行は (0, 0, 0, 1) である必要があります")
    return rows


# {
#   責務: [_validate_matrix: 4x4 の有限な数値行列か検証する]
#   処理: [
#     1: 4行あるか検証する
#     2: 各行が4要素あり、bool でない有限の数値か検証する
#   ]
#   引数: [
#     matrix: 検証する行列
#     name: エラーメッセージに出す引数名
#   ]
#   戻り値: [tuple[tuple[float, ...], ...]: 検証済みの行列の行（float に正規化）]
#   エラー: [ValueError: 4x4の有限な数値行列でない場合]
# }
def _validate_matrix(matrix: Sequence[Sequence[float]], name: str) -> tuple[tuple[float, ...], ...]:
    if len(matrix) != 4:
        raise ValueError(f"{name} は4行の行列である必要があります")
    rows = []
    for row in matrix:
        if len(row) != 4:
            raise ValueError(f"{name} の各行は4要素である必要があります")
        normalized = []
        for value in row:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(f"{name} の要素は有限の数値である必要があります")
            normalized.append(float(value))
        rows.append(tuple(normalized))
    return tuple(rows)


# {
#   責務: [_validate_point: 頂点が有限の数値3つからなるか検証する]
#   処理: [
#     1: 3要素か検証する
#     2: 各要素が bool でない有限の数値か検証する
#   ]
#   引数: [
#     point: 検証する頂点 (x, y, z)
#   ]
#   戻り値: [Point3: 検証済みの頂点（float に正規化）]
#   エラー: [ValueError: 3要素の有限な数値でない場合]
# }
def _validate_point(point: Sequence[float]) -> Point3:
    if len(point) != 3:
        raise ValueError("頂点は (x, y, z) の3要素である必要があります")
    values = []
    for value in point:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError("頂点の要素は有限の数値である必要があります")
        values.append(float(value))
    return (values[0], values[1], values[2])


# {
#   責務: [_validate_up_axis: 上方向軸が "Y" か "Z" か検証する]
#   処理: [
#     1: 値が許可された軸の文字列か検証する
#   ]
#   引数: [
#     value: 検証する軸
#     name: エラーメッセージに出す引数名
#   ]
#   戻り値: [None]
#   エラー: [ValueError: "Y" / "Z" 以外の場合]
# }
def _validate_up_axis(value: str, name: str) -> None:
    if value not in _UP_AXES:
        raise ValueError(f"{name} は 'Y' か 'Z' を指定してください")


# {
#   責務: [_validate_unit: 単位が "m" か "cm" か検証する]
#   処理: [
#     1: 値が許可された単位の文字列か検証する
#   ]
#   引数: [
#     value: 検証する単位
#     name: エラーメッセージに出す引数名
#   ]
#   戻り値: [None]
#   エラー: [ValueError: "m" / "cm" 以外の場合]
# }
def _validate_unit(value: str, name: str) -> None:
    if value not in _UNIT_METERS_PER_UNIT:
        raise ValueError(f"{name} は 'm' か 'cm' を指定してください")
