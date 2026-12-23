"""Image Dataset Classifier の純粋な分類計画を作る（ファイルI/O・画像解析は行わない）。"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

# 分類に使える軸の正規順序。複合キーの並びと検証の基準になる。
AXIS_CHARACTER = "character"
AXIS_SITUATION = "situation"
AXIS_BACKGROUND = "background"
AXIS_STYLE = "style"
CLASSIFIER_AXES: tuple[str, ...] = (
    AXIS_CHARACTER,
    AXIS_SITUATION,
    AXIS_BACKGROUND,
    AXIS_STYLE,
)

# 複合キーで軸とラベルを区切る記号。ラベル側に含めると複合キーが曖昧になるため拒否する。
KEY_AXIS_SEPARATOR = "="
KEY_PART_SEPARATOR = "+"
_RESERVED_LABEL_CHARS = (KEY_AXIS_SEPARATOR, KEY_PART_SEPARATOR)


# {
#   責務: [
#     PlanEntry: 1枚の画像パスと、その複合分類キーの組を保持する
#   ]
#   フィールド: [
#     path: 入力画像のパス文字列
#     composite_key: 軸の順序に従って作った複合キー
#   ]
# }
@dataclass(frozen=True)
class PlanEntry:
    path: str
    composite_key: str


# {
# 責務: [ validate_axis_combination: 軸の組み合わせを検証し、正規順序のタプルを返す ]
# 処理: [ 1: 空の指定を拒否する, 2: 未知の軸を拒否する, 3: 重複した軸を拒否する, 4: CLASSIFIER_AXESの順に並べ直す ]
# 引数: [ axes: 分類に使う軸名の並び ]
# 戻り値: [ canonical_axes: 正規順序に並べた軸名のタプル ]
# エラー: [ ValueError: 空・未知の軸・重複がある場合 ]
# 補足: [ 指定順に依存しないよう正規順序へ揃えるため、同じ軸集合は常に同じキーになる ]
# }
def validate_axis_combination(axes: Iterable[str]) -> tuple[str, ...]:
    requested = tuple(axes)
    if not requested:
        raise ValueError("axis combination must not be empty")

    unknown = [axis for axis in requested if axis not in CLASSIFIER_AXES]
    if unknown:
        raise ValueError(f"unknown classifier axis: {unknown[0]!r}")

    seen: set[str] = set()
    for axis in requested:
        if axis in seen:
            raise ValueError(f"duplicate classifier axis: {axis!r}")
        seen.add(axis)

    # 正規順序へ並べ直し、指定順の違いで複合キーが変わらないようにする
    return tuple(axis for axis in CLASSIFIER_AXES if axis in seen)


# {
# 責務: [ build_composite_key: 1枚分の軸ラベルから決定的な複合キーを作る ]
# 処理: [ 1: 軸の組み合わせを検証する, 2: 各軸のラベルを取り出して空や予約記号を拒否する, 3: 正規順序で「軸=ラベル」を「+」で連結する ]
# 引数: [ labels: 軸名からラベル文字列への対応, axes: 複合キーに使う軸名の並び ]
# 戻り値: [ key: 例 character=alice+style=ink の複合キー ]
# エラー: [ ValueError: 軸の指定が不正、ラベルが無い・空・予約記号を含む場合 ]
# 補足: [ labelsに余分な軸があっても無視する ]
# }
def build_composite_key(labels: Mapping[str, str], axes: Iterable[str]) -> str:
    canonical_axes = validate_axis_combination(axes)

    parts: list[str] = []
    for axis in canonical_axes:
        if axis not in labels:
            raise ValueError(f"missing label for axis: {axis!r}")
        label = labels[axis]
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"empty label for axis: {axis!r}")
        if any(char in label for char in _RESERVED_LABEL_CHARS):
            raise ValueError(f"label contains a reserved key character: {axis!r}")
        parts.append(f"{axis}{KEY_AXIS_SEPARATOR}{label.strip()}")

    return KEY_PART_SEPARATOR.join(parts)


# {
# 責務: [ build_classification_plan: 画像ごとの軸ラベルから、パス順に安定した分類計画を作る ]
# 処理: [ 1: 軸の組み合わせを検証する, 2: パスの重複を拒否する, 3: 各画像の複合キーを作る, 4: パスの文字列比較順に並べる ]
# 引数: [ image_labels: (パス, 軸名からラベルへの対応) の列, axes: 複合キーに使う軸名の並び ]
# 戻り値: [ plan: パス順に並んだPlanEntryのタプル ]
# エラー: [ ValueError: 軸・ラベルが不正、またはパスが重複する場合 ]
# 補足: [ 同じ入力列には常に同じ出力を返す。画像の読み込みや保存は行わない ]
# }
def build_classification_plan(
    image_labels: Iterable[tuple[str, Mapping[str, str]]],
    axes: Sequence[str],
) -> tuple[PlanEntry, ...]:
    canonical_axes = validate_axis_combination(axes)

    entries: list[PlanEntry] = []
    seen_paths: set[str] = set()
    for path, labels in image_labels:
        if path in seen_paths:
            raise ValueError(f"duplicate image path: {path!r}")
        seen_paths.add(path)
        entries.append(PlanEntry(path, build_composite_key(labels, canonical_axes)))

    # 入力順に依存しないよう、パスの文字列比較で並べ替える
    return tuple(sorted(entries, key=lambda entry: entry.path))
