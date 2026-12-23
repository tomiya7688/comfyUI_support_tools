from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .sprite_sheet_layout import (
    SpriteSheetSpec,
    direction_names,
    validate_frame_count,
)

# 1フレームあたりの表示時間の最小値（ミリ秒）
MIN_FRAME_DURATION_MS = 1
# 1動作の総表示時間の最大値（ミリ秒）
MAX_ACTION_DURATION_MS = 60_000


# {
# 責務: [ FrameTiming: 1動作内の1フレームの表示時間と開始時刻を保持する不変の値 ]
# フィールド: [ frame_index: 動作内のフレーム番号（0始まり）, duration_ms: フレームの表示時間（ミリ秒）, start_ms: 動作の先頭からの開始時刻（ミリ秒） ]
# 処理: [ 1: 保持する値をそのまま提供する ]
# 補足: [ start_msは先頭フレームから直前までの表示時間の合計に一致する ]
# }
@dataclass(frozen=True)
class FrameTiming:
    frame_index: int
    duration_ms: int
    start_ms: int


# {
# 責務: [ ActionTimeline: 1動作の総表示時間と、フレームごとの時間配分の列を保持する不変の結果 ]
# フィールド: [ action: 動作種別, total_ms: 動作の総表示時間（ミリ秒）, frames: フレーム順のFrameTimingの列 ]
# 処理: [ 1: 保持する値をそのまま提供する ]
# 補足: [ framesの表示時間の合計は必ずtotal_msに一致する ]
# }
@dataclass(frozen=True)
class ActionTimeline:
    action: str
    total_ms: int
    frames: tuple[FrameTiming, ...]


# {
# 責務: [ validate_total_duration_ms: 動作の総表示時間が整数で、全フレームへ最小時間ずつ配れる範囲かを検証する ]
# 処理: [ 1: boolでない整数かを確認する, 2: フレーム数ぶんの最小時間以上かを確認する, 3: 最大値以下かを確認する ]
# 引数: [ total_ms: 動作の総表示時間（ミリ秒）, frame_count: 1動作あたりのフレーム数 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 型が不正、または範囲外の場合 ]
# }
def validate_total_duration_ms(total_ms: int, frame_count: int) -> None:
    if isinstance(total_ms, bool) or not isinstance(total_ms, int):
        raise ValueError("総表示時間は整数（ミリ秒）で指定してください")
    minimum = frame_count * MIN_FRAME_DURATION_MS
    if not minimum <= total_ms <= MAX_ACTION_DURATION_MS:
        raise ValueError(
            f"総表示時間は{minimum}〜{MAX_ACTION_DURATION_MS}ミリ秒で指定してください: {total_ms}"
        )


# {
# 責務: [ distribute_frame_durations: 総表示時間を全フレームへ差が1ms以内になるように配分する ]
# 処理: [ 1: フレーム数と総時間を検証する, 2: 総時間をフレーム数で割った商を各フレームの基本時間にする, 3: 余りの1msを先頭のフレームから1つずつ加える ]
# 引数: [ frame_count: 1動作あたりのフレーム数, total_ms: 動作の総表示時間（ミリ秒） ]
# 戻り値: [ tuple[int, ...]: フレーム順の表示時間（合計はtotal_msに一致する） ]
# エラー: [ ValueError: フレーム数または総時間が不正な場合 ]
# 補足: [ 乱数や時刻に依存せず、同じ入力には常に同じ配分を返す ]
# }
def distribute_frame_durations(frame_count: int, total_ms: int) -> tuple[int, ...]:
    validate_frame_count(frame_count)
    validate_total_duration_ms(total_ms, frame_count)
    base, remainder = divmod(total_ms, frame_count)
    return tuple(base + 1 if index < remainder else base for index in range(frame_count))


