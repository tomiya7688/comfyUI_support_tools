"""Video to MMD Motion の関節位置時系列の後処理（信頼度除外・欠損補間・平滑化）の純粋ロジック。

姿勢推定モデルや動画読み込みを呼ばず、同じ入力からは必ず同じ結果を返す決定的な計算だけを行う。
処理順は「信頼度による除外」→「短い欠損の線形補間」→「移動平均による平滑化」。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# フレームごとの由来。observed は観測値、interpolated は補間値、missing は欠損（補間しない）。
SOURCE_OBSERVED = "observed"
SOURCE_INTERPOLATED = "interpolated"
SOURCE_MISSING = "missing"
FRAME_SOURCES = frozenset({SOURCE_OBSERVED, SOURCE_INTERPOLATED, SOURCE_MISSING})

# 入力の許容範囲。平滑化半径は上限を設けて、極端に大きい窓による意図しない平坦化を避ける。
MIN_CONFIDENCE = 0.0
MAX_CONFIDENCE = 1.0
MAX_GAP_FRAMES_LIMIT = 300
MAX_SMOOTHING_RADIUS = 30

# 関節位置（x, y, z）。単位はこの段階では規定せず、入力と同じ座標系をそのまま使う。
Position = tuple[float, float, float]


# {
#   責務: [_is_real_number: bool を除く有限な実数かを判定する]
#   処理: [
#     1: bool を除外し、int か float かを確認する
#     2: 有限な値かを確認する
#   ]
#   引数: [value: 判定対象の値]
#   戻り値: [有限な実数なら True]
# }
def _is_real_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


# {
#   責務: [_validate_position: 欠損または有限な3要素の関節位置を検証し、tupleに正規化する]
#   処理: [
#     1: None なら欠損として返す
#     2: 要素数が3か確認する
#     3: 各要素が有限な数値か確認する
#     4: tupleに正規化して返す
#   ]
#   引数: [position: 検証対象の関節位置, label: エラー表示用の名前]
#   戻り値: [正規化した関節位置、欠損なら None]
#   エラー: [ValueError: 要素数が3でない、または有限な数値でない場合]
# }
def _validate_position(position: object, label: str) -> Position | None:
    if position is None:
        return None
    if not isinstance(position, (tuple, list)) or len(position) != 3:
        raise ValueError(f"{label} は (x, y, z) の3要素で指定してください")
    if not all(_is_real_number(v) for v in position):
        raise ValueError(f"{label} は有限な数値だけで指定してください")
    return (float(position[0]), float(position[1]), float(position[2]))


# {
#   責務: [JointObservation: 1フレーム分の関節観測値（位置と信頼度）を保持し、入力を検証する]
#   フィールド: [
#     position: 関節位置 (x, y, z)。検出できなかった場合は None
#     confidence: 検出の信頼度（0.0以上1.0以下）
#   ]
#   処理: [
#     1: 信頼度が有限な数値で0.0以上1.0以下か検証する
#     2: 位置が None か有限な3要素の数値列か検証し、tupleに正規化する
#   ]
#   エラー: [ValueError: 信頼度や位置が不正な場合]
# }
@dataclass(frozen=True)
class JointObservation:
    position: Position | None
    confidence: float

    # {
    #   責務: [__post_init__: 生成直後に信頼度と位置を検証し、位置をtupleに正規化する]
    #   処理: [
    #     1: confidenceが有限な数値で範囲内か検証する
    #     2: positionを検証してtupleに正規化する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: confidence または position が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not _is_real_number(self.confidence):
            raise ValueError("confidence は有限な数値で指定してください")
        if not MIN_CONFIDENCE <= float(self.confidence) <= MAX_CONFIDENCE:
            raise ValueError("confidence は 0.0 以上 1.0 以下で指定してください")
        object.__setattr__(self, "confidence", float(self.confidence))
        object.__setattr__(self, "position", _validate_position(self.position, "position"))


# {
#   責務: [JointSeries: 1つの関節の観測値の時系列を保持し、名前と長さを検証する]
#   フィールド: [
#     name: 関節の名前（空文字は不可）
#     observations: フレーム順に並んだ JointObservation の tuple
#   ]
#   処理: [
#     1: 関節名が空でない文字列か検証する
#     2: observations を tuple に正規化し、各要素が JointObservation か検証する
#   ]
#   エラー: [ValueError: 名前や観測値の型が不正な場合]
# }
@dataclass(frozen=True)
class JointSeries:
    name: str
    observations: tuple[JointObservation, ...]

    # {
    #   責務: [__post_init__: 生成直後に関節名と観測値の型を検証する]
    #   処理: [
    #     1: nameが空でない文字列か検証する
    #     2: observationsをtupleに正規化する
    #     3: 各要素がJointObservationか検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: name が空、または observations の要素が JointObservation でない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("name は空でない文字列で指定してください")
        object.__setattr__(self, "observations", tuple(self.observations))
        if not all(isinstance(o, JointObservation) for o in self.observations):
            raise ValueError("observations は JointObservation だけで構成してください")


# {
#   責務: [CleanOptions: 後処理の閾値と窓の大きさを保持し、範囲を検証する]
#   フィールド: [
#     min_confidence: この値未満の観測値を欠損扱いにする閾値（0.0以上1.0以下）
#     max_gap_frames: 補間を許す欠損区間の最大フレーム数（0なら補間しない）
#     smoothing_radius: 移動平均の片側の窓幅（フレーム数、0なら平滑化しない）
#   ]
#   処理: [
#     1: min_confidence が有限で0.0以上1.0以下か検証する
#     2: max_gap_frames が0以上の整数で上限以下か検証する
#     3: smoothing_radius が0以上の整数で上限以下か検証する
#   ]
#   エラー: [ValueError: いずれかの値が範囲外または型不正の場合]
# }
@dataclass(frozen=True)
class CleanOptions:
    min_confidence: float = 0.5
    max_gap_frames: int = 5
    smoothing_radius: int = 2

    # {
    #   責務: [__post_init__: 生成直後に後処理の設定値の範囲と型を検証する]
    #   処理: [
    #     1: min_confidenceを検証する
    #     2: max_gap_framesを検証する
    #     3: smoothing_radiusを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの設定値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not _is_real_number(self.min_confidence):
            raise ValueError("min_confidence は有限な数値で指定してください")
        if not MIN_CONFIDENCE <= float(self.min_confidence) <= MAX_CONFIDENCE:
            raise ValueError("min_confidence は 0.0 以上 1.0 以下で指定してください")
        _check_int_range(self.max_gap_frames, "max_gap_frames", 0, MAX_GAP_FRAMES_LIMIT)
        _check_int_range(self.smoothing_radius, "smoothing_radius", 0, MAX_SMOOTHING_RADIUS)
        object.__setattr__(self, "min_confidence", float(self.min_confidence))


# {
#   責務: [_check_int_range: 整数（bool を除く）が指定範囲内かを検証する]
#   処理: [
#     1: bool を除いた整数か確認する
#     2: low 以上 high 以下か確認する
#   ]
#   引数: [value: 検証対象の値, label: エラー表示用の名前, low: 下限, high: 上限]
#   戻り値: []
#   エラー: [ValueError: 整数でない、または範囲外の場合]
# }
def _check_int_range(value: object, label: str, low: int, high: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} は整数で指定してください")
    if not low <= value <= high:
        raise ValueError(f"{label} は {low} 以上 {high} 以下で指定してください")


# {
#   責務: [CleanedJointFrame: 後処理後の1フレーム分の関節位置と、その由来を保持する]
#   フィールド: [
#     position: 後処理後の関節位置 (x, y, z)。欠損のままなら None
#     source: 由来（observed / interpolated / missing）
#   ]
#   処理: [
#     1: 由来が既知の値か検証する
#     2: 位置と由来の組み合わせが一致するか検証する
#   ]
#   エラー: [ValueError: 由来が未知、または位置と由来が矛盾する場合]
# }
@dataclass(frozen=True)
class CleanedJointFrame:
    position: Position | None
    source: str

    # {
    #   責務: [__post_init__: 生成直後に由来の値と位置の有無の整合を検証する]
    #   処理: [
    #     1: sourceが既知の値か検証する
    #     2: missing のときだけ位置が None であることを検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 由来が未知、または位置と由来が矛盾する場合]
    # }
    def __post_init__(self) -> None:
        if self.source not in FRAME_SOURCES:
            raise ValueError(f"未知の由来です: {self.source}")
        if (self.source == SOURCE_MISSING) != (self.position is None):
            raise ValueError("位置が None なのは missing の場合だけです")


# {
#   責務: [CleanedJointSeries: 後処理後の関節の時系列を保持し、由来ごとの件数を集計する]
#   フィールド: [
#     name: 関節の名前
#     frames: フレーム順に並んだ CleanedJointFrame の tuple
#   ]
#   処理: [
#     1: 由来ごとのフレーム数を数える
#   ]
#   エラー: [ValueError: 由来が既知の値でない場合]
# }
@dataclass(frozen=True)
class CleanedJointSeries:
    name: str
    frames: tuple[CleanedJointFrame, ...]

    # {
    #   責務: [count_source: 指定した由来のフレーム数を返す]
    #   処理: [
    #     1: 由来が既知の値か検証する
    #     2: frames のうち一致する由来の件数を数える
    #   ]
    #   引数: [source: 数える由来（observed / interpolated / missing）]
    #   戻り値: [指定した由来のフレーム数]
    #   エラー: [ValueError: 由来が未知の値の場合]
    # }
    def count_source(self, source: str) -> int:
        if source not in FRAME_SOURCES:
            raise ValueError(f"未知の由来です: {source}")
        return sum(1 for frame in self.frames if frame.source == source)


# {
#   責務: [_mask_low_confidence: 信頼度が閾値未満の観測値を欠損として除外する]
#   処理: [
#     1: 位置があり信頼度が閾値以上の観測値は observed として残す
#     2: それ以外（欠損・信頼度不足）は None と missing にする
#   ]
#   引数: [observations: フレーム順の観測値, min_confidence: 採用する信頼度の下限]
#   戻り値: [位置のリストと由来のリストの組]
# }
def _mask_low_confidence(
    observations: tuple[JointObservation, ...], min_confidence: float
) -> tuple[list[Position | None], list[str]]:
    positions: list[Position | None] = []
    sources: list[str] = []
    for observation in observations:
        # 信頼度は閾値と同じ値も採用する（閾値未満だけを除外する）
        if observation.position is not None and observation.confidence >= min_confidence:
            positions.append(observation.position)
            sources.append(SOURCE_OBSERVED)
        else:
            positions.append(None)
            sources.append(SOURCE_MISSING)
    return positions, sources


# {
#   責務: [_interpolate_short_gaps: 両端が値で挟まれた短い欠損区間を線形補間する]
#   処理: [
#     1: 連続する欠損区間を先頭から順に探す
#     2: 先頭や末尾の欠損、または最大長を超える欠損は補間せず欠損のまま残す
#     3: 両端の値の間をフレーム番号に比例した割合で線形補間し、由来を interpolated にする
#   ]
#   引数: [positions: 位置のリスト, sources: 由来のリスト, max_gap_frames: 補間を許す欠損区間の最大長]
#   戻り値: [補間後の位置のリストと由来のリストの組（入力は変更しない）]
# }
def _interpolate_short_gaps(
    positions: list[Position | None], sources: list[str], max_gap_frames: int
) -> tuple[list[Position | None], list[str]]:
    filled = list(positions)
    filled_sources = list(sources)
    count = len(filled)
    index = 0
    while index < count:
        if filled[index] is not None:
            index += 1
            continue
        # 欠損区間の範囲 [start, end) を求める
        start = index
        while index < count and filled[index] is None:
            index += 1
        end = index
        # 両端に値がある短い区間だけ補間する（先頭・末尾・長い区間は残す）
        if start == 0 or end == count or (end - start) > max_gap_frames:
            continue
        left = filled[start - 1]
        right = filled[end]
        span = end - start + 1
        for offset in range(start, end):
            ratio = (offset - (start - 1)) / span
            filled[offset] = tuple(
                left[axis] + (right[axis] - left[axis]) * ratio for axis in range(3)
            )
            filled_sources[offset] = SOURCE_INTERPOLATED
    return filled, filled_sources


# {
#   責務: [_smooth_positions: 値のあるフレームを片側 radius の窓で移動平均し、欠損は変えない]
#   処理: [
#     1: 各フレームについて、窓内にある値のあるフレームを集める
#     2: 集めた位置を軸ごとに fsum で平均し、順序に依らない決定的な結果にする
#     3: 欠損フレームは None のまま残す
#   ]
#   引数: [positions: 位置のリスト, radius: 移動平均の片側の窓幅（フレーム数）]
#   戻り値: [平滑化後の位置のリスト]
# }
def _smooth_positions(positions: list[Position | None], radius: int) -> list[Position | None]:
    smoothed: list[Position | None] = []
    count = len(positions)
    for index in range(count):
        if positions[index] is None:
            smoothed.append(None)
            continue
        # 窓内の値のあるフレームだけを平均の対象にする（欠損は数えない）
        window = [
            positions[j]
            for j in range(max(0, index - radius), min(count, index + radius + 1))
            if positions[j] is not None
        ]
        smoothed.append(
            tuple(math.fsum(p[axis] for p in window) / len(window) for axis in range(3))
        )
    return smoothed


# {
#   責務: [clean_joint_series: 1つの関節の時系列に、信頼度除外・欠損補間・平滑化を順に適用する]
#   処理: [
#     1: 信頼度が閾値未満の観測値を欠損として除外する
#     2: 最大長以下の短い欠損区間を線形補間する
#     3: 値のあるフレームを移動平均で平滑化する
#     4: 位置と由来をフレームごとに組み立てて返す
#   ]
#   引数: [series: 入力の関節時系列, options: 後処理の設定値]
#   戻り値: [後処理後の CleanedJointSeries（入力は変更しない）]
#   エラー: [ValueError: options が CleanOptions でない場合]
# }
def clean_joint_series(series: JointSeries, options: CleanOptions) -> CleanedJointSeries:
    if not isinstance(series, JointSeries):
        raise ValueError("series は JointSeries で指定してください")
    if not isinstance(options, CleanOptions):
        raise ValueError("options は CleanOptions で指定してください")
    positions, sources = _mask_low_confidence(series.observations, options.min_confidence)
    positions, sources = _interpolate_short_gaps(positions, sources, options.max_gap_frames)
    positions = _smooth_positions(positions, options.smoothing_radius)
    frames = tuple(
        CleanedJointFrame(position=position, source=source)
        for position, source in zip(positions, sources, strict=True)
    )
    return CleanedJointSeries(name=series.name, frames=frames)
