from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

# 2次元格子（行 → 列）。不変にするためtupleで保持する
Grid = tuple[tuple[float, ...], ...]


# {
# 責務: [ _freeze_grid: 任意の2次元数値列を不変なtuple格子へ変換する ]
# 処理: [ 1: 各要素をfloatへ変換する, 2: 行ごとにtupleへ詰め直す ]
# 引数: [ grid: 変換元の2次元数値列 ]
# 戻り値: [ Grid: 不変な格子 ]
# エラー: [ TypeError: 数値へ変換できない要素がある場合 ]
# }
def _freeze_grid(grid: Sequence[Sequence[float]]) -> Grid:
    return tuple(tuple(float(value) for value in row) for row in grid)


# {
# 責務: [ _check_grid: 格子が空でなく矩形で、全要素が有限の実数であることを検証する ]
# 処理: [ 1: 空でないことを確認する, 2: 各行の長さが揃っていることを確認する, 3: 全要素が有限であることを確認する ]
# 引数: [ name: エラー文に使う名前, grid: 検証する格子 ]
# 戻り値: [ tuple[int, int]: (高さ, 幅) ]
# エラー: [ ValueError: 空・非矩形・非有限値の場合 ]
# }
def _check_grid(name: str, grid: Grid) -> tuple[int, int]:
    if not grid or not grid[0]:
        raise ValueError(f"{name} は空にできません")
    width = len(grid[0])
    for row in grid:
        if len(row) != width:
            raise ValueError(f"{name} の各行の長さが揃っていません")
        for value in row:
            if not math.isfinite(value):
                raise ValueError(f"{name} に有限でない値があります")
    return len(grid), width


# {
# 責務: [ FrameEvidence: 1フレーム分の観測（画素値・信頼度・移動量・フレーム重み）を不変に保持する ]
# フィールド: [ frame_index: 入力内で一意な識別番号, shift_x: 基準座標に対するx方向の移動量, shift_y: 基準座標に対するy方向の移動量, values: 画素値の格子, confidence: 画素ごとの信頼度（0以上1以下）, weight: フレーム全体の品質重み（0以上） ]
# 処理: [ 1: 格子をtupleへ変換する, 2: 格子が空でなく同じ大きさか検証する, 3: 信頼度が0から1に収まるか検証する, 4: 移動量と重みが有効か検証する ]
# 補足: [ 移動量 (shift_x, shift_y) は基準フレームの座標pに対しこのフレームの座標 p + shift を観測することを表す, 値は生成後に変更できない, 移動量は外部から与える数値で画像処理は行わない ]
# }
@dataclass(frozen=True)
class FrameEvidence:
    frame_index: int
    shift_x: float
    shift_y: float
    values: Grid
    confidence: Grid
    weight: float = 1.0

    # {
    # 責務: [ __post_init__: 生成直後のフレーム観測を不変化し、入力値を検証する ]
    # 処理: [ 1: 格子をtupleへ固定する, 2: frame_indexと移動量・重みを検証する, 3: 格子の大きさと信頼度の範囲を検証する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # エラー: [ ValueError: 識別番号・移動量・重み・格子・信頼度のいずれかが不正な場合 ]
    # }
    def __post_init__(self) -> None:
        # 外部から渡された配列を不変な格子へ固定する
        object.__setattr__(self, "values", _freeze_grid(self.values))
        object.__setattr__(self, "confidence", _freeze_grid(self.confidence))
        if isinstance(self.frame_index, bool) or not isinstance(self.frame_index, int):
            raise ValueError("frame_index は整数で指定してください")
        if self.frame_index < 0:
            raise ValueError("frame_index は0以上で指定してください")
        if not (math.isfinite(self.shift_x) and math.isfinite(self.shift_y)):
            raise ValueError("移動量は有限の実数で指定してください")
        if not math.isfinite(self.weight) or self.weight < 0:
            raise ValueError("フレーム重みは0以上の有限の実数で指定してください")
        value_shape = _check_grid("values", self.values)
        confidence_shape = _check_grid("confidence", self.confidence)
        if value_shape != confidence_shape:
            raise ValueError("values と confidence の大きさが一致しません")
        # 信頼度は0から1の範囲に限る（範囲外は証拠の重みを歪めるため拒否する）
        for row in self.confidence:
            for value in row:
                if value < 0.0 or value > 1.0:
                    raise ValueError("confidence は0以上1以下で指定してください")


