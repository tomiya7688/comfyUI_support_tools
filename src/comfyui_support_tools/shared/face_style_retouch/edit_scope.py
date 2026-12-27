"""Face Style Retouch の編集範囲（モード・対象顔・変更軸）を検証する純粋ロジック。

編集モードごとに変更してよい軸を決め、顔の選択方式から対象顔の番号を解決する。
本人性・表情・顔向き・視線は標準で変更対象にせず、False 指定は別Retouchへ振り分けるため拒否する。
"""

from __future__ import annotations

from dataclasses import dataclass

from .style_target import AXIS_NAMES, FaceStyleTarget

# 編集モード。線だけ・塗りだけ・情報量だけ・全体（線・塗り・媒体・時代感・情報量）を選ぶ。
EDIT_MODE_LINE_ONLY = "line_only"
EDIT_MODE_SHADING_ONLY = "shading_only"
EDIT_MODE_DENSITY_ONLY = "density_only"
EDIT_MODE_FULL = "full_face_style"
EDIT_MODES = frozenset(
    {EDIT_MODE_LINE_ONLY, EDIT_MODE_SHADING_ONLY, EDIT_MODE_DENSITY_ONLY, EDIT_MODE_FULL}
)
# 各モードで変更してよい軸。線だけモードでは塗り・媒体などは変更できない。
MODE_EDITABLE_AXES = {
    EDIT_MODE_LINE_ONLY: frozenset({"line_style"}),
    EDIT_MODE_SHADING_ONLY: frozenset({"shading_style"}),
    EDIT_MODE_DENSITY_ONLY: frozenset({"detail_density"}),
    EDIT_MODE_FULL: frozenset(AXIS_NAMES),
}

# 対象顔の選択方式。main は最大の顔、all は全顔、selected は1人、selected_group は2人以上。
FACE_SELECT_MAIN = "main"
FACE_SELECT_SELECTED = "selected"
FACE_SELECT_ALL = "all"
FACE_SELECT_GROUP = "selected_group"
FACE_SELECTIONS = frozenset(
    {FACE_SELECT_MAIN, FACE_SELECT_SELECTED, FACE_SELECT_ALL, FACE_SELECT_GROUP}
)

# 標準で必ず保持する項目。False を指定すると別Retouch（#353 等）へ振り分ける必要があるため拒否する。
HANDOFF_ONLY_FLAGS = (
    "preserve_identity",
    "preserve_expression",
    "preserve_pose",
    "preserve_gaze",
)


# {
#   責務: [ResolvedFaceEdit: 検証済みの編集範囲（変更軸・保持軸・対象顔）を表す]
#   フィールド: [
#     mode: 編集モード
#     target: 検証済みの描画スタイル目標
#     changed_axes: 変更する軸名（AXIS_NAMES の順）
#     unchanged_axes: 元画像を保持する軸名（AXIS_NAMES の順）
#     face_indices: 対象顔の番号（昇順）
#   ]
#   処理: [
#     1: 変更軸と保持軸が AXIS_NAMES を過不足なく分割していることを前提とする
#   ]
#   補足: [生成・合成は行わず、後段のバックエンド選択と合成が参照する契約データとして使う]
# }
@dataclass(frozen=True)
class ResolvedFaceEdit:
    mode: str
    target: FaceStyleTarget
    changed_axes: tuple[str, ...]
    unchanged_axes: tuple[str, ...]
    face_indices: tuple[int, ...]


