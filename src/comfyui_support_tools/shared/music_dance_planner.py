from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from statistics import median

from src.comfyui_support_tools.shared.camera_director_core import Section, split_sections

# 強度の区分名（Choreography Planner の出力語彙）
INTENSITY_CALM = "calm"
INTENSITY_MID = "mid"
INTENSITY_HIGH = "high"

# 正規化した強度（区間平均 ÷ 全体の最大値）がこの値未満なら calm
CALM_THRESHOLD = 0.33
# 正規化した強度がこの値以上なら high、その間は mid
HIGH_THRESHOLD = 0.66

# 強度区分から動きの種類（段階1では仮のカテゴリ。後続で atomic movement に置き換える）
MOVEMENT_BY_INTENSITY: dict[str, str] = {
    INTENSITY_CALM: "sway",
    INTENSITY_MID: "step",
    INTENSITY_HIGH: "burst",
}


# {
# 責務: [ PlanSection: 振付計画の1区間（拍の範囲・時刻・強度・動きの種類・再利用する振付の番号）を保持する ]
# フィールド: [ index: 区間の通し番号（0始まり）, start_beat: 開始拍の番号（含む）, end_beat: 終了拍の番号（含まない）, start_time: 開始時刻（秒）, end_time: 終了時刻（秒）, intensity: 強度区分, movement_type: 動きの種類, motif_id: 同じ振付を再利用する区間群の代表番号 ]
# 処理: [ 1: 生成時に値を保持する（検証は計画生成側で行う） ]
# }
@dataclass(frozen=True)
class PlanSection:
    index: int
    start_beat: int
    end_beat: int
    start_time: float
    end_time: float
    intensity: str
    movement_type: str
    motif_id: int

    # {
    # 責務: [ beat_count: 区間に含まれる拍数を返す ]
    # 処理: [ 1: 終了拍から開始拍を引く ]
    # 引数: [ self: 対象の区間 ]
    # 戻り値: [ int: 拍数 ]
    # }
    @property
    def beat_count(self) -> int:
        return self.end_beat - self.start_beat


# {
# 責務: [ ChoreographyPlan: 楽曲全体の振付区間計画（BPM・総拍数・区間列）を保持する ]
# フィールド: [ bpm: 採用したBPM, beat_count: 入力の総拍数, sections: 区間の列（時系列順） ]
# 処理: [ 1: 生成時に値を保持する ]
# }
@dataclass(frozen=True)
class ChoreographyPlan:
    bpm: float
    beat_count: int
    sections: tuple[PlanSection, ...]

    # {
    # 責務: [ to_dict: 計画をJSON保存可能な辞書へ変換する ]
    # 処理: [ 1: 計画全体の値を辞書にする, 2: 区間ごとに辞書へ変換する ]
    # 引数: [ self: 変換する振付計画 ]
    # 戻り値: [ dict: キーと値が基本型だけの辞書 ]
    # }
    def to_dict(self) -> dict:
        return {
            "bpm": self.bpm,
            "beat_count": self.beat_count,
            "sections": [
                {
                    "index": section.index,
                    "start_beat": section.start_beat,
                    "end_beat": section.end_beat,
                    "start_time": section.start_time,
                    "end_time": section.end_time,
                    "intensity": section.intensity,
                    "movement_type": section.movement_type,
                    "motif_id": section.motif_id,
                }
                for section in self.sections
            ],
        }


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
# 責務: [ _validate_beats: 拍時刻列を検証する ]
# 処理: [ 1: 空でないことを確認する, 2: 各時刻が有限な非負の数かを確認する, 3: 時刻が厳密に増加しているかを確認する ]
# 引数: [ beat_times: 拍の時刻（秒）の列 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 拍が無い、値が不正、または増加していない場合 ]
# }
def _validate_beats(beat_times: Sequence[float]) -> None:
    if len(beat_times) == 0:
        raise ValueError("beat_timesは1つ以上の拍を含めてください")
    for index, value in enumerate(beat_times):
        if not _is_plain_number(value) or value < 0:
            raise ValueError(f"beat_times[{index}]は有限な非負の数で指定してください: {value}")
    for index, (previous, current) in enumerate(pairwise(beat_times)):
        if current <= previous:
            raise ValueError(
                f"beat_timesは厳密に増加する必要があります（{index + 1}番目）: {current}"
            )


# {
# 責務: [ _median_interval: 隣り合う拍の間隔の中央値を求める ]
# 処理: [ 1: 拍が2つ未満なら0.0を返す, 2: 隣接する拍の差の中央値を求める ]
# 引数: [ beat_times: 検証済みの拍時刻（秒）の列 ]
# 戻り値: [ float: 拍間隔の中央値（秒）。求められない場合は0.0 ]
# }
def _median_interval(beat_times: Sequence[float]) -> float:
    if len(beat_times) < 2:
        return 0.0
    return float(median(later - earlier for earlier, later in pairwise(beat_times)))