# {
# 責務: [ FusedObservation: 基準座標に整列して融合した観測と、画素ごとの証拠量を不変に保持する ]
# フィールド: [ values: 基準座標での融合画素値（証拠がない画素は0）, evidence: 画素ごとの証拠の総重み（観測累積マップ）, source_frame_indices: 融合に使ったframe_indexの入力順 ]
# 補足: [ evidenceが0の画素は、どのフレームも有効に観測していないことを示す ]
# }
@dataclass(frozen=True)
class FusedObservation:
    values: Grid
    evidence: Grid
    source_frame_indices: tuple[int, ...]


# {
# 責務: [ _sample_bilinear: フレーム上の任意の実座標を双線形補間で画素値と信頼度へ変換する ]
# 処理: [ 1: 格子の外側なら証拠なしを返す, 2: 周囲4画素の重みを求める, 3: 値と信頼度を重み付きで合成する ]
# 引数: [ frame: 観測元のフレーム, sx: 観測元のx座標, sy: 観測元のy座標 ]
# 戻り値: [ tuple[float, float]: (補間した画素値, 補間した信頼度) ]
# 補足: [ 格子の外側は(0, 0)を返し、後段で証拠として加算されない ]
# }
def _sample_bilinear(frame: FrameEvidence, sx: float, sy: float) -> tuple[float, float]:
    height = len(frame.values)
    width = len(frame.values[0])
    if sx < 0.0 or sy < 0.0 or sx > width - 1 or sy > height - 1:
        return 0.0, 0.0
    x0 = int(math.floor(sx))
    y0 = int(math.floor(sy))
    # 右端・下端では隣の画素が無いため、同じ画素を使う（重みは0になる）
    x1 = min(x0 + 1, width - 1)
    y1 = min(y0 + 1, height - 1)
    fx = sx - x0
    fy = sy - y0
    corners = (
        (x0, y0, (1.0 - fx) * (1.0 - fy)),
        (x1, y0, fx * (1.0 - fy)),
        (x0, y1, (1.0 - fx) * fy),
        (x1, y1, fx * fy),
    )
    value = 0.0
    confidence = 0.0
    for cx, cy, k in corners:
        # 重みが0の画素は寄与させない（端の画素の読み出しを避けるため）
        if k == 0.0:
            continue
        value += k * frame.values[cy][cx]
        confidence += k * frame.confidence[cy][cx]
    return value, confidence


# {
# 責務: [ fuse_translated_frames: 移動量で基準座標へ整列した複数フレームを、画素ごとの信頼度重み付き平均で融合する ]
# 処理: [ 1: 入力が空でなく大きさと識別番号が揃っているか確認する, 2: 各フレームを移動量ぶんずらして双線形補間で観測する, 3: 画素ごとに信頼度×フレーム重みで加重和と総重みを積算する, 4: 総重みが正の画素だけ加重平均を求め、他は0にする ]
# 引数: [ frames: 融合する観測の列（順序は結果の加算順序と出力の provenance に使う） ]
# 戻り値: [ FusedObservation: 基準座標の融合画素値、証拠の総重み、使用したframe_indexの列 ]
# エラー: [ ValueError: フレームが空、大きさ不一致、frame_indexの重複がある場合 ]
# 補足: [ 同じ入力には常に同じ結果を返す（乱数や外部状態を使わない）, 重みを全て定数倍しても加重平均は変わらず証拠の総重みだけが同じ倍率になる ]
# }
def fuse_translated_frames(frames: Sequence[FrameEvidence]) -> FusedObservation:
    if not frames:
        raise ValueError("融合するフレームが空です")
    height, width = len(frames[0].values), len(frames[0].values[0])
    indices = tuple(frame.frame_index for frame in frames)
    if len(set(indices)) != len(indices):
        raise ValueError("frame_index が重複しています")
    for frame in frames:
        if (len(frame.values), len(frame.values[0])) != (height, width):
            raise ValueError("フレームの大きさが一致しません")

    # 画素ごとの総重みと、重み付き値の和（入力順に加算して結果を決定的にする）
    weight_sum = [[0.0] * width for _ in range(height)]
    value_sum = [[0.0] * width for _ in range(height)]
    for frame in frames:
        for y in range(height):
            for x in range(width):
                value, confidence = _sample_bilinear(frame, x + frame.shift_x, y + frame.shift_y)
                # 信頼度が0の画素（格子外・誤整列の疑い）は証拠として数えない
                weight = confidence * frame.weight
                if weight <= 0.0:
                    continue
                weight_sum[y][x] += weight
                value_sum[y][x] += weight * value

    values = tuple(
        tuple(
            value_sum[y][x] / weight_sum[y][x] if weight_sum[y][x] > 0.0 else 0.0
            for x in range(width)
        )
        for y in range(height)
    )
    evidence = tuple(tuple(weight_sum[y][x] for x in range(width)) for y in range(height))
    return FusedObservation(values=values, evidence=evidence, source_frame_indices=indices)
