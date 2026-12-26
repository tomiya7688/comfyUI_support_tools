"""キャラクターアニメーションのフレーム列計画（枚数・時刻・キーフレーム位置）を決定的に作る純粋ロジック。

生成モデル・ComfyUI・GPUを呼ばず、同じ入力には必ず同じ計画を返す。
時刻は Fraction で扱い、浮動小数の誤差で枚数や位置がずれないようにする。
枚数は 0.5 を切り上げた整数、キーフレームは一定間隔の位置と末尾フレームで決める。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

# 入力の許容範囲。キャラクターアニメーションの第1段階として現実的な長さ・fpsに限る。
MIN_DURATION_SECONDS = 0.1
MAX_DURATION_SECONDS = 60.0
MIN_FPS = 1
MAX_FPS = 60
DEFAULT_KEYFRAME_INTERVAL = 8
MIN_KEYFRAME_INTERVAL = 1


# {
#   責務: [AnimationFramePlanRequest: フレーム計画の入力（長さ・fps・キーフレーム間隔）を保持する]
#   フィールド: [
#     duration_seconds: アニメーションの長さ（秒、int または float）
#     fps: フレームレート（整数）
#     keyframe_interval: キーフレームを置く間隔（フレーム数、1以上の整数）
#   ]
# }
@dataclass(frozen=True)
class AnimationFramePlanRequest:
    duration_seconds: float
    fps: int
    keyframe_interval: int = DEFAULT_KEYFRAME_INTERVAL


# {
#   責務: [AnimationFramePlan: 決定したフレーム列（枚数・各フレームの時刻・キーフレーム位置）を保持する]
#   フィールド: [
#     fps: フレームレート（整数）
#     frame_count: 生成するフレームの枚数
#     frame_times: 各フレームの開始時刻（秒、Fraction）。先頭は0で1/fps刻み
#     keyframe_indices: キーフレームのフレーム番号（昇順、重複なし）。末尾フレームは必ず含む
#     keyframe_interval: 計画時に使ったキーフレーム間隔
#   ]
# }
@dataclass(frozen=True)
class AnimationFramePlan:
    fps: int
    frame_count: int
    frame_times: tuple[Fraction, ...]
    keyframe_indices: tuple[int, ...]
    keyframe_interval: int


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
    # bool は int の派生だが、長さとして意味を持たないため拒否する
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{name} は有限の数値で指定してください")
    if isinstance(value, float):
        # repr は最短の十進表記を返すため、0.1 などが 1/10 として正確に表される
        return Fraction(repr(value))
    return Fraction(value)


# {
#   責務: [_validate_request: フレーム計画の入力が許容範囲に入っているか検証する]
#   処理: [
#     1: 長さが有限の正の数で、許容範囲内か検証する
#     2: fpsが許容範囲内の整数か検証する
#     3: キーフレーム間隔が1以上の整数か検証する
#   ]
#   引数: [
#     request: 検証するフレーム計画の入力
#   ]
#   戻り値: [なし]
#   エラー: [ValueError: 入力のいずれかが許容範囲外、または型が不正な場合]
# }
def _validate_request(request: AnimationFramePlanRequest) -> None:
    duration = _exact_fraction(request.duration_seconds, "duration_seconds")
    if not (
        Fraction(repr(MIN_DURATION_SECONDS)) <= duration <= Fraction(repr(MAX_DURATION_SECONDS))
    ):
        raise ValueError(
            f"duration_seconds は {MIN_DURATION_SECONDS} から {MAX_DURATION_SECONDS} の範囲で指定してください"
        )
    if isinstance(request.fps, bool) or not isinstance(request.fps, int):
        raise ValueError("fps は整数で指定してください")
    if not MIN_FPS <= request.fps <= MAX_FPS:
        raise ValueError(f"fps は {MIN_FPS} から {MAX_FPS} の範囲で指定してください")
    if isinstance(request.keyframe_interval, bool) or not isinstance(
        request.keyframe_interval, int
    ):
        raise ValueError("keyframe_interval は整数で指定してください")
    if request.keyframe_interval < MIN_KEYFRAME_INTERVAL:
        raise ValueError(f"keyframe_interval は {MIN_KEYFRAME_INTERVAL} 以上で指定してください")


# {
#   責務: [_round_half_up: 有理数を0.5切り上げの整数へ丸める]
#   処理: [
#     1: 値に1/2を足す
#     2: 床関数を取って整数にする
#   ]
#   引数: [
#     value: 丸める有理数
#   ]
#   戻り値: [value を0.5切り上げした整数]
# }
def _round_half_up(value: Fraction) -> int:
    return math.floor(value + Fraction(1, 2))


# {
#   責務: [_keyframe_indices: 一定間隔のフレーム番号と末尾フレームからキーフレーム位置を決める]
#   処理: [
#     1: 0から間隔ごとのフレーム番号を集める
#     2: 末尾フレーム（frame_count - 1）を必ず加える
#     3: 重複を除いて昇順のタプルにする
#   ]
#   引数: [
#     frame_count: フレームの枚数（1以上）
#     interval: キーフレームを置く間隔（フレーム数、1以上）
#   ]
#   戻り値: [重複なし・昇順のキーフレーム番号のタプル]
# }
def _keyframe_indices(frame_count: int, interval: int) -> tuple[int, ...]:
    indices = set(range(0, frame_count, interval))
    indices.add(frame_count - 1)
    return tuple(sorted(indices))


# {
#   責務: [plan_animation_frames: 長さ・fps・キーフレーム間隔から、同じ入力に対して常に同じフレーム列計画を作る]
#   処理: [
#     1: 入力を検証する
#     2: 長さ×fpsを0.5切り上げして枚数を決める（最低1枚）
#     3: 各フレームの時刻を i/fps（Fraction）で求める
#     4: 一定間隔と末尾フレームからキーフレーム位置を決める
#     5: 計画を返す
#   ]
#   引数: [
#     request: 長さ・fps・キーフレーム間隔を持つ入力
#   ]
#   戻り値: [枚数・時刻・キーフレーム位置を持つ AnimationFramePlan]
#   エラー: [ValueError: 入力が許容範囲外、または型が不正な場合]
#   補足: [生成モデルやGPUは呼ばない。副作用はない]
# }
def plan_animation_frames(request: AnimationFramePlanRequest) -> AnimationFramePlan:
    _validate_request(request)
    duration = _exact_fraction(request.duration_seconds, "duration_seconds")
    frame_count = max(1, _round_half_up(duration * request.fps))
    frame_times = tuple(Fraction(index, request.fps) for index in range(frame_count))
    keyframes = _keyframe_indices(frame_count, request.keyframe_interval)
    return AnimationFramePlan(
        fps=request.fps,
        frame_count=frame_count,
        frame_times=frame_times,
        keyframe_indices=keyframes,
        keyframe_interval=request.keyframe_interval,
    )
