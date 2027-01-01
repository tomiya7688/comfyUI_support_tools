"""Bounded Inspector Action worker integrated with the shared Job Runtime."""
import json
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread

from comfyui_support_tools.applications.main_gui.data.processing.job_runtime import JobRuntime
from comfyui_support_tools.applications.main_gui.data.processing.result_exporter import export_records
from comfyui_support_tools.applications.main_gui.data.processing.tagger_transport import TaggerTransport
from comfyui_support_tools.shared.contracts.inspector_contracts import ActionEvent


# {
# 責務: [ Inspector用のAction（接続確認・タグ付け・Export）を有界なワーカーで実行し、結果イベントを送るクラスです ]
# フィールド: [ _transport: Tagger API通信, _jobs_owned: JobRuntimeを自分で作ったかどうか, _jobs: 共有ジョブ管理, _events: UIへ渡すイベントキュー（上限64）, _lock: 開始処理の排他ロック, _cancel: 現在のActionの取消しEvent, _closed: 終了済みフラグ, _thread: 実行中のワーカースレッド, last_job_id: 直近に作成したジョブID ]
# 処理: [ 1: 依頼の種類と件数を検証する, 2: ジョブを作りワーカースレッドで実行する, 3: 結果・進捗・エラーをイベントとして送る, 4: 取消しと終了を管理する ]
# }
class ActionIO:
    # {
    # 責務: [ 通信とジョブ管理を受け取り、未指定なら既定の実装を作る ]
    # 処理: [ 1: transportが無ければTaggerTransportを作る, 2: jobsが無ければJobRuntimeを作り所有を記録する, 3: イベントキューとロックなどを初期化する ]
    # 引数: [ transport: Tagger API通信（省略可）, jobs: 共有JobRuntime（省略可） ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, transport=None, jobs=None):
        self._transport = transport or TaggerTransport()
        self._jobs_owned = jobs is None
        self._jobs = jobs or JobRuntime()
        self._events = Queue(maxsize=64)
        self._lock = Lock()
        self._cancel = Event()
        self._closed = False
        self._thread = None
        self.last_job_id = ""

    # {
    # 責務: [ Action（probe・tag・export）を検証してジョブを作り、ワーカーを開始する ]
    # 処理: [ 1: 実行中・終了済みでないか確認する, 2: 依頼種別と件数・Export条件を検証する, 3: 種別に応じたジョブ名を決めてジョブを作る, 4: daemonスレッドで_runを開始する ]
    # 引数: [ request: Action依頼（kind・items・settings等） ]
    # 戻り値: [ なし ]
    # }
    def start(self, request):
        with self._lock:
            if self._closed or (self._thread and self._thread.is_alive()):
                raise ValueError("Action実行中または終了済みです")
            if request.kind not in ("probe", "tag", "export") or len(request.items) > 60:
                raise ValueError("Unsupported action request")
            if request.kind == "export" and (
                request.export_settings is None
                or len(request.export_records) != len(request.items)
            ):
                raise ValueError("Invalid export request")
            self._cancel = Event()
            if request.kind == "probe":
                job_kind, action = "tagger_probe", "Tagger API 接続確認"
            elif request.kind == "tag":
                job_kind, action = "tagger_tag", f"Tag / 内容タグ付け ({len(request.items)}件)"
            else:
                job_kind, action = "analysis_export", f"Analysis Export ({len(request.items)}件)"
            self.last_job_id = self._jobs.create(
                job_kind,
                action,
                source_ids=tuple(item.id for item in request.items),
                source_names=tuple(item.name for item in request.items),
                cancel_event=self._cancel,
            )
            self._thread = Thread(
                target=self._run,
                args=(request, self.last_job_id),
                daemon=True,
                name="inspector-action",
            )
            self._thread.start()

    # {
    # 責務: [ イベントをキューへ入れる（満杯なら終了まで再試行する） ]
    # 処理: [ 1: 終了していなければキューへ入れる, 2: 満杯なら短い待ち時間で再試行する ]
    # 引数: [ event: 送るActionEvent ]
    # 戻り値: [ なし ]
    # }
    def _emit(self, event):
        while not self._closed:
            try:
                self._events.put(event, timeout=0.05)
                return
            except Full:
                continue

    # {
    # 責務: [ Actionの本体をワーカースレッドで実行し、結果・進捗・完了を報告する ]
    # 処理: [ 1: 開始許可を待つ, 2: probeはモデル一覧を取得する, 3: tagは項目ごとにAPIへ送り結果を出す, 4: exportはexport_recordsで出力する, 5: 例外・取消し・完了に応じてジョブ状態と完了イベントを送る ]
    # 引数: [ request: Action依頼, job_id: ジョブID ]
    # 戻り値: [ なし ]
    # }
    def _run(self, request, job_id):
        failed = False
        if not self._jobs.wait_start(job_id):
            self._emit(ActionEvent(request.token, "done", message="停止しました"))
            return
        try:
            if request.kind == "probe":
                self._jobs.update(job_id, 0.1, "モデル一覧を確認中", "GET /interrogators")
                models = self._transport.probe(request.settings)
                if not self._cancel.is_set():
                    self._emit(ActionEvent(request.token, "models", models=models))
                    self._jobs.update(job_id, 0.9, f"モデル {len(models)}件を確認", "model list received")
            elif request.kind == "tag":
                total = len(request.items)
                for index, item in enumerate(request.items, 1):
                    if self._cancel.is_set():
                        break
                    log = ""
                    try:
                        payload = self._transport.tag(item, request.settings)
                        if self._cancel.is_set():
                            break
                        text = json.dumps(payload, allow_nan=False)
                        self._emit(ActionEvent(request.token, "result", item=item, message=text))
                        log = f"{item.name}: response received"
                    except Exception as exc:
                        message = f"{type(exc).__name__}: {exc}"[:300]
                        self._emit(ActionEvent(request.token, "result", item=item, message=message, failed=True))
                        log = f"{item.name}: {message}"[:400]
                    self._jobs.update(
                        job_id,
                        index / max(1, total),
                        f"{index}/{total} 処理済み",
                        log,
                    )
            else:
                # {
                # 責務: [ Export中の進捗を報告し、取消し要求があれば中断する ]
                # 処理: [ 1: 取消し要求を確認する, 2: ジョブの進捗とファイル名を更新する ]
                # 引数: [ index: 処理済み件数, total: 総件数, name: 出力中のファイル名 ]
                # 戻り値: [ なし ]
                # }
                def progress(index, total, name):
                    if self._cancel.is_set():
                        raise ValueError("Export停止要求を受信しました")
                    self._jobs.update(
                        job_id,
                        index / max(1, total),
                        f"{index}/{total} ファイル出力",
                        name,
                    )

                written = export_records(
                    request.export_records,
                    request.export_settings,
                    progress,
                )
                if not self._cancel.is_set():
                    self._emit(ActionEvent(
                        request.token,
                        "exported",
                        message=f"Export完了: {len(written)}ファイル",
                    ))
        except Exception as exc:
            if self._cancel.is_set():
                self._emit(ActionEvent(request.token, "done", message="停止しました"))
            else:
                failed = True
                message = f"{type(exc).__name__}: {exc}"[:300]
                self._emit(ActionEvent(request.token, "error", message=message, failed=True))
                self._jobs.finish(job_id, "error", f"{request.kind} エラー", message)
        finally:
            if self._cancel.is_set():
                self._jobs.finish(job_id, "cancelled", "停止しました")
            elif not failed:
                self._jobs.finish(job_id, "done", "完了")
            self._emit(ActionEvent(
                request.token,
                "done",
                message="停止しました" if self._cancel.is_set() else "完了",
            ))

    # {
    # 責務: [ 溜まっているActionイベントを最大64件まで取り出す ]
    # 処理: [ 1: キューから非待機で取り出す, 2: 空になるか64件で止める ]
    # 引数: [ なし ]
    # 戻り値: [ tuple: ActionEventの配列 ]
    # }
    def poll(self):
        events = []
        for _ in range(64):
            try:
                events.append(self._events.get_nowait())
            except Empty:
                break
        return tuple(events)

    # {
    # 責務: [ 実行中のActionに取消しを要求する ]
    # 処理: [ 1: 取消しEventを立てる, 2: 直近のジョブがあればJobRuntimeへ取消しを依頼する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def cancel(self):
        self._cancel.set()
        if self.last_job_id:
            self._jobs.cancel(self.last_job_id)

    # {
    # 責務: [ Action IOを終了し、自分で作ったジョブ管理を閉じる ]
    # 処理: [ 1: 終了フラグを立てる, 2: 取消しを要求する, 3: 所有しているJobRuntimeなら閉じる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def close(self):
        self._closed = True
        self.cancel()
        if self._jobs_owned:
            self._jobs.close()
