from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from src.comfyui_support_tools.shared.camera_director_core import (
    FRAMING_CLOSE_UP,
    FRAMING_FACE,
    FRAMING_FULL_BODY,
    FRAMING_GROUP,
    FRAMING_MEDIUM,
    FRAMING_WIDE_STAGE,
    Section,
)

# 構図ごとの「被写体の高さに対する視野の高さ」の倍率（設計値。実モデルでの確認は後続段階で行い、本段階では未確認）
FRAMING_COVERAGE: dict[str, float] = {
    FRAMING_FULL_BODY: 1.2,
    FRAMING_MEDIUM: 0.7,
    FRAMING_CLOSE_UP: 0.4,
    FRAMING_FACE: 0.2,
    FRAMING_GROUP: 1.5,
    FRAMING_WIDE_STAGE: 2.5,
}

# 数値比較で許容する相対誤差（浮動小数の丸め誤差を吸収する）
_FIT_TOLERANCE = 1e-9


# {
# 責務: [ SectionTiming: 区間の開始・終了・長さを秒で表す値 ]
# フィールド: [ start_sec: 開始時刻（秒、含む）, end_sec: 終了時刻（秒、含まない）, duration_sec: 区間の長さ（秒） ]
# 処理: [ 1: 生成時に値を保持する（検証は配分関数側で行う） ]
# }
@dataclass(frozen=True)
class SectionTiming:
    start_sec: float
    end_sec: float
    duration_sec: float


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
# 処理: [ 1: int/floatかを確認する, 2: boolを除外する, 3: 有限値かを確認する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ bool: 有限な実数ならTrue ]
# }
def _is_plain_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


# {
# 責務: [ _validate_fov: 垂直画角（度）が有効な範囲かを検証する ]
# 処理: [ 1: 有限な実数かを確認する, 2: 0より大きく180未満かを確認する ]
# 引数: [ fov_deg: 垂直画角（度） ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 画角が不正な場合 ]
# }
def _validate_fov(fov_deg: float) -> None:
    if not _is_plain_number(fov_deg) or not 0 < fov_deg < 180:
        raise ValueError(f"fov_degは0より大きく180未満の有限値で指定してください: {fov_deg}")


# {
# 責務: [ _validate_positive: 値が有限な正の実数かを検証する ]
# 処理: [ 1: 有限な実数かを確認する, 2: 0より大きいかを確認する ]
# 引数: [ value: 検証する値, name: エラー表示に使う引数名 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 値が不正な場合 ]
# }
def _validate_positive(value: float, name: str) -> None:
    if not _is_plain_number(value) or value <= 0:
        raise ValueError(f"{name}は0より大きい有限値で指定してください: {value}")


# {
# 責務: [ _validate_framing: 構図の種類が既定の語彙に含まれるかを検証する ]
# 処理: [ 1: 文字列かを確認する, 2: 構図の倍率表に含まれるかを確認する ]
# 引数: [ framing: 構図の種類 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 未知の構図の場合 ]
# }
def _validate_framing(framing: str) -> None:
    if not isinstance(framing, str) or framing not in FRAMING_COVERAGE:
        raise ValueError(f"未知の構図です: {framing}")


# {
# 責務: [ visible_height: カメラ距離と垂直画角から、その距離での視野の高さを求める ]
# 処理: [ 1: 引数を検証する, 2: 垂直画角の半分の正接を求める, 3: 距離の2倍に正接を掛けて視野の高さを返す ]
# 引数: [ distance: カメラから被写体までの距離（0より大きい）, fov_deg: 垂直画角（度）（0より大きく180未満）]
# 戻り値: [ float: 距離における視野の高さ（距離と同じ単位） ]
# エラー: [ ValueError: 引数が不正な場合 ]
# }
def visible_height(distance: float, fov_deg: float) -> float:
    _validate_positive(distance, "distance")
    _validate_fov(fov_deg)
    return 2.0 * distance * math.tan(math.radians(fov_deg) / 2.0)


# {
# 責務: [ camera_distance_for_framing: 構図に応じて被写体が視野に収まるカメラ距離を求める ]
# 処理: [ 1: 引数を検証する, 2: 構図の倍率から必要な視野の高さを求める, 3: 垂直画角から必要な距離を逆算して返す ]
# 引数: [ framing: 構図の種類（FRAMING_* のいずれか）, subject_height: 被写体の高さ（0より大きい）, fov_deg: 垂直画角（度）（0より大きく180未満）]
# 戻り値: [ float: カメラから被写体までの距離（subject_height と同じ単位） ]
# エラー: [ ValueError: 引数が不正な場合 ]
# 補足: [ 構図の倍率は FRAMING_COVERAGE の設計値を使う。視野の中心は被写体の中心に合わせる前提 ]
# }
def camera_distance_for_framing(framing: str, subject_height: float, fov_deg: float) -> float:
    _validate_framing(framing)
    _validate_positive(subject_height, "subject_height")
    _validate_fov(fov_deg)
    required_height = subject_height * FRAMING_COVERAGE[framing]
    return required_height / (2.0 * math.tan(math.radians(fov_deg) / 2.0))