# {
#   責務: [_resolve_face_indices: 顔の選択方式と顔面積から対象顔の番号を解決する]
#   処理: [
#     1: 顔面積が0件でなく、各要素が0以上の整数か検証する
#     2: 選択方式が文字列で既知の値か検証する
#     3: 手動番号の各要素が整数か検証する（集合化の前に行い、非ハッシュ値を TypeError にしない）
#     4: main / all は selected_face_ids が空であることを確認する
#     5: selected は1人、selected_group は2人以上の一意な番号か確認する
#     6: main は面積が最大の顔（同面積は番号が小さい方）を選ぶ
#     7: 解決した番号を昇順のtupleで返す
#   ]
#   引数: [
#     selection: 顔の選択方式
#     selected_face_ids: 手動で選んだ顔番号
#     face_areas: 検出順の顔面積（画素数）
#   ]
#   戻り値: [対象顔番号のtuple（昇順）]
#   エラー: [ValueError: 顔が無い、選択方式が未知、番号が不正な場合]
# }
def _resolve_face_indices(
    selection: str, selected_face_ids: tuple[int, ...], face_areas: tuple[int, ...]
) -> tuple[int, ...]:
    if not face_areas:
        raise ValueError("顔が検出されていないため対象を選べません")
    for area in face_areas:
        if isinstance(area, bool) or not isinstance(area, int) or area < 0:
            raise ValueError("顔面積は0以上の整数で指定してください")
    if not isinstance(selection, str) or selection not in FACE_SELECTIONS:
        raise ValueError(f"未知の顔選択方式です: {selection!r}")
    # 集合化や範囲照合の前に番号の型を確認する（list 等の非ハッシュ値を TypeError にしない）
    for face_id in selected_face_ids:
        if isinstance(face_id, bool) or not isinstance(face_id, int):
            raise ValueError("selected_face_ids は整数で指定してください")
    count = len(face_areas)
    if selection in (FACE_SELECT_MAIN, FACE_SELECT_ALL):
        if selected_face_ids:
            raise ValueError(f"{selection} では selected_face_ids を指定できません")
        if selection == FACE_SELECT_ALL:
            return tuple(range(count))
        # 同面積のときは先に検出された顔を選ぶ（max は最初の最大値を返す）
        return (max(range(count), key=lambda index: face_areas[index]),)
    if selection == FACE_SELECT_SELECTED and len(selected_face_ids) != 1:
        raise ValueError("selected では顔を1人だけ指定してください")
    if selection == FACE_SELECT_GROUP and len(selected_face_ids) < 2:
        raise ValueError("selected_group では顔を2人以上指定してください")
    if len(set(selected_face_ids)) != len(selected_face_ids):
        raise ValueError("selected_face_ids に重複があります")
    for face_id in selected_face_ids:
        if not 0 <= face_id < count:
            raise ValueError(f"顔番号 {face_id} は範囲外です（顔の数 {count}）")
    return tuple(sorted(selected_face_ids))


# {
#   責務: [resolve_face_edit: モード・保持方針・変更軸・対象顔を検証し、編集範囲を決める]
#   処理: [
#     1: 目標の型、モードの型と既知の値、番号・面積の容器型（tuple か list）を先に検証する
#     2: 本人性・表情・顔向き・視線の保持が False でないか検証する
#     3: 指定された変更軸が1つ以上あり、すべてモードで変更可能か検証する
#     4: 変更軸と保持軸を AXIS_NAMES の順に分ける
#     5: 顔の選択方式から対象顔の番号を解決する
#     6: 検証済みの編集範囲を返す
#   ]
#   引数: [
#     target: 描画スタイル目標
#     mode: 編集モード
#     selection: 顔の選択方式
#     selected_face_ids: 手動で選んだ顔番号（main / all では空）
#     face_areas: 検出順の顔面積（画素数）
#   ]
#   戻り値: [ResolvedFaceEdit: 検証済みの編集範囲]
#   エラー: [ValueError: モード・軸・保持方針・顔の指定のいずれかが不正な場合]
# }
def resolve_face_edit(
    target: FaceStyleTarget,
    mode: str,
    selection: str,
    selected_face_ids: tuple[int, ...],
    face_areas: tuple[int, ...],
) -> ResolvedFaceEdit:
    if not isinstance(target, FaceStyleTarget):
        raise ValueError("target は FaceStyleTarget で指定してください")
    if not isinstance(mode, str) or mode not in EDIT_MODES:
        raise ValueError(f"未知の編集モードです: {mode!r}")
    if not isinstance(selected_face_ids, (tuple, list)):
        raise ValueError("selected_face_ids は tuple か list で指定してください")
    if not isinstance(face_areas, (tuple, list)):
        raise ValueError("face_areas は tuple か list で指定してください")
    for flag in HANDOFF_ONLY_FLAGS:
        if not getattr(target, flag):
            raise ValueError(f"{flag}=False は別Retouch（#353 等）へ振り分けてください")
    specified = target.specified_axes()
    if not specified:
        raise ValueError("変更する軸が1つも指定されていません")
    editable = MODE_EDITABLE_AXES[mode]
    not_editable = [axis for axis in specified if axis not in editable]
    if not_editable:
        raise ValueError(f"{mode} では変更できない軸です: {', '.join(not_editable)}")
    changed = tuple(axis for axis in AXIS_NAMES if axis in specified)
    unchanged = tuple(axis for axis in AXIS_NAMES if axis not in specified)
    faces = _resolve_face_indices(selection, tuple(selected_face_ids), tuple(face_areas))
    return ResolvedFaceEdit(
        mode=mode,
        target=target,
        changed_axes=changed,
        unchanged_axes=unchanged,
        face_indices=faces,
    )
