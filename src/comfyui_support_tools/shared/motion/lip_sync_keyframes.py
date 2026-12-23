"""音素と音量の時系列から、日本語母音のMMD口形モーフのキーフレーム列を作る。

音声認識・GPU・外部モデル・VMD書出しは行わない純粋ロジック。
入力は音素の時間区間と音量曲線、出力は VmdMorphFrame の列とする。
母音以外（子音・無音・未知の音素）の区間は、口を閉じた状態として扱う。
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Sequence
from dataclasses import dataclass

from comfyui_support_tools.shared.motion.vmd_format import VmdMorphFrame

# 日本語の口形モーフ名（母音の順）。
JAPANESE_VOWEL_MORPHS = ("あ", "い", "う", "え", "お")

# ローマ字の母音記号から口形モーフ名への対応。
_ROMAJI_VOWEL_TO_MORPH = {"a": "あ", "i": "い", "u": "う", "e": "え", "o": "お"}

# 既定のフレームレート。MMD の標準である 30fps に合わせる。
DEFAULT_FPS = 30
# 母音の開口量の上限（モーフの最大強さ）。
DEFAULT_MAX_OPEN = 1.0
# この音量未満は無音とみなし、口を閉じる。
DEFAULT_SILENCE_THRESHOLD = 0.05
# 母音区間の中でキーフレームを置く間隔（フレーム数）。
DEFAULT_FRAME_STRIDE = 3

# 音量の値域（正規化済みの 0.0 から 1.0）。
_VOLUME_MIN = 0.0
_VOLUME_MAX = 1.0


# {
#   責務: [PhonemeSegment: 音素1つの時間区間を表す]
#   フィールド: [phoneme: ローマ字の音素記号（a/i/u/e/o 以外は口を閉じる扱い）, start_sec: 区間の開始秒, end_sec: 区間の終了秒]
# }
@dataclass(frozen=True)
class PhonemeSegment:
    phoneme: str
    start_sec: float
    end_sec: float


# {
#   責務: [VolumeSample: 音量曲線の1点を表す]
#   フィールド: [time_sec: 時刻（秒）, level: 正規化した音量（0.0 から 1.0）]
# }
@dataclass(frozen=True)
class VolumeSample:
    time_sec: float
    level: float


# {
#   責務: [LipSyncSettings: キーフレーム生成の調整値を保持する]
#   フィールド: [fps: フレームレート, max_open: 母音の開口量の上限（0より大きく1以下）, silence_threshold: 無音とみなす音量（0以上1未満）, frame_stride: 母音区間内のキーフレーム間隔（1以上のフレーム数）]
# }
@dataclass(frozen=True)
class LipSyncSettings:
    fps: int = DEFAULT_FPS
    max_open: float = DEFAULT_MAX_OPEN
    silence_threshold: float = DEFAULT_SILENCE_THRESHOLD
    frame_stride: int = DEFAULT_FRAME_STRIDE

    # {
    #   責務: [__post_init__: 調整値が許容範囲内か検証する]
    #   処理: [
    #     1: fpsとframe_strideが1以上の整数か確認する
    #     2: max_openが0より大きく1以下か確認する
    #     3: silence_thresholdが0以上1未満か確認する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 許容範囲外の値の場合]
    # }
    def __post_init__(self) -> None:
        _require_positive_int(self.fps, "fps")
        _require_positive_int(self.frame_stride, "frame_stride")
        if not (0.0 < self.max_open <= _VOLUME_MAX):
            raise ValueError(f"max_open must be in (0, 1]: {self.max_open!r}")
        if not (_VOLUME_MIN <= self.silence_threshold < _VOLUME_MAX):
            raise ValueError(f"silence_threshold must be in [0, 1): {self.silence_threshold!r}")


# {
#   責務: [_require_positive_int: 値が1以上の整数（bool除く）か検証する]
#   処理: [1: int型でbool以外か確認する 2: 1以上か確認する]
#   引数: [value: 検証する値, label: エラー表示用の項目名]
#   戻り値: []
#   エラー: [ValueError: 整数でない、またはbool、または1未満の場合]
# }
def _require_positive_int(value: int, label: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{label} must be int: {value!r}")
    if value < 1:
        raise ValueError(f"{label} must be at least 1: {value!r}")


# {
#   責務: [phoneme_to_mouth_morph: 音素記号を日本語母音の口形モーフ名へ対応づける]
#   処理: [
#     1: 音素記号の前後の空白を除き小文字にする
#     2: 母音 a/i/u/e/o なら対応するモーフ名を返す
#     3: それ以外は None を返す
#   ]
#   引数: [phoneme: ローマ字の音素記号]
#   戻り値: [あ・い・う・え・おのいずれか。母音以外の場合は None]
# }
def phoneme_to_mouth_morph(phoneme: str) -> str | None:
    return _ROMAJI_VOWEL_TO_MORPH.get(phoneme.strip().lower())


# {
#   責務: [_validate_segments: 音素区間が時刻順で重ならず、有効な長さを持つか検証する]
#   処理: [
#     1: 音素記号が文字列か確認する
#     2: 開始と終了が有限値で、開始が0以上かつ終了が開始より後か確認する
#     3: 直前の区間の終了以降に開始しているか確認する
#   ]
#   引数: [segments: 検証する音素区間の列]
#   戻り値: []
#   エラー: [ValueError: 区間の値が不正、または前の区間と重なる場合]
# }
def _validate_segments(segments: Sequence[PhonemeSegment]) -> None:
    previous_end = 0.0
    for index, segment in enumerate(segments):
        if not isinstance(segment.phoneme, str):
            raise ValueError(f"segment[{index}] phoneme must be str: {segment.phoneme!r}")
        if not (math.isfinite(segment.start_sec) and math.isfinite(segment.end_sec)):
            raise ValueError(f"segment[{index}] times must be finite")
        if segment.start_sec < 0.0 or segment.end_sec <= segment.start_sec:
            raise ValueError(
                f"segment[{index}] must satisfy 0 <= start < end: "
                f"{segment.start_sec!r}, {segment.end_sec!r}"
            )
        # 直前の区間より前に開始すると、口形の順序が決まらないため拒否する。
        if index > 0 and segment.start_sec < previous_end:
            raise ValueError(f"segment[{index}] overlaps the previous segment")
        previous_end = segment.end_sec


# {
#   責務: [_validate_volume_curve: 音量曲線が空でなく、時刻昇順で値域内か検証する]
#   処理: [
#     1: 空でないか確認する
#     2: 各点の時刻と音量が有限値で、音量が0.0から1.0の範囲か確認する
#     3: 時刻が厳密に増加しているか確認する
#   ]
#   引数: [volume_curve: 検証する音量曲線]
#   戻り値: []
#   エラー: [ValueError: 空、値が不正、または時刻が昇順でない場合]
# }
def _validate_volume_curve(volume_curve: Sequence[VolumeSample]) -> None:
    if len(volume_curve) == 0:
        raise ValueError("volume_curve must contain at least one sample")
    previous_time = -math.inf
    for index, sample in enumerate(volume_curve):
        if not (math.isfinite(sample.time_sec) and math.isfinite(sample.level)):
            raise ValueError(f"volume_curve[{index}] must contain finite values")
        if not (_VOLUME_MIN <= sample.level <= _VOLUME_MAX):
            raise ValueError(f"volume_curve[{index}] level must be in [0, 1]: {sample.level!r}")
        if sample.time_sec <= previous_time:
            raise ValueError("volume_curve times must be strictly increasing")
        previous_time = sample.time_sec


# {
#   責務: [_interpolate_level: 指定時刻の音量を音量曲線の線形補間で求める]
#   処理: [
#     1: 先頭より前は先頭の音量、末尾より後は末尾の音量とする
#     2: それ以外は前後2点の間で線形補間する
#   ]
#   引数: [volume_curve: 時刻昇順の音量曲線, times: volume_curveと同じ順の時刻列, time_sec: 求める時刻（秒）]
#   戻り値: [その時刻の音量（0.0から1.0）]
# }
def _interpolate_level(
    volume_curve: Sequence[VolumeSample], times: Sequence[float], time_sec: float
) -> float:
    if time_sec <= times[0]:
        return volume_curve[0].level
    if time_sec >= times[-1]:
        return volume_curve[-1].level
    right = bisect.bisect_right(times, time_sec)
    left = right - 1
    left_point = volume_curve[left]
    right_point = volume_curve[right]
    ratio = (time_sec - left_point.time_sec) / (right_point.time_sec - left_point.time_sec)
    return left_point.level + (right_point.level - left_point.level) * ratio


# {
#   責務: [_segment_frame_range: 音素区間の開始と終了をフレーム番号へ変換する]
#   処理: [
#     1: 開始と終了をフレーム番号へ丸める
#     2: 終了が開始と同じフレームになる場合は1フレーム後へ延ばす
#   ]
#   引数: [segment: 変換する音素区間, fps: フレームレート]
#   戻り値: [開始フレームと終了フレームの組。終了は開始より後になる]
# }
def _segment_frame_range(segment: PhonemeSegment, fps: int) -> tuple[int, int]:
    start_frame = round(segment.start_sec * fps)
    end_frame = max(round(segment.end_sec * fps), start_frame + 1)
    return start_frame, end_frame


# {
#   責務: [_mouth_frames_for_segment: 母音区間1つの（フレーム, 重み）の列を作る]
#   処理: [
#     1: 開始からstride間隔でフレームを並べ、終了フレームを加える
#     2: 終了フレームは口を閉じる重み0.0にする
#     3: それ以外は区間内の音量から開口量を決め、無音未満は0.0にする
#   ]
#   引数: [start_frame: 開始フレーム, end_frame: 終了フレーム, volume_curve: 音量曲線, times: volume_curveと同じ順の時刻列, settings: 調整値]
#   戻り値: [（フレーム番号, 重み）の列を時刻順に並べたlist]
# }
def _mouth_frames_for_segment(
    start_frame: int,
    end_frame: int,
    volume_curve: Sequence[VolumeSample],
    times: Sequence[float],
    settings: LipSyncSettings,
) -> list[tuple[int, float]]:
    frames = list(range(start_frame, end_frame, settings.frame_stride))
    frames.append(end_frame)
    keyframes: list[tuple[int, float]] = []
    for frame in frames:
        if frame == end_frame:
            keyframes.append((frame, 0.0))
            continue
        level = _interpolate_level(volume_curve, times, frame / settings.fps)
        weight = settings.max_open * level if level >= settings.silence_threshold else 0.0
        keyframes.append((frame, weight))
    return keyframes


# {
#   責務: [build_mouth_keyframes: 音素区間と音量曲線から日本語母音の口形モーフのキーフレーム列を作る]
#   処理: [
#     1: 音素区間と音量曲線の入力を検証する
#     2: 母音以外の区間を飛ばし、母音区間ごとに音量連動のキーフレームを作る
#     3: 同じモーフ・同じフレームのキーは後の区間で上書きし、重複を残さない
#     4: フレーム番号・あいうえお順に並べて返す
#   ]
#   引数: [segments: 時刻順の音素区間の列, volume_curve: 時刻昇順の音量曲線, settings: 調整値（省略時は既定値）]
#   戻り値: [VmdMorphFrameのtuple。フレーム番号の昇順]
#   エラー: [ValueError: 区間・音量曲線・調整値が不正な場合]
#   補足: [音素が母音以外の区間では、直前の母音の終了キー（重み0.0）で口が閉じた状態を保つ]
# }
def build_mouth_keyframes(
    segments: Sequence[PhonemeSegment],
    volume_curve: Sequence[VolumeSample],
    settings: LipSyncSettings | None = None,
) -> tuple[VmdMorphFrame, ...]:
    active_settings = settings if settings is not None else LipSyncSettings()
    _validate_segments(segments)
    _validate_volume_curve(volume_curve)
    times = [sample.time_sec for sample in volume_curve]

    # キーは（モーフ名, フレーム番号）で一意にし、後の区間の値で上書きする。
    keyed_weights: dict[tuple[str, int], float] = {}
    for segment in segments:
        morph = phoneme_to_mouth_morph(segment.phoneme)
        if morph is None:
            continue
        start_frame, end_frame = _segment_frame_range(segment, active_settings.fps)
        for frame, weight in _mouth_frames_for_segment(
            start_frame, end_frame, volume_curve, times, active_settings
        ):
            keyed_weights[(morph, frame)] = weight

    vowel_order = {name: index for index, name in enumerate(JAPANESE_VOWEL_MORPHS)}
    ordered_keys = sorted(keyed_weights, key=lambda key: (key[1], vowel_order[key[0]]))
    return tuple(
        VmdMorphFrame(name=morph, frame=frame, weight=keyed_weights[(morph, frame)])
        for morph, frame in ordered_keys
    )
