"""人物ごとのVMD用骨キーフレームの検証・分離・結合（純粋ロジック）。

推定モデルや動画を使わず、人物IDを付けた骨キーフレームについて次だけを決定的に行う。
- フレーム番号と数値の検証、同一骨・同一フレームの重複検出
- フレーム番号順（同一フレームは骨名順）への並べ替え
- 人物IDごとのトラック分離と、同一人物トラックの結合
人物IDの割り当て（追跡）と姿勢推定は含まない。
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

from comfyui_support_tools.shared.motion.vmd_format import VMD_UINT32_MAX, VmdBoneFrame

# 未検証: 実 VMD（MMD 実機）での人物別書き出しの見え方は未確認。


# {
#   責務: [PersonKeyframe: 人物IDを付けた骨キーフレーム1件を表す]
#   フィールド: [person_id: 人物ID（空でない文字列）, bone_frame: 骨キーフレーム]
# }
@dataclass(frozen=True)
class PersonKeyframe:
    person_id: str
    bone_frame: VmdBoneFrame


# {
#   責務: [PersonTrack: 1人分の骨キーフレーム列を表す]
#   フィールド: [person_id: 人物ID, bone_frames: フレーム番号順に並んだ骨キーフレーム列]
# }
@dataclass(frozen=True)
class PersonTrack:
    person_id: str
    bone_frames: tuple[VmdBoneFrame, ...] = field(default_factory=tuple)


# {
#   責務: [_validate_person_id: 人物IDが空でない文字列か検証する]
#   処理: [1: 文字列か確認する 2: 空でないか確認する]
#   引数: [person_id: 検証する人物ID]
#   戻り値: []
#   エラー: [ValueError: 文字列でない、または空の場合]
# }
def _validate_person_id(person_id: str) -> None:
    if not isinstance(person_id, str) or not person_id:
        raise ValueError(f"person_id must be a non-empty str: {person_id!r}")


# {
#   責務: [_validate_bone_frame: 骨キーフレーム1件の数値とフレーム番号を検証する]
#   処理: [
#     1: フレーム番号が整数かつuint32範囲か確認する
#     2: 移動量が3要素、回転が4要素か確認する
#     3: 数値がすべて有限値か確認する
#   ]
#   引数: [frame: 検証する骨キーフレーム]
#   戻り値: []
#   エラー: [ValueError: フレーム番号・要素数・数値が不正な場合]
# }
def _validate_bone_frame(frame: VmdBoneFrame) -> None:
    label = f"bone {frame.name!r}"
    if not isinstance(frame.frame, int) or isinstance(frame.frame, bool):
        raise ValueError(f"{label} frame must be int: {frame.frame!r}")
    if not 0 <= frame.frame <= VMD_UINT32_MAX:
        raise ValueError(f"{label} frame out of uint32 range: {frame.frame}")
    if len(frame.position) != 3:
        raise ValueError(f"{label} position must have 3 values")
    if len(frame.rotation) != 4:
        raise ValueError(f"{label} rotation must have 4 values")
    for value in tuple(frame.position) + tuple(frame.rotation):
        if not math.isfinite(value):
            raise ValueError(f"{label} must contain only finite numbers")


# {
#   責務: [validate_keyframes: 骨キーフレーム列の値と重複を検証する]
#   処理: [
#     1: 各骨キーフレームのフレーム番号と数値を検証する
#     2: 同じ骨名・同じフレーム番号の組が2回出ないか確認する
#   ]
#   引数: [frames: 検証する骨キーフレームの列]
#   戻り値: []
#   エラー: [ValueError: 値が不正、または同じ骨・同じフレームが重複する場合]
#   補足: [同一内容の重複も、どの値を採るか決められないためエラーにする]
# }
def validate_keyframes(frames: Iterable[VmdBoneFrame]) -> None:
    seen: set[tuple[str, int]] = set()
    for frame in frames:
        _validate_bone_frame(frame)
        key = (frame.name, frame.frame)
        if key in seen:
            raise ValueError(f"duplicate keyframe: bone {frame.name!r} at frame {frame.frame}")
        seen.add(key)


# {
#   責務: [sort_keyframes: 骨キーフレーム列を検証してフレーム番号順に並べる]
#   処理: [
#     1: validate_keyframesで検証する
#     2: フレーム番号、同一フレームでは骨名の順に並べる
#   ]
#   引数: [frames: 並べ替える骨キーフレームの列]
#   戻り値: [フレーム番号順に並んだ骨キーフレームのtuple]
#   エラー: [ValueError: validate_keyframesの条件に合わない場合]
# }
def sort_keyframes(frames: Iterable[VmdBoneFrame]) -> tuple[VmdBoneFrame, ...]:
    items = tuple(frames)
    validate_keyframes(items)
    return tuple(sorted(items, key=lambda item: (item.frame, item.name)))


# {
#   責務: [split_by_person: 人物ID付きキーフレームを人物ごとのトラックに分ける]
#   処理: [
#     1: 人物IDを検証し、人物ごとにキーフレームをまとめる
#     2: 各人物のキーフレームをsort_keyframesで並べる
#     3: 人物IDの文字列順にPersonTrackを並べて返す
#   ]
#   引数: [keyframes: 人物ID付き骨キーフレームの列]
#   戻り値: [人物IDの昇順に並んだPersonTrackのtuple]
#   エラー: [ValueError: 人物IDが不正、または人物内で値・重複が不正な場合]
# }
def split_by_person(keyframes: Iterable[PersonKeyframe]) -> tuple[PersonTrack, ...]:
    grouped: dict[str, list[VmdBoneFrame]] = {}
    for keyframe in keyframes:
        _validate_person_id(keyframe.person_id)
        grouped.setdefault(keyframe.person_id, []).append(keyframe.bone_frame)
    return tuple(
        PersonTrack(person_id=person_id, bone_frames=sort_keyframes(grouped[person_id]))
        for person_id in sorted(grouped)
    )


# {
#   責務: [merge_person_tracks: 同一人物の複数トラックを1つに結合する]
#   処理: [
#     1: 全トラックの人物IDが同じか確認する
#     2: (骨名, フレーム番号)ごとに値を集め、同じ値の重複は1件にまとめる
#     3: 値の違う重複はエラーにし、残りをsort_keyframesで並べる
#   ]
#   引数: [tracks: 同じ人物IDを持つトラックの列]
#   戻り値: [結合したPersonTrack]
#   エラー: [ValueError: トラックが空、人物IDが混在、または同じ骨・フレームの値が衝突する場合]
# }
def merge_person_tracks(tracks: Iterable[PersonTrack]) -> PersonTrack:
    track_list = tuple(tracks)
    if not track_list:
        raise ValueError("merge_person_tracks needs at least one track")
    person_id = track_list[0].person_id
    _validate_person_id(person_id)
    merged: dict[tuple[str, int], VmdBoneFrame] = {}
    for track in track_list:
        if track.person_id != person_id:
            raise ValueError(
                f"cannot merge different persons: {person_id!r} and {track.person_id!r}"
            )
        for frame in track.bone_frames:
            key = (frame.name, frame.frame)
            existing = merged.get(key)
            if existing is None:
                merged[key] = frame
            elif existing != frame:
                raise ValueError(
                    f"conflicting keyframes: bone {frame.name!r} at frame {frame.frame}"
                )
    return PersonTrack(person_id=person_id, bone_frames=sort_keyframes(merged.values()))
