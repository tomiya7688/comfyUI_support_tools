"""音素と音量の時系列から、口形モーフ（あいうえお）の重み曲線を作る純粋ロジック。

音声の読み込み・音素推定・VMD書き出しを行わず、与えられた時系列から決定的な計算だけを行う。
時刻からフレーム番号への量子化は、浮動小数の誤差で半フレーム境界が崩れないよう Decimal の四捨五入（0.5は切り上げ）で行う。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

# 日本語母音の音素（小文字）と、対応するMMD口形モーフ名。
VOWEL_MORPHS = {"a": "あ", "i": "い", "u": "う", "e": "え", "o": "お"}
# 出力する口形モーフの固定順。
MOUTH_MORPH_ORDER = ("あ", "い", "う", "え", "お")
# 口形モーフの重みの範囲（0は閉口、1は最大開口）。
MIN_WEIGHT = 0.0
MAX_WEIGHT = 1.0
# フレームレートと長さの許容範囲。上限は誤入力による巨大配列を防ぐための値。
MIN_FPS = 1
MAX_FPS = 120
MAX_DURATION_SECONDS = 3600.0
# 重みの出力桁数。浮動小数の表現差で同じ入力の結果が変わらないよう丸める。
WEIGHT_DECIMALS = 6


# {
#   責務: [quantize_time_to_frame: 秒の時刻を最も近いフレーム番号へ量子化する]
#   処理: [
#     1: 時刻が有限かつ0以上か検証する
#     2: fpsが整数で範囲内か検証する
#     3: 時刻×fpsをDecimalの四捨五入（0.5は切り上げ）でフレーム番号にする
#   ]
#   引数: [
#     time_seconds: 量子化する時刻（秒）
#     fps: 1秒あたりのフレーム数
#   ]
#   戻り値: [frame: 0以上の整数のフレーム番号]
#   エラー: [ValueError: 時刻・fpsが不正な場合]
# }
def quantize_time_to_frame(time_seconds: float, fps: int) -> int:
    # 時刻が有限の0以上の数値か確認する
    _require_finite_number(time_seconds, "time_seconds")
    if time_seconds < 0:
        raise ValueError("time_seconds は0以上で指定してください")
    _require_fps(fps)
    # 浮動小数の誤差を避けるため、repr経由でDecimalにしてから丸める
    exact = Decimal(repr(float(time_seconds))) * Decimal(fps)
    return int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))


# {
#   責務: [PhonemeSegment: 1つの音素区間（開始・終了・音素）を保持し検証する]
#   フィールド: [
#     start_seconds: 区間の開始時刻（秒）
#     end_seconds: 区間の終了時刻（秒、開始より大きい）
#     phoneme: 音素の表記。日本語母音は a/i/u/e/o、それ以外は口を閉じる扱い
#   ]
#   処理: [
#     1: 開始・終了が有限かつ 0 <= 開始 < 終了か検証する
#     2: 音素が空でない文字列か検証する
#   ]
#   エラー: [ValueError: 時刻や音素が不正な場合]
# }
@dataclass(frozen=True)
class PhonemeSegment:
    start_seconds: float
    end_seconds: float
    phoneme: str

    # {
    #   責務: [__post_init__: 生成直後に区間の時刻と音素を検証する]
    #   処理: [
    #     1: 開始・終了が有限の数値か検証する
    #     2: 0 <= 開始 < 終了 か検証する
    #     3: 音素が空でない文字列か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 時刻や音素が不正な場合]
    # }
    def __post_init__(self) -> None:
        _require_finite_number(self.start_seconds, "start_seconds")
        _require_finite_number(self.end_seconds, "end_seconds")
        if self.start_seconds < 0 or self.end_seconds <= self.start_seconds:
            raise ValueError("音素区間は 0 <= start < end で指定してください")
        if not isinstance(self.phoneme, str) or not self.phoneme.strip():
            raise ValueError("phoneme は空でない文字列で指定してください")


# {
#   責務: [VolumeSample: 音量の時刻と大きさ（0〜1）を1点として保持し検証する]
#   フィールド: [
#     time_seconds: 音量を測った時刻（秒、0以上）
#     level: 音量（0〜1、1が最大）
#   ]
#   処理: [
#     1: 時刻が有限かつ0以上か検証する
#     2: 音量が有限かつ0〜1の範囲か検証する
#   ]
#   エラー: [ValueError: 時刻や音量が不正な場合]
# }
@dataclass(frozen=True)
class VolumeSample:
    time_seconds: float
    level: float

    # {
    #   責務: [__post_init__: 生成直後に音量点の時刻と大きさを検証する]
    #   処理: [
    #     1: 時刻が有限かつ0以上か検証する
    #     2: 音量が有限かつ0〜1の範囲か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 時刻や音量が不正な場合]
    # }
    def __post_init__(self) -> None:
        _require_finite_number(self.time_seconds, "time_seconds")
        if self.time_seconds < 0:
            raise ValueError("time_seconds は0以上で指定してください")
        _require_finite_number(self.level, "level")
        if not MIN_WEIGHT <= self.level <= MAX_WEIGHT:
            raise ValueError("level は0以上1以下で指定してください")


# {
#   責務: [MouthMorphCurve: 1つの口形モーフの重み曲線を、キーフレーム（フレーム番号と重み）として保持する]
#   フィールド: [
#     morph: 口形モーフ名（あ/い/う/え/お）
#     frames: キーフレームのフレーム番号（昇順）
#     weights: 各キーフレームの重み（0〜1）
#   ]
#   処理: [
#     1: フレーム番号と重みの個数が一致するか検証する
#     2: 重みが0〜1の範囲か検証する
#   ]
#   エラー: [ValueError: 個数の不一致や範囲外の重みがある場合]
# }
@dataclass(frozen=True)
class MouthMorphCurve:
    morph: str
    frames: tuple[int, ...]
    weights: tuple[float, ...]

    # {
    #   責務: [__post_init__: キーフレームの個数と重みの範囲を検証する]
    #   処理: [
    #     1: フレーム番号と重みの個数が一致するか検証する
    #     2: 各重みが0〜1の範囲か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: 個数の不一致や範囲外の重みがある場合]
    # }
    def __post_init__(self) -> None:
        if len(self.frames) != len(self.weights):
            raise ValueError("frames と weights の個数が一致しません")
        for weight in self.weights:
            if not MIN_WEIGHT <= weight <= MAX_WEIGHT:
                raise ValueError("重みは0以上1以下である必要があります")


# {
#   責務: [MouthCurveSet: フレームレート・総フレーム数と、5つの口形モーフの重み曲線を保持する]
#   フィールド: [
#     fps: 1秒あたりのフレーム数
#     frame_count: 総フレーム数（フレーム番号は 0 .. frame_count - 1）
#     curves: 口形モーフ別の重み曲線（MOUTH_MORPH_ORDER の順）
#   ]
#   処理: [保持のみ。生成はbuild_mouth_weight_curvesが行う]
# }
@dataclass(frozen=True)
class MouthCurveSet:
    fps: int
    frame_count: int
    curves: tuple[MouthMorphCurve, ...]


# {
#   責務: [build_mouth_weight_curves: 音素区間と音量の時系列から、あいうえおの重み曲線を決定的に作る]
#   処理: [
#     1: fps・長さ・最大重みと、音素区間・音量点の並びを検証する
#     2: 総フレーム数（長さ×fpsの量子化値＋1）を求める
#     3: 各フレームの時刻で音素を引き、母音なら音量×最大重みを、それ以外は0を重みにする
#     4: 各モーフについて、値が変わったフレームと最初・最後のフレームだけをキーフレームにする
#   ]
#   引数: [
#     segments: 音素区間の列（開始の昇順、重なりなし、長さ以内）
#     volume_samples: 音量点の列（時刻の昇順・重複なし、空不可）
#     fps: 1秒あたりのフレーム数
#     duration_seconds: 対象の長さ（秒、0より大きい）
#     max_weight: 母音時の最大重み（0〜1、口の開きの上限）
#   ]
#   戻り値: [curve_set: MouthCurveSet（口形モーフ別の重み曲線）]
#   エラー: [ValueError: 引数の型・範囲・並びが不正な場合]
# }
def build_mouth_weight_curves(
    segments: tuple[PhonemeSegment, ...] | list[PhonemeSegment],
    volume_samples: tuple[VolumeSample, ...] | list[VolumeSample],
    fps: int,
    duration_seconds: float,
    max_weight: float = MAX_WEIGHT,
) -> MouthCurveSet:
    _require_fps(fps)
    _require_finite_number(duration_seconds, "duration_seconds")
    if not 0 < duration_seconds <= MAX_DURATION_SECONDS:
        raise ValueError("duration_seconds は0より大きく上限以下で指定してください")
    _require_finite_number(max_weight, "max_weight")
    if not MIN_WEIGHT <= max_weight <= MAX_WEIGHT:
        raise ValueError("max_weight は0以上1以下で指定してください")
    ordered_segments = _validate_segments(segments, duration_seconds)
    ordered_volumes = _validate_volume_samples(volume_samples)

    # 量子化した最後のフレーム番号まで含める
    frame_count = quantize_time_to_frame(duration_seconds, fps) + 1
    # モーフ名ごとに、各フレームの重みを並べる
    frame_weights: dict[str, list[float]] = {morph: [] for morph in MOUTH_MORPH_ORDER}
    for frame in range(frame_count):
        time_seconds = frame / fps
        vowel_morph = _vowel_morph_at(ordered_segments, time_seconds)
        level = _volume_at(ordered_volumes, time_seconds)
        for morph in MOUTH_MORPH_ORDER:
            weight = 0.0
            if morph == vowel_morph:
                weight = round(level * max_weight, WEIGHT_DECIMALS)
            frame_weights[morph].append(weight)

    curves = tuple(_to_keyframe_curve(morph, frame_weights[morph]) for morph in MOUTH_MORPH_ORDER)
    return MouthCurveSet(fps=fps, frame_count=frame_count, curves=curves)


# {
#   責務: [_to_keyframe_curve: 全フレームの重み列を、値が変わる点だけのキーフレーム曲線へ圧縮する]
#   処理: [
#     1: 最初のフレームをキーフレームにする
#     2: 直前のフレームと値が変わったフレームをキーフレームにする
#     3: 最後のフレームを必ずキーフレームにする
#   ]
#   引数: [
#     morph: 口形モーフ名
#     weights: フレーム番号順の全フレームの重み
#   ]
#   戻り値: [curve: キーフレームだけを持つ口形モーフの重み曲線]
# }
def _to_keyframe_curve(morph: str, weights: list[float]) -> MouthMorphCurve:
    last_index = len(weights) - 1
    frames: list[int] = []
    values: list[float] = []
    for frame, weight in enumerate(weights):
        # 最初、最後、または直前から値が変わったフレームを残す
        if frame == 0 or frame == last_index or weight != weights[frame - 1]:
            frames.append(frame)
            values.append(weight)
    return MouthMorphCurve(morph=morph, frames=tuple(frames), weights=tuple(values))


# {
#   責務: [_validate_segments: 音素区間の並びが昇順・重なりなし・長さ以内か検証する]
#   処理: [
#     1: 各要素がPhonemeSegmentか確認する
#     2: 区間が開始の昇順で、前の区間の終了以降に始まるか確認する
#     3: 区間の終了が対象の長さ以内か確認する
#   ]
#   引数: [
#     segments: 検証する音素区間の列
#     duration_seconds: 対象の長さ（秒）
#   ]
#   戻り値: [ordered: 検証済みの音素区間のtuple]
#   エラー: [ValueError: 並びが不正、または長さを超える区間がある場合]
# }
def _validate_segments(
    segments: tuple[PhonemeSegment, ...] | list[PhonemeSegment],
    duration_seconds: float,
) -> tuple[PhonemeSegment, ...]:
    ordered = tuple(segments)
    previous_end = 0.0
    for segment in ordered:
        if not isinstance(segment, PhonemeSegment):
            raise ValueError("segments は PhonemeSegment の列で指定してください")
        if segment.start_seconds < previous_end:
            raise ValueError("音素区間は開始の昇順で、重ならないように指定してください")
        if segment.end_seconds > duration_seconds:
            raise ValueError("音素区間の終了は duration_seconds 以内で指定してください")
        previous_end = segment.end_seconds
    return ordered


# {
#   責務: [_validate_volume_samples: 音量点の列が空でなく、時刻の昇順・重複なしか検証する]
#   処理: [
#     1: 列が空でないか確認する
#     2: 各要素がVolumeSampleか確認する
#     3: 時刻が前の点より大きいか確認する
#   ]
#   引数: [volume_samples: 検証する音量点の列]
#   戻り値: [ordered: 検証済みの音量点のtuple]
#   エラー: [ValueError: 空の列、型不正、時刻の順序が不正な場合]
# }
def _validate_volume_samples(
    volume_samples: tuple[VolumeSample, ...] | list[VolumeSample],
) -> tuple[VolumeSample, ...]:
    ordered = tuple(volume_samples)
    if not ordered:
        raise ValueError("volume_samples は1点以上必要です")
    previous_time = -1.0
    for sample in ordered:
        if not isinstance(sample, VolumeSample):
            raise ValueError("volume_samples は VolumeSample の列で指定してください")
        if sample.time_seconds <= previous_time:
            raise ValueError("volume_samples は時刻の昇順で重複なく指定してください")
        previous_time = sample.time_seconds
    return ordered


# {
#   責務: [_vowel_morph_at: 指定時刻で有効な音素が日本語母音なら、そのモーフ名を返す]
#   処理: [
#     1: 開始以上・終了未満の区間を探す
#     2: 見つからない、または母音でない場合はNoneを返す
#     3: 母音なら対応する口形モーフ名を返す
#   ]
#   引数: [
#     segments: 検証済みの音素区間の列
#     time_seconds: 調べる時刻（秒）
#   ]
#   戻り値: [morph: 母音に対応する口形モーフ名。無声・子音・無音はNone]
# }
def _vowel_morph_at(segments: tuple[PhonemeSegment, ...], time_seconds: float) -> str | None:
    for segment in segments:
        if segment.start_seconds <= time_seconds < segment.end_seconds:
            # 小文字に揃えて母音を判定し、それ以外は口を閉じる扱いにする
            return VOWEL_MORPHS.get(segment.phoneme.strip().lower())
    return None


# {
#   責務: [_volume_at: 指定時刻の音量を、前後の音量点の線形補間で求める]
#   処理: [
#     1: 時刻が最初の点以前なら最初の音量を返す
#     2: 時刻が最後の点以後なら最後の音量を返す
#     3: 前後の点の間を時刻に応じて線形補間する
#   ]
#   引数: [
#     volume_samples: 検証済みの音量点の列（時刻の昇順）
#     time_seconds: 調べる時刻（秒）
#   ]
#   戻り値: [level: 0〜1の補間された音量]
# }
def _volume_at(volume_samples: tuple[VolumeSample, ...], time_seconds: float) -> float:
    if time_seconds <= volume_samples[0].time_seconds:
        return volume_samples[0].level
    if time_seconds >= volume_samples[-1].time_seconds:
        return volume_samples[-1].level
    for before, after in zip(volume_samples, volume_samples[1:], strict=False):
        if before.time_seconds <= time_seconds <= after.time_seconds:
            span = after.time_seconds - before.time_seconds
            ratio = (time_seconds - before.time_seconds) / span
            return before.level + (after.level - before.level) * ratio
    return volume_samples[-1].level


# {
#   責務: [_require_fps: fpsが整数で許容範囲内か検証する]
#   処理: [
#     1: 整数（真偽値を除く）か確認する
#     2: 許容範囲内か確認する
#   ]
#   引数: [fps: 検証するフレームレート]
#   戻り値: []
#   エラー: [ValueError: 型が不正、または範囲外の場合]
# }
def _require_fps(fps: int) -> None:
    if isinstance(fps, bool) or not isinstance(fps, int):
        raise ValueError("fps は整数で指定してください")
    if not MIN_FPS <= fps <= MAX_FPS:
        raise ValueError(f"fps は {MIN_FPS} 以上 {MAX_FPS} 以下で指定してください")


# {
#   責務: [_require_finite_number: 値が有限の数値（真偽値を除く）か検証する]
#   処理: [
#     1: 真偽値でない数値か確認する
#     2: 有限値か確認する
#   ]
#   引数: [
#     value: 検証する値
#     name: エラーメッセージに使う引数名
#   ]
#   戻り値: []
#   エラー: [ValueError: 数値でない、または有限でない場合]
# }
def _require_finite_number(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not math.isfinite(value):
        raise ValueError(f"{name} は有限の数値で指定してください")
