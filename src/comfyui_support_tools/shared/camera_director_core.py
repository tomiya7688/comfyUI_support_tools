from __future__ import annotations

import math
from bisect import bisect_left, insort
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

# 構図の種類（Framing Planner の出力語彙）
FRAMING_FULL_BODY = "full_body"
FRAMING_MEDIUM = "medium"
FRAMING_CLOSE_UP = "close_up"
FRAMING_FACE = "face"
FRAMING_GROUP = "group"
FRAMING_WIDE_STAGE = "wide_stage"

# カメラスタイルのプリセット名
STYLE_IDOL = "idol"
STYLE_CINEMATIC = "cinematic"
STYLE_ENERGETIC = "energetic"
STYLE_CUTE = "cute"
STYLE_CALM = "calm"
STYLE_DRAMATIC = "dramatic"
STYLE_STAGE_FIXED = "stage-fixed"
STYLE_CLOSE_UP_HEAVY = "close-up-heavy"
STYLE_WIDE_SHOT_HEAVY = "wide-shot-heavy"

# スタイル名から基本構図への対応（重要区間・人数による補正前の値）
STYLE_BASE_FRAMING: dict[str, str] = {
    STYLE_IDOL: FRAMING_MEDIUM,
    STYLE_CINEMATIC: FRAMING_MEDIUM,
    STYLE_ENERGETIC: FRAMING_FULL_BODY,
    STYLE_CUTE: FRAMING_MEDIUM,
    STYLE_CALM: FRAMING_FULL_BODY,
    STYLE_DRAMATIC: FRAMING_CLOSE_UP,
    STYLE_STAGE_FIXED: FRAMING_WIDE_STAGE,
    STYLE_CLOSE_UP_HEAVY: FRAMING_CLOSE_UP,
    STYLE_WIDE_SHOT_HEAVY: FRAMING_WIDE_STAGE,
}

# 強度がこの値以上で重要な単独被写体の区間は顔寄りにする
FACE_INTENSITY_THRESHOLD = 0.8
# 強度がこの値未満の近接構図は中景へ下げる
LOW_INTENSITY_THRESHOLD = 0.3
# この人数以上は群れ構図にする
GROUP_SUBJECT_MIN = 3


# {
# 責務: [ Section: 区間分割の結果となる連続したフレーム範囲 ]
# フィールド: [ start: 開始フレーム（含む）, end: 終了フレーム（含まない）, mean_level: 区間内の入力値の平均 ]
# 処理: [ 1: 生成時に値を保持する（検証は分割関数側で行う） ]
# }
@dataclass(frozen=True)
class Section:
    start: int
    end: int
    mean_level: float


# {
# 責務: [ _is_plain_int: 値がboolでない整数かを判定する ]
# 処理: [ 1: 整数型かを確認する, 2: boolを除外する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ bool: 整数ならTrue ]
# }
def _is_plain_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# {
# 責務: [ _is_plain_number: 値がbool以外の有限な実数かを判定する ]
# 処理: [ 1: int/floatかを確認する, 2: boolを除外する, 3: float変換できる範囲かを確認する（巨大な整数は範囲外として扱う）, 4: 有限値かを確認する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ bool: 有限な実数ならTrue ]
# }
def _is_plain_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        # float に変換できない巨大な整数は有限な実数として扱わない
        return False


# {
# 責務: [ _validate_split_args: 区間分割の入力値を検証する ]
# 処理: [ 1: 各入力値が有限な非負の数かを確認しながら累積和を求める, 2: 累積和が有限に収まるかを確認する, 3: 最小長が1以上の整数かを確認する, 4: 最大長が最小長の2倍以上の整数かを確認する, 5: 変化閾値が非負の有限値かを確認する ]
# 引数: [ levels: フレームごとの非負の数値列, min_frames: 区間の最小フレーム数, max_frames: 区間の最大フレーム数, change_threshold: 区間境界とみなす変化量の下限 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 値が不正な場合、または累積和が有限な浮動小数点数の範囲を超える場合 ]
# 補足: [ max_framesを2×min_frames以上に限るのは、強制分割後の全区間が最小長を満たすための条件。非負の値の累積和が有限なら、窓平均や区間平均の途中計算もすべて有限に収まる ]
# }
def _validate_split_args(
    levels: Sequence[float],
    min_frames: int,
    max_frames: int,
    change_threshold: float,
) -> None:
    total = 0.0
    for index, value in enumerate(levels):
        if not _is_plain_number(value) or value < 0:
            raise ValueError(f"levels[{index}]は有限な非負の数で指定してください: {value}")
        total += float(value)
    if not math.isfinite(total):
        raise ValueError("levelsの累積和が有限な浮動小数点数の範囲を超えています")
    if not _is_plain_int(min_frames) or min_frames < 1:
        raise ValueError(f"min_framesは1以上の整数で指定してください: {min_frames}")
    if not _is_plain_int(max_frames) or max_frames < 2 * min_frames:
        raise ValueError(f"max_framesは2×min_frames以上の整数で指定してください: {max_frames}")
    if not _is_plain_number(change_threshold) or change_threshold < 0:
        raise ValueError(f"change_thresholdは非負の有限値で指定してください: {change_threshold}")