# {
# 責務: [ compute_action_timelines: 仕様の各動作に総表示時間を割り当て、フレームごとの時間配分を求める ]
# 処理: [ 1: 総時間の対応表に仕様の動作の過不足がないかを確認する, 2: 仕様の動作順に、各動作の総時間をフレーム数へ配分する, 3: 各フレームの開始時刻を先頭からの累計で求める ]
# 引数: [ spec: 検証済みのスプライトシート仕様, total_ms_by_action: 動作種別から総表示時間（ミリ秒）への対応表 ]
# 戻り値: [ tuple[ActionTimeline, ...]: 仕様の動作順に並んだ動作ごとの時間配分 ]
# エラー: [ ValueError: 対応表に仕様外または不足の動作がある、または総時間が不正な場合 ]
# 補足: [ 方向ごとの時間は同じ動作の全方向で共有する（方向による時間差は扱わない） ]
# }
def compute_action_timelines(
    spec: SpriteSheetSpec,
    total_ms_by_action: Mapping[str, int],
) -> tuple[ActionTimeline, ...]:
    expected = set(spec.actions)
    given = set(total_ms_by_action.keys())
    if given != expected:
        missing = sorted(expected - given)
        unexpected = sorted(given - expected)
        raise ValueError(f"総表示時間の動作が仕様と一致しません: 不足={missing}, 余分={unexpected}")
    timelines: list[ActionTimeline] = []
    for action in spec.actions:
        total_ms = total_ms_by_action[action]
        durations = distribute_frame_durations(spec.frame_count, total_ms)
        frames: list[FrameTiming] = []
        start_ms = 0
        for frame_index, duration_ms in enumerate(durations):
            frames.append(
                FrameTiming(frame_index=frame_index, duration_ms=duration_ms, start_ms=start_ms)
            )
            start_ms += duration_ms
        timelines.append(ActionTimeline(action=action, total_ms=total_ms, frames=tuple(frames)))
    return tuple(timelines)


# {
# 責務: [ expected_row_assignment: 仕様から、(動作, 方向)ごとの正規の行番号の対応表を求める ]
# 処理: [ 1: 方向名の正規の並びを取得する, 2: 動作の順に、各動作の中で方向の正規の順に行番号を連番で割り当てる ]
# 引数: [ spec: 検証済みのスプライトシート仕様 ]
# 戻り値: [ dict[tuple[str, str], int]: (動作, 方向)から行番号への対応表 ]
# 補足: [ 行番号の規則は sprite_sheet_layout.compute_sprite_sheet_layout の行順と一致する ]
# }
def expected_row_assignment(spec: SpriteSheetSpec) -> dict[tuple[str, str], int]:
    assignment: dict[tuple[str, str], int] = {}
    row = 0
    for action in spec.actions:
        for direction in direction_names(spec.direction_count):
            assignment[(action, direction)] = row
            row += 1
    return assignment


# {
# 責務: [ validate_row_assignment: 外部から与えられた(動作, 方向)→行番号の対応表が仕様と整合するかを検証する ]
# 処理: [ 1: 対応表の鍵が仕様の(動作, 方向)の組と過不足なく一致するかを確認する, 2: 行番号が整数で重複がなく0からの連番かを確認する ]
# 引数: [ spec: 検証済みのスプライトシート仕様, assignment: (動作, 方向)から行番号への対応表 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 組の過不足、行番号の型不正・重複・欠番のいずれかがある場合 ]
# 補足: [ 対応表の検証のみを行い、画像や座標は扱わない ]
# }
def validate_row_assignment(
    spec: SpriteSheetSpec, assignment: Mapping[tuple[str, str], int]
) -> None:
    expected_keys = set(expected_row_assignment(spec).keys())
    given_keys = set(assignment.keys())
    if given_keys != expected_keys:
        missing = sorted(expected_keys - given_keys)
        unexpected = sorted(given_keys - expected_keys)
        raise ValueError(f"行割り当ての組が仕様と一致しません: 不足={missing}, 余分={unexpected}")
    for key, row in assignment.items():
        if isinstance(row, bool) or not isinstance(row, int):
            raise ValueError(f"行番号は整数で指定してください: {key!r}")
    rows = list(assignment.values())
    if len(set(rows)) != len(rows):
        raise ValueError("行番号に重複があります")
    if sorted(rows) != list(range(len(rows))):
        raise ValueError("行番号は0からの連番である必要があります")
