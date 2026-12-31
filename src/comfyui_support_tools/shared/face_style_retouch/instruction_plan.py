"""Face Style Retouch の指示文の組み立てと、保持項目との整合検証を行う純粋ロジック。

検証済みの編集範囲（ResolvedFaceEdit）から、変更する軸と保持する項目を明示した指示文を決定的に作る。
別に与えられた指示（InstructionSpec 相当）が、変更軸・保持項目・本人性や表情の扱いと矛盾しないかを検査する。
画像・顔検出・生成モデルは呼ばず、文字列の組み立てと照合だけを行う。
"""

from __future__ import annotations

from dataclasses import dataclass

from .edit_scope import ResolvedFaceEdit
from .style_target import AXIS_NAMES

# 保持項目の名前と、FaceStyleTarget 上の保持フラグの対応。順序は指示文の並びに使う。
KEEP_ITEM_FLAGS = (
    ("identity", "preserve_identity"),
    ("expression", "preserve_expression"),
    ("pose", "preserve_pose"),
    ("gaze", "preserve_gaze"),
    ("hair", "preserve_hair"),
    ("palette", "preserve_palette"),
)
# 変更してはならない項目（本人性・表情・顔向き・視線）。指示で変更を求めた場合は別Retouchへ振り分ける。
HANDOFF_ITEMS = frozenset({"identity", "expression", "pose", "gaze"})
# 保持項目を指示文に書くときの英語の語句。検証でも同じ語句が含まれるかを確認する。
KEEP_PHRASES = {
    "identity": "the same character identity",
    "expression": "the same expression",
    "pose": "the same head pose",
    "gaze": "the same gaze",
    "hair": "the hair",
    "palette": "the original skin and palette tendency",
}
# 変更軸を指示文に書くときの英語の語句。
AXIS_LABELS = {
    "line_style": "line",
    "shading_style": "shading",
    "medium": "medium",
    "era": "era",
    "detail_density": "detail density",
}


# {
#   責務: [FaceStyleInstruction: 顔の描画スタイル編集の指示（変更軸・保持項目・本文）を表す]
#   フィールド: [
#     axis_values: 変更する軸と値の組（AXIS_NAMES の順）
#     kept_items: 保持する項目の名前（KEEP_ITEM_FLAGS の順）
#     changed_items: 指示が変更を求める項目の名前（通常は空）
#     text: バックエンドへ渡す指示文
#   ]
#   処理: [
#     1: 変更軸・保持項目・本文を保持する
#     2: 検証は verify_face_style_instruction が行う
#   ]
#   補足: [外部（自然言語の解析結果など）から作られた指示も同じ形で検証できるようにする]
# }
@dataclass(frozen=True)
class FaceStyleInstruction:
    axis_values: tuple[tuple[str, str], ...]
    kept_items: tuple[str, ...]
    changed_items: tuple[str, ...]
    text: str


# {
#   責務: [_render_text: 変更軸・保持項目・表現の強さから指示文を決定的に組み立てる]
#   処理: [
#     1: 変更軸を「語句 値」の形に並べる（値のアンダースコアは空白へ置換）
#     2: 保持項目の語句を並べ、顔以外は変えないことを明記する
#     3: 表現の強さを小数2桁で添える
#   ]
#   引数: [
#     axis_values: 変更する軸と値の組
#     kept_items: 保持する項目の名前
#     strength: 表現の強さ（0.0 から 1.0）
#   ]
#   戻り値: [組み立てた指示文]
# }
def _render_text(
    axis_values: tuple[tuple[str, str], ...], kept_items: tuple[str, ...], strength: float
) -> str:
    changes = ", ".join(
        f"{AXIS_LABELS[axis]}: {value.replace('_', ' ')}" for axis, value in axis_values
    )
    keeps = ", ".join(KEEP_PHRASES[item] for item in kept_items)
    return (
        f"Change only the face region: {changes} (strength {strength:.2f}). "
        f"Keep {keeps}. Keep everything outside the face unchanged."
    )


# {
#   責務: [build_face_style_instruction: 検証済みの編集範囲から、変更軸と保持項目を明示した指示文を作る]
#   処理: [
#     1: 変更軸が1つ以上あることを確認する
#     2: 変更軸の値を AXIS_NAMES の順に集める
#     3: 保持フラグが True の項目を KEEP_ITEM_FLAGS の順に集める
#     4: 指示文を組み立てる（changed_items は空）
#   ]
#   引数: [edit: resolve_face_edit で検証済みの編集範囲]
#   戻り値: [FaceStyleInstruction: 決定的に作られた指示]
#   エラー: [ValueError: 変更軸が空の場合]
# }
def build_face_style_instruction(edit: ResolvedFaceEdit) -> FaceStyleInstruction:
    if not edit.changed_axes:
        raise ValueError("変更軸が空のため指示文を作れません")
    axis_values = tuple(
        (axis, getattr(edit.target, axis)) for axis in AXIS_NAMES if axis in edit.changed_axes
    )
    kept = tuple(item for item, flag in KEEP_ITEM_FLAGS if getattr(edit.target, flag))
    text = _render_text(axis_values, kept, edit.target.stylization_strength)
    return FaceStyleInstruction(
        axis_values=axis_values, kept_items=kept, changed_items=(), text=text
    )


# {
#   責務: [verify_face_style_instruction: 指示が編集範囲の変更軸・保持項目と矛盾しないか検査する]
#   処理: [
#     1: 変更軸が漏れなく、余計な軸なしで指示に含まれ、値が目標と一致するか確認する
#     2: 目標で保持が必要な項目が kept_items に含まれ、本文にもその語句があるか確認する
#     3: 本人性・表情・顔向き・視線を変えると書いた指示を違反として記録する
#     4: 違反の一覧を、検査順の安定した文字列の組で返す
#   ]
#   引数: [
#     instruction: 検査する指示
#     edit: 照合元の検証済み編集範囲
#   ]
#   戻り値: [違反コードのtuple（空なら整合）。コードは axis_missing:軸名 等の形式]
# }
def verify_face_style_instruction(
    instruction: FaceStyleInstruction, edit: ResolvedFaceEdit
) -> tuple[str, ...]:
    issues: list[str] = []
    given = dict(instruction.axis_values)
    for axis in edit.changed_axes:
        if axis not in given:
            issues.append(f"axis_missing:{axis}")
        elif given[axis] != getattr(edit.target, axis):
            issues.append(f"axis_value_mismatch:{axis}")
    for axis in given:
        if axis not in edit.changed_axes:
            issues.append(f"axis_unexpected:{axis}")
    required_keep = tuple(item for item, flag in KEEP_ITEM_FLAGS if getattr(edit.target, flag))
    for item in required_keep:
        if item not in instruction.kept_items:
            issues.append(f"keep_missing:{item}")
        if KEEP_PHRASES[item] not in instruction.text:
            issues.append(f"text_missing_keep:{item}")
    for item in instruction.changed_items:
        if item in HANDOFF_ITEMS or item in required_keep:
            issues.append(f"keep_violation:{item}")
    return tuple(issues)
