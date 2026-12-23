"""楽曲の区間（section）分割と、振付セグメントの並びを決める純粋ロジック。

区間ごとの小節数と拍格子から、各区間の開始・終了フレームを決める。
同じラベルの区間（例: 繰り返される chorus）は、最初の出現と同じ動きを再利用する。
動きの割当ては、出現順と動きパレットの順番だけで決まる決定的な計算にする。
生成モデルや音声解析は呼ばず、動きの中身（骨の回転など）も扱わない。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from comfyui_support_tools.shared.music_dance.timing import (
    BeatGrid,
    bar_start_frame,
    validate_fps,
)

# 区間1つの小節数の上限。極端に長い区間は分割して扱う想定のため上限を設ける。
MAX_BARS_PER_SECTION = 256


# {
#   責務: [SectionSpec: 楽曲の区間（ラベルと小節数）を表す]
#   フィールド: [
#     label: 区間の種類を表す名前（例: intro, verse, chorus）
#     bar_count: 区間の小節数（1以上 MAX_BARS_PER_SECTION 以下）
#   ]
#   処理: [1: 生成直後にラベルと小節数の型・範囲を検証する]
#   エラー: [ValueError: ラベルが空、または小節数が不正な場合]
# }
@dataclass(frozen=True)
class SectionSpec:
    label: str
    bar_count: int

    # {
    #   責務: [__post_init__: 区間の値の型と範囲を検証する]
    #   処理: [
    #     1: labelが空でない文字列か検証する
    #     2: bar_countが整数で1以上 MAX_BARS_PER_SECTION 以下か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("label は空でない文字列で指定してください")
        if isinstance(self.bar_count, bool) or not isinstance(self.bar_count, int):
            raise ValueError("bar_count は整数で指定してください")
        if not 1 <= self.bar_count <= MAX_BARS_PER_SECTION:
            raise ValueError(f"bar_count は 1 以上 {MAX_BARS_PER_SECTION} 以下で指定してください")


# {
#   責務: [ChoreographySegment: 1つの区間に割り当てた振付セグメント（動きと開始・終了フレーム）を表す]
#   フィールド: [
#     section_label: 対応する区間のラベル
#     occurrence: 同じラベルの区間の何回目の出現か（1始まり）
#     movement: 割り当てた動きの名前（動きパレットの要素）
#     start_frame: セグメントの開始フレーム（含む）
#     end_frame: セグメントの終了フレーム（含まない）
#     reuses_motif: 同じラベルの先の出現と同じ動きを再利用したか
#   ]
#   処理: [1: 開始・終了フレームから長さ（フレーム数）を返す]
#   補足: [end_frame は次のセグメントの start_frame と一致し、隙間や重なりを作らない]
# }
@dataclass(frozen=True)
class ChoreographySegment:
    section_label: str
    occurrence: int
    movement: str
    start_frame: int
    end_frame: int
    reuses_motif: bool

    # {
    #   責務: [frame_count: セグメントのフレーム数を返す]
    #   処理: [1: 終了フレームから開始フレームを引いた値を返す]
    #   引数: []
    #   戻り値: [セグメントのフレーム数]
    # }
    @property
    def frame_count(self) -> int:
        return self.end_frame - self.start_frame


# {
#   責務: [ChoreographySequence: 楽曲全体の振付セグメント列と総フレーム数を表す]
#   フィールド: [
#     fps: フレームレート
#     total_frames: 全セグメントの終了フレーム（曲頭の小節から最後の区間の終わりまで）
#     segments: 曲順に並んだ振付セグメント
#   ]
#   処理: [1: 区間ラベルごとの動きの対応を返す]
#   補足: [同じラベルの区間は同じ動きを使うため、繰り返しの一貫性を保てる]
# }
@dataclass(frozen=True)
class ChoreographySequence:
    fps: int
    total_frames: int
    segments: tuple[ChoreographySegment, ...]

    # {
    #   責務: [movement_by_label: 区間ラベルと割り当てた動きの対応を返す]
    #   処理: [
    #     1: セグメントを曲順に見て、ラベルごとに最初に割り当てた動きを記録する
    #     2: 同じラベルは2回目以降も最初の動きを返す
    #   ]
    #   引数: []
    #   戻り値: [区間ラベルから動き名への辞書]
    # }
    def movement_by_label(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for segment in self.segments:
            # 最初に出現したラベルの動きだけを採用する（再利用されたセグメントと同じ動き）
            mapping.setdefault(segment.section_label, segment.movement)
        return mapping


# {
#   責務: [_validate_palette: 動きパレットが空でなく重複のない文字列の列か検証する]
#   処理: [
#     1: パレットが空でないか検証する
#     2: 各要素が空でない文字列か検証する
#     3: 同じ動き名が重複していないか検証する
#   ]
#   引数: [movement_palette: 割当候補の動き名の列]
#   戻り値: [検証済みの動き名のタプル]
#   エラー: [ValueError: 空、非文字列・空文字の要素、または重複がある場合]
# }
def _validate_palette(movement_palette: Sequence[str]) -> tuple[str, ...]:
    palette = tuple(movement_palette)
    if not palette:
        raise ValueError("movement_palette は1つ以上の動きを含めてください")
    for movement in palette:
        if not isinstance(movement, str) or not movement.strip():
            raise ValueError("movement_palette の要素は空でない文字列で指定してください")
    if len(set(palette)) != len(palette):
        raise ValueError("movement_palette に同じ動き名を重複させないでください")
    return palette


# {
#   責務: [build_choreography_sequence: 区間列を拍格子に合わせてフレームへ配置し、動きを割り当てる]
#   処理: [
#     1: fpsと動きパレットを検証する
#     2: 区間を曲順に並べ、小節の開始フレームから区間の開始・終了フレームを求める
#     3: 初出のラベルへパレットの順に動きを割り当て、同じラベルの再出現は最初の動きを再利用する
#     4: 長さ0のセグメントが出来ていないか検証する
#   ]
#   引数: [
#     sections: 曲順に並んだ区間の列（SectionSpec）
#     grid: 楽曲の拍格子（BeatGrid）
#     fps: フレームレート
#     movement_palette: 割り当て候補の動き名の列（出現順に循環して使う）
#   ]
#   戻り値: [全区間を隙間なく並べた ChoreographySequence]
#   エラー: [
#     ValueError: 区間が空、fpsや動きパレットが不正、またはfps・BPMが低すぎて
#     セグメントが0フレームになる場合
#   ]
# }
def build_choreography_sequence(
    sections: Sequence[SectionSpec],
    grid: BeatGrid,
    fps: int,
    movement_palette: Sequence[str],
) -> ChoreographySequence:
    validate_fps(fps)
    palette = _validate_palette(movement_palette)
    section_list = tuple(sections)
    if not section_list:
        raise ValueError("sections は1つ以上の区間を含めてください")

    # 初出のラベルに、出現順でパレットを循環させて動きを割り当てる
    movement_by_label: dict[str, str] = {}
    occurrence_by_label: dict[str, int] = {}
    segments: list[ChoreographySegment] = []
    cursor_bar = 0
    for spec in section_list:
        if not isinstance(spec, SectionSpec):
            raise ValueError("sections の要素は SectionSpec で指定してください")
        label = spec.label
        if label not in movement_by_label:
            # 初出の区間数に応じて、パレットを循環して動きを選ぶ
            movement_by_label[label] = palette[len(movement_by_label) % len(palette)]
        occurrence_by_label[label] = occurrence_by_label.get(label, 0) + 1

        start_frame = bar_start_frame(grid, cursor_bar, fps)
        cursor_bar += spec.bar_count
        end_frame = bar_start_frame(grid, cursor_bar, fps)
        segment = ChoreographySegment(
            section_label=label,
            occurrence=occurrence_by_label[label],
            movement=movement_by_label[label],
            start_frame=start_frame,
            end_frame=end_frame,
            reuses_motif=occurrence_by_label[label] > 1,
        )
        # 0フレームの区間は振付として再生できないため、設定の見直しを求める
        if segment.frame_count < 1:
            raise ValueError(
                f"区間 {label!r} が 0 フレームになりました。fps または bpm を見直してください"
            )
        segments.append(segment)

    total_frames = bar_start_frame(grid, cursor_bar, fps)
    return ChoreographySequence(
        fps=fps,
        total_frames=total_frames,
        segments=tuple(segments),
    )
