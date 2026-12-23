"""楽曲の拍・小節の時刻をフレーム番号へ変換する純粋ロジック。

BPM・拍子・開始オフセットから拍と小節の開始時刻を有理数（Fraction）で求め、
fps で換算してフレーム番号にする。浮動小数の誤差で半フレーム境界が
ずれないよう、時刻は Fraction で扱い、丸めは 0.5 を切り上げる。
音声解析や生成モデルは呼ばない。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

SECONDS_PER_MINUTE = 60
# 入力の許容範囲。ダンス振付として現実的なテンポ・拍子・fpsに限る。
MIN_BPM = 30.0
MAX_BPM = 300.0
MIN_BEATS_PER_BAR = 1
MAX_BEATS_PER_BAR = 12
MIN_FPS = 1
MAX_FPS = 120


# {
#   責務: [_exact_fraction: 数値を誤差の少ない有理数へ変換する]
#   処理: [
#     1: bool以外の数値か検証する
#     2: 有限の値か検証する
#     3: floatは表記（repr）経由で有理数にし、二進誤差を避ける
#   ]
#   引数: [
#     value: 変換する数値（int または float）
#     name: エラー文に出す引数名
#   ]
#   戻り値: [value と同じ値を表す Fraction]
#   エラー: [ValueError: 数値でない、または有限でない場合]
# }
def _exact_fraction(value: float, name: str) -> Fraction:
    # bool は int の派生だが、時刻や BPM として意味を持たないため拒否する
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{name} は有限の数値で指定してください")
    if isinstance(value, float):
        # repr は最短の十進表記を返すため、0.1 などが 1/10 として正確に表される
        return Fraction(repr(value))
    return Fraction(value)


# {
#   責務: [seconds_to_frame: 秒の時刻を、指定fpsのフレーム番号へ半開区間の規則で変換する]
#   処理: [
#     1: 時刻が0以上か検証する
#     2: fpsが整数で範囲内か検証する
#     3: 時刻×fps に 0.5 を足して床関数を取り、0.5 は切り上げる
#   ]
#   引数: [
#     seconds: 曲の先頭からの時刻（秒、Fraction）
#     fps: フレームレート（整数）
#   ]
#   戻り値: [時刻に最も近いフレーム番号（0.5 は次のフレームへ切り上げ）]
#   エラー: [ValueError: 時刻が負、またはfpsが不正な場合]
# }
def seconds_to_frame(seconds: Fraction, fps: int) -> int:
    if seconds < 0:
        raise ValueError("時刻は 0 以上で指定してください")
    validate_fps(fps)
    # 0.5 を足して床を取ると、半フレーム境界が次のフレームへ進む（half-up）
    return math.floor(seconds * fps + Fraction(1, 2))


# {
#   責務: [validate_fps: fpsが整数で範囲内か検証する]
#   処理: [
#     1: boolでない整数か検証する
#     2: MIN_FPS 以上 MAX_FPS 以下か検証する
#   ]
#   引数: [fps: 検証するフレームレート]
#   戻り値: []
#   エラー: [ValueError: 整数でない、または範囲外の場合]
# }
def validate_fps(fps: int) -> None:
    if isinstance(fps, bool) or not isinstance(fps, int):
        raise ValueError("fps は整数で指定してください")
    if not MIN_FPS <= fps <= MAX_FPS:
        raise ValueError(f"fps は {MIN_FPS} 以上 {MAX_FPS} 以下で指定してください")


# {
#   責務: [BeatGrid: 楽曲の拍格子（テンポ・拍子・先頭拍の時刻）を表し、拍と小節の開始時刻を返す]
#   フィールド: [
#     bpm: テンポ（1分あたりの拍数）
#     beats_per_bar: 1小節の拍数（拍子の分子に相当）
#     first_beat_seconds: 曲の先頭から最初の拍までの時刻（秒、0以上）
#   ]
#   処理: [
#     1: 拍格子の値の型と範囲を検証する
#     2: 拍番号から拍の開始時刻（秒）を求める
#     3: 小節番号から小節の開始時刻（秒）を求める
#   ]
#   エラー: [ValueError: BPM・拍子・先頭拍時刻のいずれかが不正な場合]
# }
@dataclass(frozen=True)
class BeatGrid:
    bpm: float
    beats_per_bar: int = 4
    first_beat_seconds: float = 0.0

    # {
    #   責務: [__post_init__: 生成直後に拍格子の値の範囲と型を検証する]
    #   処理: [
    #     1: bpmが有限で MIN_BPM 以上 MAX_BPM 以下か検証する
    #     2: beats_per_barが整数で範囲内か検証する
    #     3: first_beat_secondsが有限で0以上か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        bpm = _exact_fraction(self.bpm, "bpm")
        if not Fraction(MIN_BPM) <= bpm <= Fraction(MAX_BPM):
            raise ValueError(f"bpm は {MIN_BPM} 以上 {MAX_BPM} 以下で指定してください")
        if isinstance(self.beats_per_bar, bool) or not isinstance(self.beats_per_bar, int):
            raise ValueError("beats_per_bar は整数で指定してください")
        if not MIN_BEATS_PER_BAR <= self.beats_per_bar <= MAX_BEATS_PER_BAR:
            raise ValueError(
                f"beats_per_bar は {MIN_BEATS_PER_BAR} 以上 {MAX_BEATS_PER_BAR} 以下で指定してください"
            )
        if _exact_fraction(self.first_beat_seconds, "first_beat_seconds") < 0:
            raise ValueError("first_beat_seconds は 0 以上で指定してください")

    # {
    #   責務: [beat_start_seconds: 拍番号に対応する拍の開始時刻（秒）を返す]
    #   処理: [
    #     1: 拍番号が0以上の整数か検証する
    #     2: 先頭拍の時刻に 拍番号 × 60 / bpm を加える
    #   ]
    #   引数: [beat_index: 曲頭からの拍番号（0始まり）]
    #   戻り値: [拍の開始時刻（秒、Fraction）]
    #   エラー: [ValueError: 拍番号が負または整数でない場合]
    # }
    def beat_start_seconds(self, beat_index: int) -> Fraction:
        _validate_index(beat_index, "beat_index")
        bpm = _exact_fraction(self.bpm, "bpm")
        first = _exact_fraction(self.first_beat_seconds, "first_beat_seconds")
        return first + Fraction(beat_index * SECONDS_PER_MINUTE) / bpm

    # {
    #   責務: [bar_start_seconds: 小節番号に対応する小節の開始時刻（秒）を返す]
    #   処理: [
    #     1: 小節番号が0以上の整数か検証する
    #     2: 小節の先頭拍番号（小節番号 × 拍子）の拍の開始時刻を返す
    #   ]
    #   引数: [bar_index: 曲頭からの小節番号（0始まり）]
    #   戻り値: [小節の開始時刻（秒、Fraction）]
    #   エラー: [ValueError: 小節番号が負または整数でない場合]
    # }
    def bar_start_seconds(self, bar_index: int) -> Fraction:
        _validate_index(bar_index, "bar_index")
        return self.beat_start_seconds(bar_index * self.beats_per_bar)


# {
#   責務: [_validate_index: 拍・小節の番号が0以上の整数か検証する]
#   処理: [
#     1: boolでない整数か検証する
#     2: 0以上か検証する
#   ]
#   引数: [
#     index: 検証する番号
#     name: エラー文に出す引数名
#   ]
#   戻り値: []
#   エラー: [ValueError: 整数でない、または負の場合]
# }
def _validate_index(index: int, name: str) -> None:
    if isinstance(index, bool) or not isinstance(index, int):
        raise ValueError(f"{name} は整数で指定してください")
    if index < 0:
        raise ValueError(f"{name} は 0 以上で指定してください")


# {
#   責務: [beat_start_frame: 拍番号に対応する拍の開始フレームを返す]
#   処理: [
#     1: 拍格子から拍の開始時刻（秒）を求める
#     2: 時刻をfpsのフレーム番号へ変換する
#   ]
#   引数: [
#     grid: 楽曲の拍格子
#     beat_index: 曲頭からの拍番号（0始まり）
#     fps: フレームレート
#   ]
#   戻り値: [拍の開始フレーム番号]
#   エラー: [ValueError: 拍番号またはfpsが不正な場合]
# }
def beat_start_frame(grid: BeatGrid, beat_index: int, fps: int) -> int:
    return seconds_to_frame(grid.beat_start_seconds(beat_index), fps)


# {
#   責務: [bar_start_frame: 小節番号に対応する小節の開始フレームを返す]
#   処理: [
#     1: 拍格子から小節の開始時刻（秒）を求める
#     2: 時刻をfpsのフレーム番号へ変換する
#   ]
#   引数: [
#     grid: 楽曲の拍格子
#     bar_index: 曲頭からの小節番号（0始まり）
#     fps: フレームレート
#   ]
#   戻り値: [小節の開始フレーム番号]
#   エラー: [ValueError: 小節番号またはfpsが不正な場合]
# }
def bar_start_frame(grid: BeatGrid, bar_index: int, fps: int) -> int:
    return seconds_to_frame(grid.bar_start_seconds(bar_index), fps)
