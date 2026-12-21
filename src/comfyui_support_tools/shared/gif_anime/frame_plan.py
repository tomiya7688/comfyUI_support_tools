"""Txt2GIF Anime のフレーム計画（枚数・フレームレート・ループ長・遅延・時間配分）。

生成モデルやGIF書き出しを呼ばず、決定的な整数計算だけを行う純粋ロジック。
遅延はGIFの表現単位である1/100秒（センチ秒）の整数で決める。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

# ループ方式。True Cycle は A B C ... を1周で閉じる。Ping-Pong は A B C B を往復させる。
LOOP_TRUE_CYCLE = "true_cycle"
LOOP_PING_PONG = "ping_pong"
LOOP_MODES = frozenset({LOOP_TRUE_CYCLE, LOOP_PING_PONG})

# 入力の許容範囲。GIFの遅延は1/100秒単位で、ブラウザ互換のため最小遅延が4cs以上になる25fpsを上限とする。
MIN_DURATION_SECONDS = 0.5
MAX_DURATION_SECONDS = 10.0
MIN_FPS = 1
MAX_FPS = 25
MIN_DISPLAY_FRAMES = 2
MAX_DISPLAY_FRAMES = 96
GIF_LOOP_COUNT_MAX = 65535
CENTISECONDS_PER_SECOND = 100


# {
#   責務: [GifPlanRequest: フレーム計画の入力値を保持し、範囲と組み合わせを検証する]
#   フィールド: [
#     duration_seconds: ループの目標長（秒）
#     fps: 1秒あたりの表示フレーム数
#     loop_mode: ループ方式（true_cycle / ping_pong）
#     gif_loop_count: GIFのループ回数（0は無限ループ）
#   ]
#   処理: [
#     1: 数値の型と有限性を検証する
#     2: 目標長・fps・ループ回数の範囲を検証する
#     3: ループ方式が既知の値か検証する
#   ]
#   エラー: [ValueError: 型が不正、範囲外、または未知のループ方式の場合]
# }
@dataclass(frozen=True)
class GifPlanRequest:
    duration_seconds: float
    fps: int
    loop_mode: str = LOOP_TRUE_CYCLE
    gif_loop_count: int = 0

    # {
    #   責務: [__post_init__: 生成直後に入力値の範囲と型を検証する]
    #   処理: [
    #     1: duration_secondsが有限の数値で範囲内か検証する
    #     2: fpsが整数で範囲内か検証する
    #     3: loop_modeが既知の値か検証する
    #     4: gif_loop_countが0以上の整数で上限内か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの入力が不正な場合]
    # }
    def __post_init__(self) -> None:
        if isinstance(self.duration_seconds, bool) or not isinstance(
            self.duration_seconds, (int, float)
        ):
            raise ValueError("duration_seconds は数値で指定してください")
        if not math.isfinite(self.duration_seconds):
            raise ValueError("duration_seconds は有限の数値で指定してください")
        if not MIN_DURATION_SECONDS <= self.duration_seconds <= MAX_DURATION_SECONDS:
            raise ValueError(
                f"duration_seconds は {MIN_DURATION_SECONDS} 以上 {MAX_DURATION_SECONDS} 以下で指定してください"
            )
        if isinstance(self.fps, bool) or not isinstance(self.fps, int):
            raise ValueError("fps は整数で指定してください")
        if not MIN_FPS <= self.fps <= MAX_FPS:
            raise ValueError(f"fps は {MIN_FPS} 以上 {MAX_FPS} 以下で指定してください")
        if self.loop_mode not in LOOP_MODES:
            raise ValueError(f"未知のループ方式です: {self.loop_mode!r}")
        if isinstance(self.gif_loop_count, bool) or not isinstance(self.gif_loop_count, int):
            raise ValueError("gif_loop_count は整数で指定してください")
        if not 0 <= self.gif_loop_count <= GIF_LOOP_COUNT_MAX:
            raise ValueError(
                f"gif_loop_count は 0 以上 {GIF_LOOP_COUNT_MAX} 以下で指定してください"
            )


# {
#   責務: [GifFramePlan: 生成するフレーム列と各フレームの遅延を表す]
#   フィールド: [
#     fps: 目標のフレームレート
#     loop_mode: ループ方式
#     base_frame_count: 生成が必要な静止フレームの枚数（ping_pongは往復の端を含む）
#     frame_indices: 再生順に並べた base_frame_count 内のフレーム番号
#     frame_delays_cs: 再生順の各フレームの遅延（1/100秒の整数）
#     gif_loop_count: GIFのループ回数（0は無限ループ）
#   ]
#   処理: [
#     1: 表示フレーム数（frame_indicesの長さ）を返す
#     2: ループ長（frame_delays_csの合計、1/100秒）を返す
#   ]
#   補足: [frame_delays_cs の合計が実際のループ長になり、目標長と数センチ秒ずれることがある]
# }
@dataclass(frozen=True)
class GifFramePlan:
    fps: int
    loop_mode: str
    base_frame_count: int
    frame_indices: tuple[int, ...] = field(default_factory=tuple)
    frame_delays_cs: tuple[int, ...] = field(default_factory=tuple)
    gif_loop_count: int = 0

    # {
    #   責務: [display_frame_count: 再生順の表示フレーム数を返す]
    #   処理: [1: frame_indicesの長さを返す]
    #   引数: []
    #   戻り値: [表示フレーム数]
    # }
    @property
    def display_frame_count(self) -> int:
        return len(self.frame_indices)

    # {
    #   責務: [loop_length_cs: ループ1周の長さを1/100秒単位で返す]
    #   処理: [1: frame_delays_csの合計を返す]
    #   引数: []
    #   戻り値: [ループ長（1/100秒の整数）]
    # }
    @property
    def loop_length_cs(self) -> int:
        return sum(self.frame_delays_cs)


# {
#   責務: [_round_half_up: 非負の実数を最も近い整数へ、0.5は切り上げて十進数で丸める]
#   処理: [
#     1: float は repr の文字列から Decimal に変換し、二進浮動小数の誤差を除く
#     2: Decimal の ROUND_HALF_UP で小数点以下を丸める
#     3: 丸めた値を int にして返す
#   ]
#   引数: [value: 丸める非負の実数（float・int・Decimal）]
#   戻り値: [丸めた整数]
# }
def _round_half_up(value: float | Decimal) -> int:
    decimal_value = value if isinstance(value, Decimal) else Decimal(repr(value))
    return int(decimal_value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


# {
#   責務: [_build_frame_indices: ループ方式に応じた再生順のフレーム番号を作る]
#   処理: [
#     1: true_cycleなら 0 から display_count-1 までを順に並べる
#     2: ping_pongなら 0 から k-1 までを進み、k-2 から 1 までを戻る（k は表示数の半分+1）
#   ]
#   引数: [loop_mode: ループ方式, display_count: 目標の表示フレーム数]
#   戻り値: [(生成が必要な枚数, 再生順のフレーム番号列)]
# }
def _build_frame_indices(loop_mode: str, display_count: int) -> tuple[int, tuple[int, ...]]:
    if loop_mode == LOOP_TRUE_CYCLE:
        return display_count, tuple(range(display_count))
    # ping_pong は往復で端のフレームを共有するため、表示数は偶数になる
    base_count = _round_half_up(display_count / 2) + 1
    forward = tuple(range(base_count))
    backward = tuple(range(base_count - 2, 0, -1))
    return base_count, forward + backward


# {
#   責務: [_distribute_delays: 目標のループ長を表示フレームへ整数のセンチ秒で配分する]
#   処理: [
#     1: 目標のループ長（センチ秒）を四捨五入で求める
#     2: 各フレームの境界を整数演算で求め、差分を遅延とする
#     3: 差分の合計がループ長と一致するため、誤差は累積しない
#   ]
#   引数: [fps: フレームレート, frame_count: 表示フレーム数]
#   戻り値: [各フレームの遅延（1/100秒の整数）のtuple]
# }
def _distribute_delays(fps: int, frame_count: int) -> tuple[int, ...]:
    total_cs = (frame_count * CENTISECONDS_PER_SECOND + fps // 2) // fps
    boundaries = [
        (index * total_cs * 2 + frame_count) // (2 * frame_count)
        for index in range(frame_count + 1)
    ]
    return tuple(boundaries[index + 1] - boundaries[index] for index in range(frame_count))


# {
#   責務: [plan_gif_frames: 入力からフレーム枚数・再生順・遅延を決定し、フレーム計画を返す]
#   処理: [
#     1: 目標長とfpsから表示フレーム数を四捨五入で求める
#     2: 表示フレーム数が許容範囲内か検証する
#     3: ループ方式に応じて生成枚数と再生順を決める
#     4: 表示フレーム数に対して整数のセンチ秒で遅延を配分する
#     5: フレーム計画を組み立てて返す
#   ]
#   引数: [request: フレーム計画の入力値]
#   戻り値: [GifFramePlan: 枚数・再生順・遅延・ループ回数を含むフレーム計画]
#   エラー: [ValueError: 表示フレーム数が許容範囲外になる場合]
# }
def plan_gif_frames(request: GifPlanRequest) -> GifFramePlan:
    display_count = _round_half_up(Decimal(repr(request.duration_seconds)) * request.fps)
    if display_count < MIN_DISPLAY_FRAMES or display_count > MAX_DISPLAY_FRAMES:
        raise ValueError(
            f"表示フレーム数は {MIN_DISPLAY_FRAMES} 以上 {MAX_DISPLAY_FRAMES} 以下になるよう指定してください"
            f"（現在 {display_count} フレーム）"
        )
    base_count, frame_indices = _build_frame_indices(request.loop_mode, display_count)
    if len(frame_indices) > MAX_DISPLAY_FRAMES:
        raise ValueError(f"表示フレーム数が上限 {MAX_DISPLAY_FRAMES} を超えます")
    delays = _distribute_delays(request.fps, len(frame_indices))
    return GifFramePlan(
        fps=request.fps,
        loop_mode=request.loop_mode,
        base_frame_count=base_count,
        frame_indices=frame_indices,
        frame_delays_cs=delays,
        gif_loop_count=request.gif_loop_count,
    )
