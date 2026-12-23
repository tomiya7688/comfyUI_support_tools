from __future__ import annotations

from enum import Enum


# {
#   責務: [JobState: 長時間ジョブが取り得る状態の一覧を表す]
#   フィールド: [
#     QUEUED: 投入済みで未開始の状態
#     PREPARING: 実行前準備中の状態
#     RUNNING: 実行中の状態
#     PAUSING: 一時停止へ向けて実行を止めている途中の状態
#     PAUSED: 一時停止中の状態
#     CANCELLING: 中止へ向けて実行を止めている途中の状態
#     CANCELLED: 中止済みの終端状態
#     RESUMING: 停止位置から再開している途中の状態
#     RETRYING: 失敗後に再試行している状態
#     DONE: 正常完了の終端状態
#     FAILED: 失敗終了の終端状態
#     INTERRUPTED: プロセス終了などで中断された状態（再開可能）
#   ]
# }
class JobState(Enum):
    QUEUED = "queued"
    PREPARING = "preparing"
    RUNNING = "running"
    PAUSING = "pausing"
    PAUSED = "paused"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    RESUMING = "resuming"
    RETRYING = "retrying"
    DONE = "done"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


# {
#   責務: [InvalidJobTransitionError: 許可されていない状態遷移を呼び出し元へ知らせる]
#   フィールド: [なし: 例外メッセージに遷移元と遷移先を含める]
# }
class InvalidJobTransitionError(ValueError):
    pass


# 状態ごとの許可遷移表。ここに無い遷移はすべて拒否する。
# cancelは直接cancelledへ進めず、pausing / cancelling を経由して実行側へ停止を伝播させる。
# 終端状態（done, cancelled, failed）は空集合とし、どの遷移も許可しない。
ALLOWED_JOB_TRANSITIONS: dict[JobState, frozenset[JobState]] = {
    JobState.QUEUED: frozenset({JobState.PREPARING, JobState.CANCELLING}),
    JobState.PREPARING: frozenset(
        {JobState.RUNNING, JobState.CANCELLING, JobState.FAILED, JobState.INTERRUPTED}
    ),
    JobState.RUNNING: frozenset(
        {
            JobState.PAUSING,
            JobState.CANCELLING,
            JobState.RETRYING,
            JobState.DONE,
            JobState.FAILED,
            JobState.INTERRUPTED,
        }
    ),
    JobState.PAUSING: frozenset(
        {JobState.PAUSED, JobState.CANCELLING, JobState.FAILED, JobState.INTERRUPTED}
    ),
    JobState.PAUSED: frozenset({JobState.RESUMING, JobState.CANCELLING, JobState.INTERRUPTED}),
    JobState.CANCELLING: frozenset({JobState.CANCELLED, JobState.FAILED, JobState.INTERRUPTED}),
    JobState.RESUMING: frozenset(
        {JobState.RUNNING, JobState.CANCELLING, JobState.FAILED, JobState.INTERRUPTED}
    ),
    JobState.RETRYING: frozenset(
        {JobState.RUNNING, JobState.CANCELLING, JobState.FAILED, JobState.INTERRUPTED}
    ),
    # 中断されたジョブは再開のみを許可する
    JobState.INTERRUPTED: frozenset({JobState.RESUMING}),
    JobState.DONE: frozenset(),
    JobState.CANCELLED: frozenset(),
    JobState.FAILED: frozenset(),
}


# {
#   責務: [is_terminal_job_state: 状態が終端（以後遷移できない）かを判定する]
#   処理: [
#     1: 状態が JobState であることを確認する
#     2: 許可遷移表で遷移先が空の状態かを返す
#   ]
#   引数: [
#     state: 判定する状態
#   ]
#   戻り値: [
#     bool: 終端状態なら True（done, cancelled, failed）
#   ]
#   エラー: [
#     TypeError: state が JobState でない場合
#   ]
# }
def is_terminal_job_state(state: JobState) -> bool:
    # 型が違う値を表の検索に渡すと誤判定するため、先に拒否する
    if not isinstance(state, JobState):
        raise TypeError("stateはJobStateで指定してください")
    return not ALLOWED_JOB_TRANSITIONS[state]


# {
#   責務: [transition_job_state: 現在の状態から許可された遷移先の状態を返す]
#   処理: [
#     1: 現在の状態と遷移先が JobState であることを確認する
#     2: 許可遷移表に current から target への遷移があるかを調べる
#     3: 許可される場合だけ遷移先を返し、許可されない場合は例外にする
#   ]
#   引数: [
#     current: 遷移元の現在状態
#     target: 遷移先の状態
#   ]
#   戻り値: [
#     JobState: 遷移後の状態（target と同じ値）
#   ]
#   エラー: [
#     TypeError: current または target が JobState でない場合
#     InvalidJobTransitionError: 許可されていない遷移、または終端状態からの遷移の場合
#   ]
# }
def transition_job_state(current: JobState, target: JobState) -> JobState:
    if not isinstance(current, JobState) or not isinstance(target, JobState):
        raise TypeError("current と target はJobStateで指定してください")
    # 遷移表に無い組み合わせ（終端状態からの遷移を含む）はすべて拒否する
    if target not in ALLOWED_JOB_TRANSITIONS[current]:
        raise InvalidJobTransitionError(
            f"不正なジョブ状態遷移です: {current.value} -> {target.value}"
        )
    return target
