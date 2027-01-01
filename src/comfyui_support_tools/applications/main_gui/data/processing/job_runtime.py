"""Thread-safe bounded job runtime shared by local IO adapters.

Workers register a job, then wait for a concurrency slot. The runtime never
executes backend-specific work itself and never touches Tk.
"""
from collections import deque
from dataclasses import dataclass, field
import math
from threading import Condition, Event
import time
import uuid

from comfyui_support_tools.shared.contracts.job_contracts import (
    JobSnapshot,
    TERMINAL_JOB_STATES,
)

MAX_LOG_LINES = 50
MAX_LOG_CHARS = 400
MAX_SOURCES = 100


# {
# 責務: [ 1件のジョブの内部状態を保持するレコードです ]
# フィールド: [ id: ジョブID, sequence: 作成順番号, kind: ジョブ種別, action: 表示用の処理名, state: 状態, progress: 進捗（0から1、不明ならNone）, created_at: 作成時刻, started_at: 開始時刻, finished_at: 終了時刻, source_ids: 対象IDの配列, source_names: 対象名の配列, backend_job_id: バックエンド側ID, message: 表示メッセージ, error: エラー内容, cancellable: 取消し可否, retryable: 再試行可否, retry_of: 再試行元ID, logs: 直近のログ（上限50件） ]
# 処理: [ 1: 作成時の値を保持する, 2: ログを上限付きで蓄積する ]
# }
@dataclass
class _JobRecord:
    id: str
    sequence: int
    kind: str
    action: str
    state: str
    progress: float | None
    created_at: float
    started_at: float | None
    finished_at: float | None
    source_ids: tuple[str, ...]
    source_names: tuple[str, ...]
    backend_job_id: str
    message: str
    error: str
    cancellable: bool
    retryable: bool
    retry_of: str
    logs: deque[str] = field(default_factory=lambda: deque(maxlen=MAX_LOG_LINES))


