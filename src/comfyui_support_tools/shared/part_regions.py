"""パーツ（id・親id・変換・接合境界の頂点数）の辞書から、親子関係・ロック計画・交換時の接合整合を判定する純粋ロジック。

メッシュ・画像・モデル・GUI・外部コマンドは扱わず、与えられた辞書だけを入力にする。
検査は次の3つ。
(a) 親子関係の欠落と循環の検査（check_part_hierarchy）
(b) ロックされたパーツを除いた編集対象の計画（plan_editable_parts）
(c) 交換候補の接合境界頂点数と既存パーツの境界の整合（check_replacement_boundaries）
同じ入力からは必ず同じ結果を返す。結果のタプルはid順に整列する。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# パーツ辞書の値に必要なキー。transform は任意で、この段階では内容を検証しない。
REQUIRED_PART_KEYS = ("id", "parent_id", "boundary_vertex_count")


# {
#   責務: [PartSpec: 1パーツの正規化済みの値（id・親id・変換・接合境界の頂点数）を表す]
#   フィールド: [
#     part_id: パーツの識別子（空でない文字列）
#     parent_id: 親パーツの識別子。根のパーツはNone
#     transform: 変換情報。この段階では内容を解釈せず、そのまま保持する
#     boundary_vertex_count: 親との接合境界の頂点数（0以上の整数）。未定義はNone
#   ]
# }
@dataclass(frozen=True)
class PartSpec:
    part_id: str
    parent_id: str | None
    transform: Any
    boundary_vertex_count: int | None


# {
#   責務: [HierarchyReport: 親子関係の検査結果（欠落した親・循環）を表す]
#   フィールド: [
#     missing_parents: (子id, 存在しない親id) の組。id順に整列
#     cycles: 循環を構成するid列の組。各循環は最小idから始まり、id順に整列
#   ]
# }
@dataclass(frozen=True)
class HierarchyReport:
    missing_parents: tuple[tuple[str, str], ...]
    cycles: tuple[tuple[str, ...], ...]

    # {
    #   責務: [is_valid: 親子関係に欠落も循環も無いかを返す]
    #   処理: [1: 欠落した親と循環がどちらも空かを確認する]
    #   引数: []
    #   戻り値: [bool: 欠落も循環も無ければTrue]
    # }
    @property
    def is_valid(self) -> bool:
        return not self.missing_parents and not self.cycles


# {
#   責務: [EditPlan: ロックを除いた編集計画（編集対象・除外されたロック対象）を表す]
#   フィールド: [
#     editable_ids: 変更してよいパーツのid。id順に整列
#     skipped_locked_ids: 対象に含まれていたがロックされているため除いたid。id順に整列
#   ]
# }
@dataclass(frozen=True)
class EditPlan:
    editable_ids: tuple[str, ...]
    skipped_locked_ids: tuple[str, ...]


# {
#   責務: [BoundaryWarning: 交換候補の接合境界頂点数が既存パーツの境界と合わない警告を表す]
#   フィールド: [
#     part_id: 交換対象のパーツid
#     expected_vertex_count: 既存パーツの接合境界頂点数。未定義はNone
#     candidate_vertex_count: 交換候補の接合境界頂点数。未定義はNone
#   ]
# }
@dataclass(frozen=True)
class BoundaryWarning:
    part_id: str
    expected_vertex_count: int | None
    candidate_vertex_count: int | None


# {
#   責務: [_is_valid_id: 値がパーツidとして使える空でない文字列かを判定する]
#   処理: [1: 文字列であり、前後の空白を除いても空でないかを確認する]
#   引数: [value: 判定する値]
#   戻り値: [bool: パーツidとして使えればTrue]
# }
def _is_valid_id(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


# {
#   責務: [_is_vertex_count: 値が頂点数として使える0以上の整数（bool除く）かを判定する]
#   処理: [1: int型でboolではなく、0以上かを確認する]
#   引数: [value: 判定する値]
#   戻り値: [bool: 頂点数として使えればTrue]
# }
def _is_vertex_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


# {
#   責務: [_normalize_parts: パーツ辞書を検証し、id順に整列したPartSpecの辞書へ変換する]
#   処理: [
#     1: 各値が必要なキーを持つ辞書かを確認する
#     2: 値のidが辞書のキーと一致し、空でない文字列かを確認する
#     3: parent_idがNoneか空でない文字列かを確認する
#     4: boundary_vertex_countがNoneか0以上の整数かを確認する
#     5: 検証済みの値をPartSpecにまとめ、キーの順に整列した辞書を作る
#   ]
#   引数: [parts: パーツ辞書。キーはパーツid、値は REQUIRED_PART_KEYS を持つ辞書]
#   戻り値: [dict[str, PartSpec]: id順に整列した正規化済みパーツ]
#   エラー: [ValueError: 必要なキーが無い、idが不一致、または値の型・範囲が不正な場合]
# }
def _normalize_parts(parts: Mapping[str, Mapping[str, Any]]) -> dict[str, PartSpec]:
    normalized: dict[str, PartSpec] = {}
    for key in sorted(parts):
        value = parts[key]
        if not isinstance(value, Mapping):
            raise ValueError(f"パーツ {key!r} の値は辞書で指定してください")
        missing = [name for name in REQUIRED_PART_KEYS if name not in value]
        if missing:
            raise ValueError(f"パーツ {key!r} に必要なキーがありません: {missing}")
        part_id = value["id"]
        if not _is_valid_id(part_id) or part_id != key:
            raise ValueError(
                f"パーツ {key!r} の id は辞書のキーと一致する空でない文字列にしてください"
            )
        parent_id = value["parent_id"]
        if parent_id is not None and not _is_valid_id(parent_id):
            raise ValueError(f"パーツ {key!r} の parent_id はNoneか空でない文字列にしてください")
        boundary = value["boundary_vertex_count"]
        if boundary is not None and not _is_vertex_count(boundary):
            raise ValueError(
                f"パーツ {key!r} の boundary_vertex_count はNoneか0以上の整数にしてください"
            )
        normalized[key] = PartSpec(
            part_id=part_id,
            parent_id=parent_id,
            transform=value.get("transform"),
            boundary_vertex_count=boundary,
        )
    return normalized


# {
#   責務: [_normalize_cycle: 循環を最小idから始まる固定の順序に並べ直す]
#   処理: [1: 循環の要素の中で最小のidの位置を探し、そこから順に並べ直す]
#   引数: [cycle: 循環を構成するid列（親をたどった順）]
#   戻り値: [tuple[str, ...]: 最小idから始まる循環のid列]
# }
def _normalize_cycle(cycle: list[str]) -> tuple[str, ...]:
    start = cycle.index(min(cycle))
    return tuple(cycle[start:] + cycle[:start])


# {
#   責務: [_find_cycles: 親をたどって循環を全て見つける]
#   処理: [
#     1: 未確認のidを順に、親をたどる経路を作る
#     2: 経路の中に既に現れたidがあれば、そこから末尾までを循環として記録する
#     3: 既に確認済みのidや親が無いidに達したら、その経路の確認を終える
#     4: 確認済みのidを記録し、重複を除いて整列する
#   ]
#   引数: [parent_of: パーツidから親idへの対応。根はNone。存在しない親のidも含む]
#   戻り値: [tuple[tuple[str, ...], ...]: 重複を除いた循環の組。id順に整列]
# }
def _find_cycles(parent_of: Mapping[str, str | None]) -> tuple[tuple[str, ...], ...]:
    cycles: set[tuple[str, ...]] = set()
    done: set[str] = set()
    for start in sorted(parent_of):
        path: list[str] = []
        position: dict[str, int] = {}
        current: str | None = start
        while current is not None and current in parent_of and current not in done:
            if current in position:
                cycles.add(_normalize_cycle(path[position[current] :]))
                break
            position[current] = len(path)
            path.append(current)
            current = parent_of[current]
        done.update(path)
    return tuple(sorted(cycles))


# {
#   責務: [check_part_hierarchy: パーツの親子関係に欠落した親と循環が無いかを検査する]
#   処理: [
#     1: パーツ辞書を検証し、正規化する
#     2: 親idが辞書に無い子を欠落として記録する
#     3: 親をたどって循環を見つける（存在しない親には進まない）
#     4: 欠落と循環をid順に整列してHierarchyReportを返す
#   ]
#   引数: [parts: パーツ辞書。キーはパーツid、値は id・parent_id・transform・boundary_vertex_count を持つ辞書]
#   戻り値: [HierarchyReport: 欠落した親と循環の検査結果]
#   エラー: [ValueError: パーツ辞書の構造や値が不正な場合]
#   補足: [自分自身を親にしたパーツは長さ1の循環として記録する]
# }
def check_part_hierarchy(parts: Mapping[str, Mapping[str, Any]]) -> HierarchyReport:
    specs = _normalize_parts(parts)
    parent_of = {part_id: spec.parent_id for part_id, spec in specs.items()}
    missing = tuple(
        (part_id, spec.parent_id)
        for part_id, spec in specs.items()
        if spec.parent_id is not None and spec.parent_id not in specs
    )
    return HierarchyReport(
        missing_parents=missing,
        cycles=_find_cycles(parent_of),
    )


# {
#   責務: [plan_editable_parts: 指定された対象からロック済みのパーツを除き、編集対象を決める]
#   処理: [
#     1: パーツ辞書を検証し、親子関係に欠落や循環が無いことを確認する
#     2: 対象idが省略された場合は全パーツを対象にする
#     3: ロックidと対象idが辞書に存在するか確認する
#     4: 対象からロック済みのidを除き、編集対象とした
#     5: 除いたロック済みのidと編集対象をid順に整列してEditPlanを返す
#   ]
#   引数: [
#     parts: パーツ辞書。キーはパーツid、値は id・parent_id・transform・boundary_vertex_count を持つ辞書
#     locked_ids: ロックされたパーツidの集合。変更対象から必ず除く
#     requested_ids: 変更を希望するパーツidの集合。Noneなら全パーツが対象
#   ]
#   戻り値: [EditPlan: 編集対象のidと、ロックのため除いたid]
#   エラー: [
#     ValueError: 親子関係に欠落や循環がある場合、またはロックidか対象idが辞書に無い場合
#   ]
#   補足: [ロックは指定されたidだけに効き、子パーツへ自動で伝播しない]
# }
def plan_editable_parts(
    parts: Mapping[str, Mapping[str, Any]],
    locked_ids: frozenset[str] | set[str],
    requested_ids: frozenset[str] | set[str] | None = None,
) -> EditPlan:
    report = check_part_hierarchy(parts)
    if not report.is_valid:
        raise ValueError(
            f"親子関係が不正です: missing={report.missing_parents} cycles={report.cycles}"
        )
    known = set(parts)
    unknown_locked = set(locked_ids) - known
    if unknown_locked:
        raise ValueError(f"存在しないパーツがロックされています: {sorted(unknown_locked)}")
    targets = set(known) if requested_ids is None else set(requested_ids)
    unknown_requested = targets - known
    if unknown_requested:
        raise ValueError(f"存在しないパーツが指定されています: {sorted(unknown_requested)}")
    locked = set(locked_ids)
    return EditPlan(
        editable_ids=tuple(sorted(targets - locked)),
        skipped_locked_ids=tuple(sorted(targets & locked)),
    )


# {
#   責務: [check_replacement_boundaries: 交換候補の接合境界頂点数が既存パーツの境界と合うかを検査する]
#   処理: [
#     1: パーツ辞書を検証し、親子関係に欠落や循環が無いことを確認する
#     2: 交換候補の各idが辞書に存在するか、候補の頂点数が検証を通るかを確認する
#     3: 既存の境界と候補の境界を比べ、両方Noneの場合は検査対象外にする
#     4: 値が一致しない場合（Noneを含む）は警告を作る
#     5: 警告をid順に整列して返す
#   ]
#   引数: [
#     parts: パーツ辞書。キーはパーツid、値は id・parent_id・transform・boundary_vertex_count を持つ辞書
#     replacements: 交換対象のパーツidから、交換候補の接合境界頂点数への対応（Noneは未定義）
#   ]
#   戻り値: [tuple[BoundaryWarning, ...]: 境界頂点数が一致しない交換対象の警告。id順に整列。問題が無ければ空]
#   エラー: [
#     ValueError: 親子関係が不正、交換対象idが辞書に無い、または候補の頂点数が不正な場合
#   ]
#   補足: [既存境界と候補境界の比較だけを行い、メッシュの形状や実際の接合は検査しない]
# }
def check_replacement_boundaries(
    parts: Mapping[str, Mapping[str, Any]],
    replacements: Mapping[str, int | None],
) -> tuple[BoundaryWarning, ...]:
    report = check_part_hierarchy(parts)
    if not report.is_valid:
        raise ValueError(
            f"親子関係が不正です: missing={report.missing_parents} cycles={report.cycles}"
        )
    specs = _normalize_parts(parts)
    warnings: list[BoundaryWarning] = []
    for part_id in sorted(replacements):
        if part_id not in specs:
            raise ValueError(f"存在しないパーツが交換対象に指定されています: {part_id!r}")
        candidate = replacements[part_id]
        if candidate is not None and not _is_vertex_count(candidate):
            raise ValueError(f"交換候補 {part_id!r} の頂点数はNoneか0以上の整数にしてください")
        expected = specs[part_id].boundary_vertex_count
        if expected is None and candidate is None:
            continue
        if expected != candidate:
            warnings.append(
                BoundaryWarning(
                    part_id=part_id,
                    expected_vertex_count=expected,
                    candidate_vertex_count=candidate,
                )
            )
    return tuple(warnings)
