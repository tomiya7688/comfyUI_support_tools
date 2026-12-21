"""GUI-independent job snapshots shared by present and future backends."""
from dataclasses import dataclass

TERMINAL_JOB_STATES = frozenset({"done", "error", "cancelled"})
ACTIVE_JOB_STATES = frozenset({"queued", "running"})


# {
# 責務: [ JobSnapshot: 共有Job Queueのジョブ状態の読み取り用スナップショットを保持する ]
# フィールド: [ id: ジョブid, kind: ジョブ種別, action: 操作名, state: 状態, progress: 進捗（任意）, created_at: 作成時刻, started_at: 開始時刻（任意）, finished_at: 終了時刻（任意）, source_ids: 入力id, source_names: 入力名, backend_job_id: backend側のジョブid ]
# }
@dataclass(frozen=True)
class JobSnapshot:
    id: str
    kind: str
    action: str
    state: str
    progress: float | None
    created_at: float
    started_at: float | None
    finished_at: float | None
    source_ids: tuple[str, ...] = ()
    source_names: tuple[str, ...] = ()
    backend_job_id: str = ""
    message: str = ""
    error: str = ""
    logs: tuple[str, ...] = ()
    cancellable: bool = True
    retryable: bool = False
    retry_of: str = ""