# {
# 責務: [ JobRuntime: 共有ジョブの登録・同時実行枠・進捗・取消し・履歴を管理する ]
# フィールド: [ max_concurrent: 同時実行数, history_limit: 履歴の保持上限, _condition: 状態保護用Condition, _records: ジョブID別レコード, _queue: 待機列, _running: 実行中ジョブID集合, _cancel: ジョブID別取消しEvent, _closed: 終了済みフラグ, _sequence: 作成順番号 ]
# 処理: [ 1: ジョブを待機列へ登録する, 2: 同時実行枠が空いたら実行中にする, 3: 進捗・ログ・終了状態を更新する, 4: 履歴上限を超えた終了済みジョブを削除する ]
# }
class JobRuntime:
    # {
    # 責務: [ 同時実行数と履歴上限を設定し、ジョブ管理の状態を初期化する ]
    # 処理: [ 1: 同時実行数（1から16）と履歴上限（10から1000）を検証する, 2: 記録・待機列・実行中集合・取消しEventを空で作る ]
    # 引数: [ max_concurrent: 同時実行数, history_limit: 履歴の保持上限 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, max_concurrent: int = 2, history_limit: int = 100):
        if not 1 <= max_concurrent <= 16:
            raise ValueError("max_concurrent must be 1..16")
        if not 10 <= history_limit <= 1000:
            raise ValueError("history_limit must be 10..1000")
        self.max_concurrent = max_concurrent
        self.history_limit = history_limit
        self._condition = Condition()
        self._records: dict[str, _JobRecord] = {}
        self._queue: deque[str] = deque()
        self._running: set[str] = set()
        self._cancel: dict[str, Event] = {}
        self._closed = False
        self._sequence = 0

    # {
    # 責務: [ 新しいジョブを待機状態で登録し、IDを返す ]
    # 処理: [ 1: 入力値の長さと空を検証する, 2: 連番とIDを付けてレコードを作る, 3: 待機列の末尾へ入れ履歴の上限を整える, 4: 待機中の全スレッドへ通知する ]
    # 引数: [ kind: ジョブ種別, action: 表示用の処理名, source_ids: 対象IDの列, source_names: 対象名の列, cancel_event: 取消し用Event（省略時は新規）, backend_job_id: バックエンド側ID, retryable: 再試行可否, retry_of: 再試行元ID ]
    # 戻り値: [ str: 作成したジョブID ]
    # }
    def create(
        self,
        kind: str,
        action: str,
        *,
        source_ids=(),
        source_names=(),
        cancel_event: Event | None = None,
        backend_job_id: str = "",
        retryable: bool = False,
        retry_of: str = "",
    ) -> str:
        ids, names = tuple(source_ids), tuple(source_names)
        if (
            not kind.strip()
            or not action.strip()
            or len(ids) > MAX_SOURCES
            or len(names) > MAX_SOURCES
            or len(backend_job_id) > 256
        ):
            raise ValueError("Invalid job request")
        with self._condition:
            if self._closed:
                raise ValueError("Job runtime is closed")
            self._sequence += 1
            now = time.time()
            job_id = "job-" + uuid.uuid4().hex[:12]
            record = _JobRecord(
                job_id,
                self._sequence,
                kind[:80],
                action[:160],
                "queued",
                None,
                now,
                None,
                None,
                tuple(str(value)[:256] for value in ids),
                tuple(str(value)[:256] for value in names),
                backend_job_id,
                "待機中",
                "",
                True,
                bool(retryable),
                str(retry_of)[:80],
            )
            record.logs.append("queued")
            self._records[job_id] = record
            self._cancel[job_id] = cancel_event or Event()
            self._queue.append(job_id)
            self._trim_locked()
            self._condition.notify_all()
            return job_id

    # {
    # 責務: [ ジョブが同時実行枠に入るまで待ち、入れたら実行中にする ]
    # 処理: [ 1: 記録・取消しEventを確認する, 2: 終了済み・終了済みでない取消しを処理する, 3: 先頭かつ空き枠があれば実行中へ移す, 4: 空きが無ければ短く待って繰り返す ]
    # 引数: [ job_id: ジョブID ]
    # 戻り値: [ bool: 実行を始めてよければtrue ]
    # }
    def wait_start(self, job_id: str) -> bool:
        with self._condition:
            while True:
                record = self._records.get(job_id)
                cancel = self._cancel.get(job_id)
                if record is None or cancel is None:
                    return False
                if record.state in TERMINAL_JOB_STATES:
                    return False
                if self._closed or cancel.is_set():
                    self._finish_locked(record, "cancelled", "開始前にキャンセルしました", "")
                    return False
                if (
                    record.state == "queued"
                    and self._queue
                    and self._queue[0] == job_id
                    and len(self._running) < self.max_concurrent
                ):
                    self._queue.popleft()
                    self._running.add(job_id)
                    record.state = "running"
                    record.started_at = time.time()
                    record.message = "実行中"
                    record.logs.append("running")
                    self._condition.notify_all()
                    return True
                self._condition.wait(0.05)

    # {
    # 責務: [ 実行中ジョブの進捗・メッセージ・ログを更新する ]
    # 処理: [ 1: 進捗値の範囲を検証する, 2: 終了済みのジョブは無視する, 3: 指定された項目だけ更新しログを追加する ]
    # 引数: [ job_id: ジョブID, progress: 進捗（0から1、Noneで変更なし）, message: 表示メッセージ, log: 追加するログ ]
    # 戻り値: [ なし ]
    # }
    def update(self, job_id: str, progress: float | None = None, message: str = "", log: str = "") -> None:
        if progress is not None and (not math.isfinite(progress) or not 0 <= progress <= 1):
            raise ValueError("progress must be None or a finite value in 0..1")
        with self._condition:
            record = self._records.get(job_id)
            if record is None or record.state in TERMINAL_JOB_STATES:
                return
            if progress is not None:
                record.progress = progress
            if message:
                record.message = str(message)[:300]
            if log:
                record.logs.append(str(log)[:MAX_LOG_CHARS])

    # {
    # 責務: [ ジョブにバックエンド側のジョブIDを設定する ]
    # 処理: [ 1: 長さを検証する, 2: 対象ジョブが無ければKeyErrorにする, 3: IDを保存する ]
    # 引数: [ job_id: 内部ジョブID, backend_job_id: バックエンドのジョブID ]
    # 戻り値: [ なし ]
    # }
    def set_backend_job_id(self, job_id: str, backend_job_id: str) -> None:
        if len(backend_job_id) > 256:
            raise ValueError("backend_job_id is too long")
        with self._condition:
            record = self._records.get(job_id)
            if record is None:
                raise KeyError(job_id)
            record.backend_job_id = backend_job_id

    # {
    # 責務: [ ジョブを終了状態にする ]
    # 処理: [ 1: 終了状態が正しいか確認する, 2: 未終了のジョブだけ終了処理する, 3: 履歴上限を整え待機中スレッドへ通知する ]
    # 引数: [ job_id: ジョブID, state: 終了状態, message: 表示メッセージ, error: エラー内容 ]
    # 戻り値: [ なし ]
    # }
    def finish(self, job_id: str, state: str, message: str = "", error: str = "") -> None:
        if state not in TERMINAL_JOB_STATES:
            raise ValueError("terminal state required")
        with self._condition:
            record = self._records.get(job_id)
            if record is None or record.state in TERMINAL_JOB_STATES:
                return
            self._finish_locked(record, state, message, error)
            self._trim_locked()
            self._condition.notify_all()

    # {
    # 責務: [ ジョブに取消しを要求する ]
    # 処理: [ 1: 取消し可能か確認する, 2: 取消しEventを立てる, 3: 待機中なら即座に取消し終了させ、実行中なら停止要求を記録する ]
    # 引数: [ job_id: ジョブID ]
    # 戻り値: [ bool: 取消しを受け付けたらtrue ]
    # }
    def cancel(self, job_id: str) -> bool:
        with self._condition:
            record = self._records.get(job_id)
            cancel = self._cancel.get(job_id)
            if record is None or cancel is None or record.state in TERMINAL_JOB_STATES or not record.cancellable:
                return False
            cancel.set()
            if record.state == "queued":
                self._finish_locked(record, "cancelled", "待機中にキャンセルしました", "")
            else:
                record.message = "停止要求済み — 現在のIO完了/timeoutを待っています"
                record.logs.append("cancel requested")
            self._condition.notify_all()
            return True

    # {
    # 責務: [ 全ジョブの表示用スナップショットを新しい順で返す ]
    # 処理: [ 1: 作成順で並べ替える, 2: 各レコードを不変のJobSnapshotへ変換する ]
    # 引数: [ なし ]
    # 戻り値: [ tuple[JobSnapshot]: スナップショット一覧 ]
    # }
    def snapshots(self) -> tuple[JobSnapshot, ...]:
        with self._condition:
            records = sorted(
                self._records.values(),
                key=lambda item: (item.created_at, item.sequence),
                reverse=True,
            )
            return tuple(
                JobSnapshot(
                    record.id,
                    record.kind,
                    record.action,
                    record.state,
                    record.progress,
                    record.created_at,
                    record.started_at,
                    record.finished_at,
                    record.source_ids,
                    record.source_names,
                    record.backend_job_id,
                    record.message,
                    record.error,
                    tuple(record.logs),
                    record.cancellable,
                    record.retryable,
                    record.retry_of,
                )
                for record in records
            )

    # {
    # 責務: [ ランタイムを閉じ、未完了ジョブへ停止を要求する ]
    # 処理: [ 1: 閉じた状態にし全ジョブへ取消しを立てる, 2: 待機中は取消し終了、実行中は停止要求メッセージにする, 3: 待機中スレッドへ通知する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def close(self) -> None:
        with self._condition:
            if self._closed:
                return
            self._closed = True
            for cancel in self._cancel.values():
                cancel.set()
            for record in tuple(self._records.values()):
                if record.state == "queued":
                    self._finish_locked(record, "cancelled", "GUI終了によりキャンセルしました", "")
                elif record.state == "running":
                    record.message = "GUI終了による停止要求済み"
                    record.logs.append("shutdown cancel requested")
            self._condition.notify_all()

    # {
    # 責務: [ 1件のジョブを終了状態にする（ロック保持中に呼ぶ内部処理） ]
    # 処理: [ 1: 実行中集合と待機列から外す, 2: 状態・終了時刻・メッセージ・エラーを設定する, 3: 完了なら進捗を1.0にしログを追加する ]
    # 引数: [ record: 対象レコード, state: 終了状態, message: 表示メッセージ, error: エラー内容 ]
    # 戻り値: [ なし ]
    # }
    def _finish_locked(self, record: _JobRecord, state: str, message: str, error: str) -> None:
        if record.id in self._running:
            self._running.remove(record.id)
        try:
            self._queue.remove(record.id)
        except ValueError:
            pass
        record.state = state
        record.finished_at = time.time()
        if state == "done":
            record.progress = 1.0
        record.message = str(message)[:300] or state
        record.error = str(error)[:500]
        record.logs.append((record.error or record.message)[:MAX_LOG_CHARS])

    # {
    # 責務: [ 履歴上限を超えた終了済みジョブを古い順に削除する（ロック保持中に呼ぶ内部処理） ]
    # 処理: [ 1: 件数が上限以下なら何もしない, 2: 終了済みジョブを作成順に並べる, 3: 上限になるまで古いものから削除する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _trim_locked(self) -> None:
        if len(self._records) <= self.history_limit:
            return
        terminal = sorted(
            (record for record in self._records.values() if record.state in TERMINAL_JOB_STATES),
            key=lambda item: (item.created_at, item.sequence),
        )
        for record in terminal:
            if len(self._records) <= self.history_limit:
                break
            self._records.pop(record.id, None)
            self._cancel.pop(record.id, None)