# {
# 責務: [ _window_change_scores: 各候補位置について左右の窓平均の差（変化量）を求める ]
# 処理: [ 1: 累積和を作る, 2: 候補位置ごとに左窓と右窓の平均を求める, 3: 差の絶対値を変化量として記録する ]
# 引数: [ levels: フレームごとの数値列, window: 左右それぞれの窓幅 ]
# 戻り値: [ dict[int, float]: 候補位置（新区間の開始フレーム）から変化量への対応 ]
# 補足: [ 候補位置は window 以上 len(levels)-window 以下の範囲に限る ]
# }
def _window_change_scores(levels: Sequence[float], window: int) -> dict[int, float]:
    prefix = [0.0]
    for value in levels:
        prefix.append(prefix[-1] + float(value))
    scores: dict[int, float] = {}
    for position in range(window, len(levels) - window + 1):
        left_mean = (prefix[position] - prefix[position - window]) / window
        right_mean = (prefix[position + window] - prefix[position]) / window
        scores[position] = abs(right_mean - left_mean)
    return scores


# {
# 責務: [ _local_maxima: 閾値以上かつ±window内で最大の変化量を持つ候補を抽出する ]
# 処理: [ 1: 変化量が0より大きく閾値以上の候補に絞る, 2: ±window内に自分より大きい値、または同値で前側の値がないかを確認する ]
# 引数: [ scores: 候補位置から変化量への対応, window: 極大判定の範囲, change_threshold: 変化量の下限 ]
# 戻り値: [ list[tuple[int, float]]: 極大と判定された (候補位置, 変化量) の列 ]
# }
def _local_maxima(
    scores: dict[int, float],
    window: int,
    change_threshold: float,
) -> list[tuple[int, float]]:
    peaks: list[tuple[int, float]] = []
    for position, score in scores.items():
        # 変化が無い候補（0）は境界にしない
        if score <= 0 or score < change_threshold:
            continue
        is_peak = True
        for other in range(position - window, position + window + 1):
            other_score = scores.get(other)
            if other == position or other_score is None:
                continue
            # 同値は先に出現した候補を優先する
            if other_score > score or (other_score == score and other < position):
                is_peak = False
                break
        if is_peak:
            peaks.append((position, score))
    return peaks


# {
# 責務: [ _accept_cuts: 変化量の大きい候補から、最小長を守れる範囲で境界を採用する ]
# 処理: [ 1: 変化量の大きい順（同値は位置の小さい順）に並べる, 2: 採用済みの境界（0とnを含む）の前後との距離を確認する, 3: 最小長を満たす候補だけ採用する ]
# 引数: [ candidates: (候補位置, 変化量) の列, total: 全フレーム数, min_frames: 区間の最小フレーム数 ]
# 戻り値: [ list[int]: 昇順の境界位置（0とtotalを含む） ]
# }
def _accept_cuts(
    candidates: list[tuple[int, float]],
    total: int,
    min_frames: int,
) -> list[int]:
    ordered = sorted(candidates, key=lambda item: (-item[1], item[0]))
    accepted = [0, total]
    for position, _ in ordered:
        index = bisect_left(accepted, position)
        previous_boundary = accepted[index - 1]
        next_boundary = accepted[index]
        if position - previous_boundary >= min_frames and next_boundary - position >= min_frames:
            insort(accepted, position)
    return accepted