# {
# 責務: [ framing_fits: 指定したカメラ距離で、構図に必要な高さの被写体が視野に収まるかを検証する ]
# 処理: [ 1: 引数を検証する, 2: 距離での視野の高さを求める, 3: 構図に必要な高さ以上かを許容誤差付きで比較する ]
# 引数: [ distance: カメラから被写体までの距離（0より大きい）, subject_height: 被写体の高さ（0より大きい）, fov_deg: 垂直画角（度）（0より大きく180未満）, framing: 構図の種類（FRAMING_* のいずれか）]
# 戻り値: [ bool: 視野の高さが必要な高さ以上ならTrue ]
# エラー: [ ValueError: 引数が不正な場合 ]
# 補足: [ 被写体が枠外に出る近すぎるカメラを検出する。遠すぎる場合は True になり、構図の大きさの一致は検証しない。横方向の画角・遮蔽・床下クリッピングは扱わず、後続段階の検証で行う ]
# }
def framing_fits(
    distance: float,
    subject_height: float,
    fov_deg: float,
    framing: str,
) -> bool:
    _validate_framing(framing)
    _validate_positive(subject_height, "subject_height")
    available = visible_height(distance, fov_deg)
    required = subject_height * FRAMING_COVERAGE[framing]
    return available >= required * (1.0 - _FIT_TOLERANCE)


# {
# 責務: [ allocate_section_timing: フレーム単位の区間列を、フレームレートに基づく秒単位の時間配分へ変換する ]
# 処理: [ 1: 引数を検証する, 2: 区間が0から全長まで隙間・重なりなく続くかを確認する, 3: 開始・終了フレームをfpsで割って秒に直す, 4: 区間ごとの長さを付けて返す ]
# 引数: [ sections: 昇順・連続の区間列（split_sections の結果）, fps: フレームレート（0より大きい）, total_frames: 全フレーム数（区間列の末尾の終了と一致が必要）]
# 戻り値: [ list[SectionTiming]: 区間ごとの秒単位の時間配分。入力が空なら空リスト ]
# エラー: [ ValueError: 区間が連続しない、全長と一致しない、またはfpsが不正な場合 ]
# 補足: [ 秒は開始フレームを fps で割って求める。区間長は終了と開始の差から求めるため、隣接区間の合計は全長と一致する ]
# }
def allocate_section_timing(
    sections: Sequence[Section],
    fps: float,
    total_frames: int,
) -> list[SectionTiming]:
    _validate_positive(fps, "fps")
    if not _is_plain_int(total_frames) or total_frames < 0:
        raise ValueError(f"total_framesは0以上の整数で指定してください: {total_frames}")
    if not sections:
        if total_frames != 0:
            raise ValueError("区間が空のとき、total_framesは0で指定してください")
        return []
    if sections[0].start != 0:
        raise ValueError("先頭の区間は0フレームから始めてください")
    for previous, current in pairwise(sections):
        if previous.end != current.start:
            raise ValueError(f"区間が連続していません: {previous.end} と {current.start}")
    for section in sections:
        if section.end <= section.start:
            raise ValueError(
                f"区間の終了は開始より後にしてください: {section.start}〜{section.end}"
            )
    if sections[-1].end != total_frames:
        raise ValueError(
            f"区間の末尾({sections[-1].end})がtotal_frames({total_frames})と一致しません"
        )
    timings: list[SectionTiming] = []
    for section in sections:
        start_sec = section.start / fps
        end_sec = section.end / fps
        timings.append(
            SectionTiming(
                start_sec=start_sec,
                end_sec=end_sec,
                duration_sec=end_sec - start_sec,
            )
        )
    return timings


# {
# 責務: [ _is_section_list_type: 値が Section の列かを判定する ]
# 処理: [ 1: 列型かを確認する, 2: 各要素がSectionかを確認する ]
# 引数: [ value: 判定する値 ]
# 戻り値: [ bool: Sectionの列ならTrue ]
# }
def _is_section_list_type(value: object) -> bool:
    return isinstance(value, Sequence) and all(isinstance(item, Section) for item in value)


# {
# 責務: [ plan_section_distances: 区間ごとの構図に対応するカメラ距離を求める ]
# 処理: [ 1: 区間と構図の個数が一致するかを確認する, 2: 各構図について camera_distance_for_framing で距離を求める, 3: 区間順に距離を並べて返す ]
# 引数: [ sections: 区間列（区間ごとの内容は距離計算に使わない）, framings: 区間ごとの構図の種類, subject_height: 被写体の高さ（0より大きい）, fov_deg: 垂直画角（度）（0より大きく180未満）]
# 戻り値: [ list[float]: 区間順のカメラ距離 ]
# エラー: [ ValueError: 引数が不正、または区間数と構図数が一致しない場合 ]
# 補足: [ 区間ごとの構図は呼び出し側が camera_director_core.decide_framing で決めた値を渡す ]
# }
def plan_section_distances(
    sections: Sequence[Section],
    framings: Sequence[str],
    subject_height: float,
    fov_deg: float,
) -> list[float]:
    if not _is_section_list_type(sections):
        raise ValueError("sectionsはSectionの列で指定してください")
    if len(sections) != len(framings):
        raise ValueError(f"区間数({len(sections)})と構図数({len(framings)})が一致しません")
    return [camera_distance_for_framing(framing, subject_height, fov_deg) for framing in framings]
