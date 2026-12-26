"""Post Process Pipeline の段階列（処理名と条件）を検証する純粋モデル。

段階名が既知か、条件が空でないか、参照（depends_on）が重複・未知・循環を含まないかを確認し、
検証済みの段階列を列の順番のまま返す。実行、GUI、ファイルI/Oは行わない。
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

# 条件なしで常に実行する段階を表す条件文字列
ALWAYS_CONDITION = "always"


# {
# 責務: [ PipelineValidationError: 段階列の検証失敗を呼び出し元へ伝える ]
# フィールド: [ なし ]
# 補足: [ ValueError を継承し、メッセージに失敗理由を含める ]
# }
class PipelineValidationError(ValueError):
    pass


# {
# 責務: [ PipelineStage: 1つの段階（処理名・実行条件・参照する前段）を不変の値として表す ]
# フィールド: [
# name: 既知の処理名（空でない文字列）
# condition: 実行条件（空でない文字列。ALWAYS_CONDITION は常に実行）
# depends_on: 条件が参照する段階名の列（validate_pipeline で未知・循環を拒否）
# ]
# 処理: [ 1: 生成時に name・condition・depends_on の要素が空でないか確認する, 2: depends_on を tuple に揃える ]
# 補足: [ 列全体の検証（重複・既知名・循環）は validate_pipeline が行う ]
# }
@dataclass(frozen=True)
class PipelineStage:
    name: str
    condition: str
    depends_on: tuple[str, ...] = ()

    # {
    # 責務: [ __post_init__: 生成直後に段階の値の型と内容が正しいことを確認する ]
    # 処理: [
    # 1: 段階名が文字列で空でないか確認する,
    # 2: 条件が文字列で空でないか確認する,
    # 3: depends_on が文字列でなく反復可能か確認し、tuple に揃える,
    # 4: 参照先の要素が文字列で空でないか確認する,
    # 5: 参照先に同じ段階名が複数ないか確認する
    # ]
    # 引数: []
    # 戻り値: []
    # エラー: [
    # PipelineValidationError: 段階名・条件・参照先の型違い（None・数値など反復不可を含む）、空、または参照先の重複
    # ]
    # }
    def __post_init__(self) -> None:
        # 文字列でない名前は strip で判定できないため、先に型を拒否する
        if not isinstance(self.name, str):
            raise PipelineValidationError("段階名は文字列である必要があります")
        # 空の段階名は実行対象を特定できないため拒否する
        if not self.name.strip():
            raise PipelineValidationError("段階名が空です")
        # 文字列でない条件は実行可否を判定できないため拒否する
        if not isinstance(self.condition, str):
            raise PipelineValidationError(f"段階 {self.name!r} の条件は文字列である必要があります")
        # 空の条件は実行可否を決められないため拒否する
        if not self.condition.strip():
            raise PipelineValidationError(f"段階 {self.name!r} の条件が空です")
        # 文字列を tuple() に渡すと1文字ずつに分割されるため、参照先の指定としては拒否する
        if isinstance(self.depends_on, str):
            raise PipelineValidationError(
                f"段階 {self.name!r} の参照先は文字列ではなく段階名の列で指定してください"
            )
        # None・数値など反復できない値は tuple() に渡せないため、TypeError ではなく検査エラーとして拒否する
        if not isinstance(self.depends_on, Iterable):
            raise PipelineValidationError(
                f"段階 {self.name!r} の参照先は段階名の列で指定してください"
            )
        # リストで渡された場合も比較可能な tuple に揃える
        object.__setattr__(self, "depends_on", tuple(self.depends_on))
        # 参照先の要素が文字列でなければ、空判定も参照解決もできないため拒否する
        if any(not isinstance(ref, str) for ref in self.depends_on):
            raise PipelineValidationError(
                f"段階 {self.name!r} の参照先は文字列である必要があります"
            )
        # 参照先の空文字は未知の段階名と同じく無効なので拒否する
        if any(not ref.strip() for ref in self.depends_on):
            raise PipelineValidationError(f"段階 {self.name!r} の参照先が空です")
        # 同じ段階への参照が複数あると意図が不明なため、重複を拒否する
        duplicates = sorted({ref for ref in self.depends_on if self.depends_on.count(ref) > 1})
        if duplicates:
            raise PipelineValidationError(
                f"段階 {self.name!r} の参照先が重複しています: {duplicates}"
            )


# {
# 責務: [ validate_pipeline: 段階列を既知の処理名・非空の条件・循環なしの参照で検証する ]
# 処理: [
# 1: 段階名の重複を拒否する,
# 2: 各段階の名前が既知の処理名か確認する,
# 3: 各段階の参照先が列の中にあるか確認する,
# 4: 参照グラフに循環がないか確認する,
# 5: 検証済みの段階を列の順番のまま返す
# ]
# 引数: [
# stages: 実行順に並んだ段階列,
# known_stage_names: 既知の処理名の集合
# ]
# 戻り値: [
# pipeline: 検証済みの段階列（入力と同じ順番）
# ]
# 副作用: [ なし ]
# エラー: [
# PipelineValidationError: 段階名の重複、未知の段階名、未知の参照、循環のいずれか
# ]
# 補足: [ 実行順は列の順で、depends_on は順番を変えない。参照先が後ろの段階でも循環しなければ受け付ける ]
# }
def validate_pipeline(
    stages: Iterable[PipelineStage], known_stage_names: Collection[str]
) -> tuple[PipelineStage, ...]:
    ordered = tuple(stages)
    known = frozenset(known_stage_names)
    names = [stage.name for stage in ordered]
    name_set = frozenset(names)

    # 同じ名前の段階は参照先を一意に決められないため拒否する
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise PipelineValidationError(f"段階名が重複しています: {duplicates}")

    for stage in ordered:
        # 既知の処理名以外は実行方法が無いため拒否する
        if stage.name not in known:
            raise PipelineValidationError(f"未知の段階名です: {stage.name!r}")
        # 列にない段階を参照しても、その結果は得られないため拒否する
        for ref in stage.depends_on:
            if ref not in name_set:
                raise PipelineValidationError(
                    f"段階 {stage.name!r} が未知の段階 {ref!r} を参照しています"
                )

    cycle = _find_cycle({stage.name: stage.depends_on for stage in ordered})
    if cycle is not None:
        raise PipelineValidationError("段階の参照が循環しています: " + " -> ".join(cycle))

    return ordered


# {
# 責務: [ _find_cycle: 参照グラフの循環を1つ探して経路を返す ]
# 処理: [
# 1: 各段階を起点に深さ優先で参照先をたどる,
# 2: 現在の経路に同じ段階が再び現れたら、その区間を循環として返す,
# 3: 循環がなければ None を返す
# ]
# 引数: [ graph: 段階名から参照先の段階名列への対応 ]
# 戻り値: [ cycle: 循環の経路（最初と最後が同じ段階名）、無ければ None ]
# 副作用: [ なし ]
# 補足: [ 参照先は graph に含まれる段階名だけを前提とする ]
# }
def _find_cycle(graph: Mapping[str, tuple[str, ...]]) -> tuple[str, ...] | None:
    finished: set[str] = set()
    for start in graph:
        cycle = _visit_for_cycle(graph, start, (), finished)
        if cycle is not None:
            return cycle
    return None


# {
# 責務: [ _visit_for_cycle: 1つの段階から参照先をたどり、循環を探す ]
# 処理: [
# 1: 現在の経路に段階があれば、その位置から末尾までを循環として返す,
# 2: 探索済みの段階は再探索せず None を返す,
# 3: 参照先を順に再帰的にたどる,
# 4: 全参照先が循環を含まなければ探索済みに加える
# ]
# 引数: [
# graph: 段階名から参照先の段階名列への対応,
# node: 現在調べる段階名,
# path: 現在の経路（起点から node の直前まで）,
# finished: 循環を含まないと確定した段階名の集合
# ]
# 戻り値: [ cycle: 循環の経路、無ければ None ]
# 副作用: [ finished に探索済みの段階名を追加する ]
# 補足: [ 経路は tuple で受け取り、再帰の途中で変更しない ]
# }
def _visit_for_cycle(
    graph: Mapping[str, tuple[str, ...]],
    node: str,
    path: tuple[str, ...],
    finished: set[str],
) -> tuple[str, ...] | None:
    if node in path:
        # 経路中の node 以降が1周する区間
        start = path.index(node)
        return (*path[start:], node)
    if node in finished:
        return None
    next_path = (*path, node)
    for ref in graph[node]:
        cycle = _visit_for_cycle(graph, ref, next_path, finished)
        if cycle is not None:
            return cycle
    finished.add(node)
    return None


__all__ = [
    "ALWAYS_CONDITION",
    "PipelineStage",
    "PipelineValidationError",
    "validate_pipeline",
]
