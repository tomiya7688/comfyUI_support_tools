"""輝度画像を反射率（Reflectance）と陰影（Shading）へ分ける純粋関数群。

陰影は「対数輝度の移動平均の指数」として推定し、反射率は「輝度 ÷ 陰影」とします。
これにより、反射率 × 陰影 で元の輝度へ戻せます（再合成）。
学習モデル・外部データ・GUIには依存しません。
"""

from __future__ import annotations

import math
from collections.abc import Sequence

# 輝度グリッドの型（行優先の2次元リスト、値は0以上の有限な実数）
LuminanceGrid = list[list[float]]

# 対数を取る前に輝度へ与える下限（0や負値の対数発散を防ぐ）
_DEFAULT_EPSILON = 1e-6
# 再合成誤差の既定許容値（絶対値の最大差）
_DEFAULT_TOLERANCE = 1e-9


# {
#   責務: [_validate_grid: 輝度グリッドが空でない長方形で、全要素が0以上の有限数かを検証する]
#   処理: [行の有無、行長の一致、要素の型・有限性・非負性を順に確認する]
#   引数: [grid: 検証対象の輝度グリッド, name: エラーメッセージに出す引数名]
#   戻り値: [tuple[int, int]: (高さ, 幅)]
#   エラー: [ValueError: 空・非長方形・不正な要素の場合]
# }
def _validate_grid(grid: Sequence[Sequence[float]], name: str) -> tuple[int, int]:
    if not grid or not grid[0]:
        raise ValueError(f"{name}は空でない2次元グリッドで指定してください")
    width = len(grid[0])
    for row in grid:
        if len(row) != width:
            raise ValueError(f"{name}は長方形のグリッドで指定してください")
        for value in row:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name}の要素は実数で指定してください")
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name}の要素は0以上の有限な値で指定してください")
    return len(grid), width


# {
#   責務: [_validate_radius_and_epsilon: 移動平均半径と対数下限の値を検証する]
#   処理: [radiusが0以上の整数か、epsilonが正の有限数かを確認する]
#   引数: [radius: 移動平均の半径（画素数）, epsilon: 対数を取る前の輝度下限]
#   戻り値: []
#   エラー: [ValueError: 値が範囲外または型不正の場合]
# }
def _validate_radius_and_epsilon(radius: int, epsilon: float) -> None:
    if isinstance(radius, bool) or not isinstance(radius, int) or radius < 0:
        raise ValueError("radiusは0以上の整数で指定してください")
    if isinstance(epsilon, bool) or not isinstance(epsilon, (int, float)):
        raise ValueError("epsilonは正の実数で指定してください")
    if not math.isfinite(epsilon) or epsilon <= 0:
        raise ValueError("epsilonは正の有限な値で指定してください")


# {
#   責務: [_log_luminance: 輝度グリッドを下限で打ち切った対数輝度グリッドへ変換する]
#   処理: [各要素をepsilon以上に丸めてから自然対数を取る]
#   引数: [luminance: 輝度グリッド, epsilon: 対数を取る前の輝度下限]
#   戻り値: [list[list[float]]: 対数輝度グリッド]
# }
def _log_luminance(luminance: Sequence[Sequence[float]], epsilon: float) -> list[list[float]]:
    return [[math.log(max(float(value), epsilon)) for value in row] for row in luminance]


# {
#   責務: [_summed_area_table: 対数輝度の2次元累積和表を作り、矩形和を高速に求められるようにする]
#   処理: [先頭行・先頭列に0を置いた(高さ+1)×(幅+1)の累積和を構築する]
#   引数: [values: 対数輝度グリッド]
#   戻り値: [list[list[float]]: 累積和表]
# }
def _summed_area_table(values: Sequence[Sequence[float]]) -> list[list[float]]:
    height = len(values)
    width = len(values[0])
    table = [[0.0] * (width + 1) for _ in range(height + 1)]
    for y in range(height):
        row_total = 0.0
        for x in range(width):
            row_total += values[y][x]
            table[y + 1][x + 1] = table[y][x + 1] + row_total
    return table


# {
#   責務: [_box_mean: 累積和表を使い、各画素を中心とする窓内の平均を求める]
#   処理: [窓を画像内に切り詰め、矩形和を窓の画素数で割る]
#   引数: [table: 累積和表, height: 画像の高さ, width: 画像の幅, radius: 窓の半径（画素数）]
#   戻り値: [list[list[float]]: 窓平均のグリッド]
# }
def _box_mean(
    table: Sequence[Sequence[float]], height: int, width: int, radius: int
) -> list[list[float]]:
    means: list[list[float]] = []
    for y in range(height):
        top = max(0, y - radius)
        bottom = min(height, y + radius + 1)
        row: list[float] = []
        for x in range(width):
            left = max(0, x - radius)
            right = min(width, x + radius + 1)
            total = (
                table[bottom][right] - table[top][right] - table[bottom][left] + table[top][left]
            )
            row.append(total / ((bottom - top) * (right - left)))
        means.append(row)
    return means