# {
# 責務: [ _resolve_bpm: 採用するBPMを決める（指定値を優先し、無ければ拍間隔から求める） ]
# 処理: [ 1: 指定があれば有限な正の値か確認して採用する, 2: 指定が無ければ拍間隔から求める, 3: 求められなければ例外にする ]
# 引数: [ bpm: 指定されたBPM（Noneなら推定する）, beat_times: 検証済みの拍時刻（秒）の列 ]
# 戻り値: [ float: 採用したBPM ]
# エラー: [ ValueError: BPMが不正、または推定できない場合 ]
# }
def _resolve_bpm(bpm: float | None, beat_times: Sequence[float]) -> float:
    if bpm is not None:
        if not _is_plain_number(bpm) or bpm <= 0:
            raise ValueError(f"bpmは正の有限値で指定してください: {bpm}")
        return float(bpm)
    interval = _median_interval(beat_times)
    if interval <= 0:
        raise ValueError("拍が1つだけの場合はbpmを指定してください")
    return 60.0 / interval


# {
# 責務: [ _intensity_tier: 区間の平均強度を正規化し、強度区分へ変換する ]
# 処理: [ 1: 全体の最大値が0なら calm にする, 2: 平均値を最大値で割って正規化する, 3: 閾値で区分を決める ]
# 引数: [ mean_level: 区間内の平均強度, peak: 全フレームの最大強度 ]
# 戻り値: [ str: INTENSITY_CALM / INTENSITY_MID / INTENSITY_HIGH のいずれか ]
# }
def _intensity_tier(mean_level: float, peak: float) -> str:
    if peak <= 0:
        return INTENSITY_CALM
    normalized = mean_level / peak
    if normalized < CALM_THRESHOLD:
        return INTENSITY_CALM
    if normalized >= HIGH_THRESHOLD:
        return INTENSITY_HIGH
    return INTENSITY_MID


# {
# 責務: [ plan_choreography: 拍時刻と拍ごとの強度から、区間分割・強度区分・再利用する振付番号を持つ振付区間計画を作る ]
# 処理: [ 1: 拍時刻とBPMを検証する, 2: 強度列を区間分割（camera_director_core.split_sections）する, 3: 区間ごとに開始・終了時刻を求める, 4: 平均強度から強度区分と動きの種類を決める, 5: 同じ強度区分と拍数の区間には最初の区間の番号を振付番号として割り当てる ]
# 引数: [ beat_times: 拍の時刻（秒）の列（厳密に増加）, energy: 拍ごとの非負の強度列（beat_timesと同じ長さ）, min_beats: 区間の最小拍数, max_beats: 区間の最大拍数（2×min_beats以上）, change_threshold: 区間境界とみなす強度変化量の下限, bpm: 指定するBPM（Noneなら拍間隔から推定）]
# 戻り値: [ ChoreographyPlan: 振付区間計画 ]
# エラー: [ ValueError: 入力が不正な場合（拍・強度・分割条件・BPMのいずれか） ]
# 補足: [ 終了時刻は次の拍の時刻とし、最後の区間は拍間隔の中央値を足して求める。音声解析・VMD書出し・GPUは行わない（段階1の範囲外） ]
# }
def plan_choreography(
    beat_times: Sequence[float],
    energy: Sequence[float],
    min_beats: int,
    max_beats: int,
    change_threshold: float,
    bpm: float | None = None,
) -> ChoreographyPlan:
    _validate_beats(beat_times)
    if len(energy) != len(beat_times):
        raise ValueError(
            f"energyの長さはbeat_timesと同じにしてください: {len(energy)} != {len(beat_times)}"
        )
    resolved_bpm = _resolve_bpm(bpm, beat_times)

    # 区間分割は camera_director_core の共通ロジックを使う（重複実装しない）
    raw_sections: list[Section] = split_sections(energy, min_beats, max_beats, change_threshold)
    peak = float(max(energy))
    interval = _median_interval(beat_times)
    last_index = len(beat_times) - 1

    plan_sections: list[PlanSection] = []
    # (強度区分, 拍数) → 最初に現れた区間の番号（振付の再利用に使う）
    motif_by_key: dict[tuple[str, int], int] = {}
    for position, section in enumerate(raw_sections):
        # 区間の終了時刻は次の拍の時刻、無ければ最後の拍から拍間隔だけ後ろにする
        if section.end <= last_index:
            end_time = float(beat_times[section.end])
        else:
            end_time = float(beat_times[-1]) + interval
        tier = _intensity_tier(section.mean_level, peak)
        key = (tier, section.end - section.start)
        motif_id = motif_by_key.setdefault(key, position)
        plan_sections.append(
            PlanSection(
                index=position,
                start_beat=section.start,
                end_beat=section.end,
                start_time=float(beat_times[section.start]),
                end_time=end_time,
                intensity=tier,
                movement_type=MOVEMENT_BY_INTENSITY[tier],
                motif_id=motif_id,
            )
        )
    return ChoreographyPlan(
        bpm=resolved_bpm,
        beat_count=len(beat_times),
        sections=tuple(plan_sections),
    )
