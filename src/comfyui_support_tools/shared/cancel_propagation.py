"""Long Job の cancel 要求を親から子孫へ伝播させる純粋ロジック。

I/O・スレッド・GUI を持たず、不変の親子関係と状態の辞書から
cancel すべきジョブ ID の決定的な並びを求める。
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping

# 終端状態のジョブは cancel 対象外とする。
TERMINAL_STATUSES: frozenset[str] = frozenset({"done", "cancelled", "failed"})


# {
#   責務: [
#     CancelPropagationCycleError: 親子関係に循環があり伝播順序を決められない場合の失敗を表す
#   ]
#   フィールド: [
#     なし: 例外メッセージのみを保持する（標準の例外属性を使う）
#   ]
#   補足: [
#     ValueError を継承し、呼び出し元が不正な入力として捕捉できる
#   ]
# }
class CancelPropagationCycleError(ValueError):
    """親子関係の循環を表す例外。"""


# {
#   責務: [
#     _reject_cycles: 子から親へ辿る親子関係に循環が無いことを検証する
#   ]
#   処理: [
#     1: 子ジョブを ID の文字列順に並べ、各ジョブから親を辿る
#     2: 今回の経路内で同じジョブへ戻ったら循環として例外にする
#     3: 検証済みのジョブは以後の経路で再検査しない
#   ]
#   引数: [
#     parent_by_child: 子ジョブ ID から親ジョブ ID への辞書（親がない場合は None）
#   ]
#   戻り値: [
#     None: 循環が無い場合は何も返さない
#   ]
#   エラー: [
#     CancelPropagationCycleError: 親子関係に循環がある場合
#   ]
# }
def _reject_cycles(parent_by_child: Mapping[str, str | None]) -> None:
    verified_jobs: set[str] = set()
    for start_job_id in sorted(parent_by_child):
        path: list[str] = []
        on_path: set[str] = set()
        job_id: str | None = start_job_id
        while job_id is not None and job_id not in verified_jobs:
            if job_id in on_path:
                cycle_text = " -> ".join([*path, job_id])
                raise CancelPropagationCycleError(
                    f"Cancel propagation cycle detected: {cycle_text}"
                )
            on_path.add(job_id)
            path.append(job_id)
            job_id = parent_by_child.get(job_id)
        verified_jobs.update(path)


# {
#   責務: [
#     _build_children_index: 親から直接の子の一覧を作る
#   ]
#   処理: [
#     1: 子ごとの親を走査し、親が存在する関係だけを集める
#     2: 各親の子一覧を ID の文字列順に並べる
#   ]
#   引数: [
#     parent_by_child: 子ジョブ ID から親ジョブ ID への辞書（親がない場合は None）
#   ]
#   戻り値: [
#     children_by_parent: 親ジョブ ID から直接の子ジョブ ID のタプルへの辞書
#   ]
# }
def _build_children_index(
    parent_by_child: Mapping[str, str | None],
) -> dict[str, tuple[str, ...]]:
    children_by_parent: dict[str, list[str]] = {}
    for child_job_id in sorted(parent_by_child):
        parent_job_id = parent_by_child[child_job_id]
        if parent_job_id is None:
            continue
        children_by_parent.setdefault(parent_job_id, []).append(child_job_id)
    return {
        parent_job_id: tuple(child_job_ids)
        for parent_job_id, child_job_ids in children_by_parent.items()
    }


# {
#   責務: [
#     propagate_cancel: cancel 要求をルートジョブとその全子孫へ伝播し、cancel すべきジョブ ID を返す
#   ]
#   処理: [
#     1: 親子関係全体の循環を検証し、循環があれば例外で拒否する
#     2: ルートジョブの状態が登録されていることを確認する
#     3: 子への索引を作り、ルートから幅優先で全子孫を辿る
#     4: 辿った各ジョブのうち終端状態でないものを対象に集める
#     5: 対象の ID を文字列順に並べて返す
#     終端ジョブは対象から外すが、その子孫は伝播の経路として辿る
#   ]
#   引数: [
#     root_job_id: cancel 要求を受けた親ジョブ ID
#     parent_by_child: 子ジョブ ID から親ジョブ ID への不変の辞書（親がない場合は None）
#     statuses_by_job: ジョブ ID から現在の状態文字列への不変の辞書
#   ]
#   戻り値: [
#     cancel_job_ids: cancel すべきジョブ ID の文字列順のタプル（該当がなければ空）
#   ]
#   エラー: [
#     CancelPropagationCycleError: 親子関係に循環がある場合
#     KeyError: ルートまたは辿ったジョブの状態が statuses_by_job に無い場合
#   ]
# }
def propagate_cancel(
    root_job_id: str,
    parent_by_child: Mapping[str, str | None],
    statuses_by_job: Mapping[str, str],
) -> tuple[str, ...]:
    _reject_cycles(parent_by_child)
    if root_job_id not in statuses_by_job:
        raise KeyError(f"Cancel root has no status: {root_job_id}")

    children_by_parent = _build_children_index(parent_by_child)
    visited_job_ids: set[str] = {root_job_id}
    pending_job_ids: deque[str] = deque([root_job_id])
    cancel_job_ids: list[str] = []
    while pending_job_ids:
        job_id = pending_job_ids.popleft()
        if job_id not in statuses_by_job:
            raise KeyError(f"Job has no status: {job_id}")
        if statuses_by_job[job_id] not in TERMINAL_STATUSES:
            cancel_job_ids.append(job_id)
        for child_job_id in children_by_parent.get(job_id, ()):
            if child_job_id in visited_job_ids:
                continue
            visited_job_ids.add(child_job_id)
            pending_job_ids.append(child_job_id)
    return tuple(sorted(cancel_job_ids))