# {
# 責務: [ _split_long_gaps: 最大長を超える区間を等分の境界で分割する ]
# 処理: [ 1: 隣接する境界の長さを確認する, 2: 最大長を超える場合は必要数（ceil）に分けて等間隔に境界を追加する, 3: 境界を昇順で返す ]
# 引数: [ boundaries: 昇順の境界位置（0と全長を含む）, max_frames: 区間の最大フレーム数 ]
# 戻り値: [ list[int]: 最大長以下の区間になるよう追加された昇順の境界位置 ]
# 補足: [ 分割後の各区間は max_frames/2 より長いため、min_frames 以上を満たす ]
# }
def _split_long_gaps(boundaries: list[int], max_frames: int) -> list[int]:
    result = [boundaries[0]]
    for start, end in pairwise(boundaries):
        length = end - start
        if length > max_frames:
            # 必要な区間数（切り上げ）に等分する
            pieces = -(-length // max_frames)
            for piece in range(1, pieces):
                result.append(start + (piece * length) // pieces)
        result.append(end)
    return result


# {
# 責務: [ split_sections: フレームごとの非負の数値列（動きの強さ等）から、最小長・最大長を守る連続区間へ分割する ]
# 処理: [ 1: 入力を検証する, 2: 左右の窓平均の差で境界候補を求める, 3: 極大の候補を変化量の大きい順に最小長を守って採用する, 4: 最大長を超える区間を等分して補う, 5: 各区間の平均値を付けて返す ]
# 引数: [ levels: フレームごとの非負の数値列, min_frames: 区間の最小フレーム数（1以上）, max_frames: 区間の最大フレーム数（2×min_frames以上）, change_threshold: 境界とみなす変化量の下限（非負） ]
# 戻り値: [ list[Section]: 0から全長までを隙間なく覆う昇順の区間列。入力が空なら空リスト ]
# エラー: [ ValueError: 引数が不正な場合 ]
# 補足: [ 全長が min_frames 未満なら1区間にまとめる。同じ入力には常に同じ結果を返す（乱数・時刻を使わない） ]
# }
def split_sections(
    levels: Sequence[float],
    min_frames: int,
    max_frames: int,
    change_threshold: float,
) -> list[Section]:
    _validate_split_args(levels, min_frames, max_frames, change_threshold)
    total = len(levels)
    if total == 0:
        return []
    # 両側の窓が取れない場合は候補が無く、最大長による強制分割だけになる
    if total >= 2 * min_frames:
        scores = _window_change_scores(levels, min_frames)
        peaks = _local_maxima(scores, min_frames, change_threshold)
        accepted = _accept_cuts(peaks, total, min_frames)
    else:
        accepted = [0, total]
    boundaries = _split_long_gaps(accepted, max_frames)
    sections: list[Section] = []
    for start, end in pairwise(boundaries):
        mean_level = sum(float(value) for value in levels[start:end]) / (end - start)
        sections.append(Section(start=start, end=end, mean_level=mean_level))
    return sections


# {
# 責務: [ _is_style_name: スタイル名が既定のプリセットに含まれるかを判定する ]
# 処理: [ 1: 文字列かを確認する, 2: 基本構図の対応表に含まれるかを確認する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ bool: 既定のスタイル名ならTrue ]
# }
def _is_style_name(value: object) -> bool:
    return isinstance(value, str) and value in STYLE_BASE_FRAMING


# {
# 責務: [ decide_framing: 区間の強度・人数・重要度とスタイルから構図を1つ決める ]
# 処理: [ 1: 引数を検証する, 2: 固定カメラのスタイルは広域構図にする, 3: 3人以上は群れ構図にする, 4: 重要区間は基本構図を近接側へ上げる（複数人は中景、広域は全身にする）, 5: 重要でない区間は近接構図を人数・強度に応じて中景へ下げる, 6: それ以外は基本構図を返す ]
# 引数: [ style: カメラスタイル名, intensity: 区間の強度（0から1）, subject_count: 区間内の被写体人数（1以上）, is_key: 重要区間（サビ等）かどうか ]
# 戻り値: [ str: 構図の種類（FRAMING_* のいずれか） ]
# エラー: [ ValueError: 引数が不正な場合 ]
# 補足: [ 枠内維持（被写体の見切れ）の検証は後続段階の責務で、ここでは扱わない ]
# }
def decide_framing(
    style: str,
    intensity: float,
    subject_count: int,
    is_key: bool,
) -> str:
    if not _is_style_name(style):
        raise ValueError(f"未知のカメラスタイルです: {style}")
    if not _is_plain_number(intensity) or not 0 <= intensity <= 1:
        raise ValueError(f"intensityは0〜1の有限値で指定してください: {intensity}")
    if not _is_plain_int(subject_count) or subject_count < 1:
        raise ValueError(f"subject_countは1以上の整数で指定してください: {subject_count}")
    if not isinstance(is_key, bool):
        raise ValueError(f"is_keyはboolで指定してください: {is_key}")

    base = STYLE_BASE_FRAMING[style]
    # 固定カメラは区間によらず構図を変えない
    if style == STYLE_STAGE_FIXED:
        return FRAMING_WIDE_STAGE
    if subject_count >= GROUP_SUBJECT_MIN:
        return FRAMING_GROUP
    if is_key:
        # 広域スタイルの重要区間は全身で見せる
        if base == FRAMING_WIDE_STAGE:
            return FRAMING_FULL_BODY
        # 2人以上は近接にすると枠から外れるため中景にする
        if subject_count >= 2:
            return FRAMING_MEDIUM
        if intensity >= FACE_INTENSITY_THRESHOLD:
            return FRAMING_FACE
        return FRAMING_CLOSE_UP
    # 重要でない区間の近接構図は、複数人または弱い動きなら中景へ下げる
    if base == FRAMING_CLOSE_UP and subject_count >= 2:
        return FRAMING_MEDIUM
    if base == FRAMING_CLOSE_UP and intensity < LOW_INTENSITY_THRESHOLD:
        return FRAMING_MEDIUM
    return base