# {
#   責務: [estimate_shading: 対数輝度の移動平均を指数で戻し、陰影の推定値を作る]
#   処理: [輝度を対数化し、半径radiusの窓で平均してから指数を取る]
#   引数: [luminance: 0以上の輝度グリッド, radius: 移動平均の半径（画素数）, epsilon: 対数を取る前の輝度下限]
#   戻り値: [list[list[float]]: 陰影グリッド（正の値、入力と同じ形）]
#   エラー: [ValueError: 入力グリッドや引数が不正な場合]
# }
def estimate_shading(
    luminance: Sequence[Sequence[float]],
    radius: int = 2,
    epsilon: float = _DEFAULT_EPSILON,
) -> list[list[float]]:
    height, width = _validate_grid(luminance, "luminance")
    _validate_radius_and_epsilon(radius, epsilon)
    log_values = _log_luminance(luminance, epsilon)
    means = _box_mean(_summed_area_table(log_values), height, width, radius)
    return [[math.exp(value) for value in row] for row in means]


# {
#   責務: [split_reflectance_shading: 輝度を陰影と反射率に分け、反射率を輝度÷陰影で求める]
#   処理: [estimate_shadingで陰影を推定し、各画素の輝度を陰影で割って反射率とする]
#   引数: [luminance: 0以上の輝度グリッド, radius: 陰影推定の移動平均半径, epsilon: 輝度下限]
#   戻り値: [tuple[list[list[float]], list[list[float]]]: (反射率グリッド, 陰影グリッド)]
#   エラー: [ValueError: 入力グリッドや引数が不正な場合]
# }
def split_reflectance_shading(
    luminance: Sequence[Sequence[float]],
    radius: int = 2,
    epsilon: float = _DEFAULT_EPSILON,
) -> tuple[list[list[float]], list[list[float]]]:
    shading = estimate_shading(luminance, radius=radius, epsilon=epsilon)
    reflectance = [
        # 陰影は指数で作るため常に正。輝度0の画素も反射率0となり再合成で元に戻る
        [float(value) / shade for value, shade in zip(row, shade_row, strict=True)]
        for row, shade_row in zip(luminance, shading, strict=True)
    ]
    return reflectance, shading


# {
#   責務: [recompose_luminance: 反射率と陰影を掛け合わせ、輝度を再構成する]
#   処理: [同じ位置の反射率と陰影を要素ごとに掛ける]
#   引数: [reflectance: 反射率グリッド, shading: 陰影グリッド（反射率と同じ形）]
#   戻り値: [list[list[float]]: 再構成した輝度グリッド]
#   エラー: [ValueError: 2つのグリッドの形が一致しない、または不正な場合]
# }
def recompose_luminance(
    reflectance: Sequence[Sequence[float]],
    shading: Sequence[Sequence[float]],
) -> list[list[float]]:
    height, width = _validate_grid(reflectance, "reflectance")
    shading_height, shading_width = _validate_grid(shading, "shading")
    if (height, width) != (shading_height, shading_width):
        raise ValueError("reflectanceとshadingは同じ形のグリッドで指定してください")
    return [
        [float(r) * float(s) for r, s in zip(row, shade_row, strict=True)]
        for row, shade_row in zip(reflectance, shading, strict=True)
    ]


# {
#   責務: [max_recomposition_error: 元の輝度と再構成輝度の最大絶対誤差を求める]
#   処理: [同じ位置の差の絶対値を全画素で比べ、最大値を返す]
#   引数: [original: 元の輝度グリッド, recomposed: 再構成した輝度グリッド]
#   戻り値: [float: 最大絶対誤差]
#   エラー: [ValueError: 2つのグリッドの形が一致しない、または不正な場合]
# }
def max_recomposition_error(
    original: Sequence[Sequence[float]],
    recomposed: Sequence[Sequence[float]],
) -> float:
    height, width = _validate_grid(original, "original")
    recomposed_height, recomposed_width = _validate_grid(recomposed, "recomposed")
    if (height, width) != (recomposed_height, recomposed_width):
        raise ValueError("originalとrecomposedは同じ形のグリッドで指定してください")
    return max(
        abs(float(a) - float(b))
        for row, recomposed_row in zip(original, recomposed, strict=True)
        for a, b in zip(row, recomposed_row, strict=True)
    )


# {
#   責務: [verify_recomposition: 反射率と陰影を掛けた結果が元の輝度へ許容誤差内で戻るかを判定する]
#   処理: [recompose_luminanceで再構成し、max_recomposition_errorが許容値以下かを確認する]
#   引数: [original: 元の輝度グリッド, reflectance: 反射率グリッド, shading: 陰影グリッド, tolerance: 許容する最大絶対誤差]
#   戻り値: [bool: 許容誤差内ならTrue]
#   エラー: [ValueError: 入力グリッドや許容値が不正な場合]
# }
def verify_recomposition(
    original: Sequence[Sequence[float]],
    reflectance: Sequence[Sequence[float]],
    shading: Sequence[Sequence[float]],
    tolerance: float = _DEFAULT_TOLERANCE,
) -> bool:
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)):
        raise ValueError("toleranceは0以上の実数で指定してください")
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("toleranceは0以上の有限な値で指定してください")
    recomposed = recompose_luminance(reflectance, shading)
    return max_recomposition_error(original, recomposed) <= tolerance
