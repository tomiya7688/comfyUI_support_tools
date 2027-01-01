"""Bounded media IO; scans participate in the shared Job Runtime.

One scan worker and one preview decoder are retained. Scan work obtains a
global Job slot; preview decoding is short-lived UI support and is not a Job.
"""
from collections import deque
from queue import Empty, Full, Queue
from threading import Condition, Event, Thread

from comfyui_support_tools.applications.main_gui.data.processing.job_runtime import JobRuntime
from comfyui_support_tools.applications.main_gui.data.processing.media_scan import scan_folder
from comfyui_support_tools.applications.main_gui.data.processing.media_preview_reader import MediaPreviewReader
from comfyui_support_tools.shared.contracts.media_event import MediaEvent


# {
# 責務: [ ローカルメディアの走査・サムネイル・プレビューを有界なワーカーで扱うクラスです ]
# フィールド: [ _jobs_owned: JobRuntimeを自分で作ったか, _jobs: 共有ジョブ管理, _condition: 要求の排他Condition, _stop: 終了Event, _cancel: 現在の走査の取消しEvent, _scan_request: 走査待ちの要求, _scan_job_id: 走査ジョブID, _thumbnails: サムネイル要求の待ち列, _preview: プレビュー要求（1件）, _token: 要求の連番, _scan_events: 走査イベント用キュー（上限8）, _preview_events: プレビューイベント用キュー（上限72）, _threads: 起動中のワーカースレッド ]
# 処理: [ 1: 走査はジョブとして登録し最新の要求だけ残す, 2: サムネイルとプレビューは専用ワーカーで読む, 3: 結果をイベントキューへ入れUIのpollで取り出す, 4: 終了時に取消しと停止を行う ]
# }
class MediaIO:
    # {
    # 責務: [ 共有JobRuntimeを受け取り、未指定なら自前で作る ]
    # 処理: [ 1: jobsが無ければJobRuntimeを作り所有を記録する, 2: 待ち列・イベントキュー・Eventを初期化する ]
    # 引数: [ jobs: 共有JobRuntime（省略可） ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, jobs=None):
        self._jobs_owned = jobs is None
        self._jobs = jobs or JobRuntime()
        self._condition = Condition()
        self._stop = Event()
        self._cancel = Event()
        self._scan_request = None
        self._scan_job_id = ""
        self._thumbnails = deque()
        self._preview = None
        self._token = 0
        self._scan_events = Queue(maxsize=8)
        self._preview_events = Queue(maxsize=72)
        self._threads = []

    # {
    # 責務: [ 走査ワーカーとプレビューワーカーを初回だけ起動する ]
    # 処理: [ 1: 終了済みなら例外にする, 2: まだ起動していなければ2本のdaemonスレッドを作って開始する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _start_workers(self):
        if self._stop.is_set():
            raise RuntimeError("Media Browser is closed")
        if not self._threads:
            self._threads = [
                Thread(target=self._scan_loop, daemon=True, name="media-scan"),
                Thread(target=self._preview_loop, daemon=True, name="media-preview"),
            ]
            for thread in self._threads:
                thread.start()

    # {
    # 責務: [ 新しいフォルダ走査を要求し、前の走査を取り消す ]
    # 処理: [ 1: ワーカーを起動する, 2: 前の走査を取り消す, 3: 新しい取消しEventとジョブを作る, 4: 要求を保存して走査ワーカーへ通知する, 5: 要求の連番を返す ]
    # 引数: [ folder: 走査するフォルダ, collection: 分類名 ]
    # 戻り値: [ int: 要求の連番（token） ]
    # }
    def scan(self, folder, collection):
        with self._condition:
            self._start_workers()
            self._cancel.set()
            if self._scan_job_id:
                self._jobs.cancel(self._scan_job_id)
            self._cancel = Event()
            self._token += 1
            self._scan_job_id = self._jobs.create(
                "media_scan",
                f"Media Scan ({collection})",
                source_names=(str(folder),),
                cancel_event=self._cancel,
            )
            self._scan_request = (folder, collection, self._token, self._cancel, self._scan_job_id)
            self._thumbnails.clear()
            self._preview = None
            self._condition.notify_all()
            return self._token

    # {
    # 責務: [ 指定項目のサムネイル生成要求を置き換える ]
    # 処理: [ 1: ワーカーを起動する, 2: 先頭60件を128pxのサムネイル要求にして待ち列へ入れる, 3: 待機中のワーカーへ通知する ]
    # 引数: [ token: 要求識別子, items: 対象メディア一覧 ]
    # 戻り値: [ なし ]
    # }
    def thumbnails(self, token, items):
        with self._condition:
            self._start_workers()
            self._thumbnails = deque(("thumbnail", token, item, 128, 0.0) for item in items[:60])
            self._condition.notify_all()

    # {
    # 責務: [ 指定項目のプレビュー要求を1件だけ置き換える ]
    # 処理: [ 1: ワーカーを起動する, 2: 480pxのプレビュー要求を保存する, 3: 待機中のワーカーへ通知する ]
    # 引数: [ token: 要求識別子, item: 対象メディア, fraction: 動画の位置（0から1） ]
    # 戻り値: [ なし ]
    # }
    def preview(self, token, item, fraction):
        with self._condition:
            self._start_workers()
            self._preview = ("preview", token, item, 480, fraction)
            self._condition.notify_all()

    # {
    # 責務: [ 走査要求を取り出し、結果をイベントとして送る走査ワーカーのループです ]
    # 処理: [ 1: 要求が来るまで待つ, 2: 開始許可をジョブから得る, 3: scan_folderを実行しバッチ・完了・エラーを処理する, 4: 結果が無いまま終わった場合は異常終了として報告する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _scan_loop(self):
        while not self._stop.is_set():
            with self._condition:
                self._condition.wait_for(lambda: self._scan_request is not None or self._stop.is_set())
                if self._stop.is_set():
                    return
                request, self._scan_request = self._scan_request, None
            folder, collection, token, cancel, job_id = request
            if not self._jobs.wait_start(job_id):
                self._put(self._scan_events, MediaEvent("error", token, message="読込を停止しました"), self._stop)
                continue
            count = 0
            terminal = False

            # {
            # 責務: [ 走査の途中イベントを受け取り、件数の更新・ジョブ完了・キュー送信を行う ]
            # 処理: [ 1: batchなら件数を増やしジョブを更新する, 2: doneとerrorならジョブを終端にする, 3: イベントを走査キューへ送る ]
            # 引数: [ event: 走査が出したMediaEvent ]
            # 戻り値: [ なし ]
            # }
            def publish(event):
                nonlocal count, terminal
                if event.kind == "batch":
                    count += len(event.items)
                    self._jobs.update(job_id, None, f"{count:,}件を検出", f"found {count:,} media items")
                elif event.kind == "done":
                    terminal = True
                    self._jobs.finish(job_id, "done", event.message)
                elif event.kind == "error":
                    terminal = True
                    self._jobs.finish(job_id, "error", "Media Scanエラー", event.message)
                self._put(self._scan_events, event, cancel)

            scan_folder(folder, collection, token, cancel, publish)
            if cancel.is_set() and not terminal:
                self._jobs.finish(job_id, "cancelled", "Media Scanを停止しました")
                self._put(self._scan_events, MediaEvent("error", token, message="読込を停止しました"), self._stop)
            elif not terminal:
                self._jobs.finish(job_id, "error", "Media Scanが終端結果なしで終了しました")
                self._put(
                    self._scan_events,
                    MediaEvent("error", token, message="Media Scanが予期せず終了しました"),
                    self._stop,
                )

    # {
    # 責務: [ サムネイルとプレビューの要求を順に読み、結果をキューへ送るワーカーのループです ]
    # 処理: [ 1: 要求が来るまで待つ（プレビューを優先）, 2: MediaPreviewReaderで読む, 3: 結果をプレビューキューへ送る ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _preview_loop(self):
        reader = MediaPreviewReader()
        while not self._stop.is_set():
            with self._condition:
                self._condition.wait_for(lambda: self._preview or self._thumbnails or self._stop.is_set())
                if self._stop.is_set():
                    return
                if self._preview:
                    request, self._preview = self._preview, None
                else:
                    request = self._thumbnails.popleft()
            kind, token, item, edge, fraction = request
            result = reader.read(item, edge, fraction)
            self._put(self._preview_events, MediaEvent(kind, token, preview=result), self._stop)

    # {
    # 責務: [ 終了・取消しされていなければ、イベントをキューへ入れる ]
    # 処理: [ 1: 終了・取消し前ならキューへ入れる, 2: 満杯なら短い待ち時間で再試行する ]
    # 引数: [ queue: 送信先キュー, event: 送るMediaEvent, cancel: 取消しEvent ]
    # 戻り値: [ なし ]
    # }
    def _put(self, queue, event, cancel):
        while not cancel.is_set() and not self._stop.is_set():
            try:
                queue.put(event, timeout=0.05)
                return
            except Full:
                continue

    # {
    # 責務: [ 走査とプレビューのイベントを上限付きで取り出す ]
    # 処理: [ 1: 走査イベントを最大8件取り出す, 2: プレビューイベントを最大72件取り出す, 3: 2つを連結して返す ]
    # 引数: [ なし ]
    # 戻り値: [ tuple: MediaEventの配列 ]
    # }
    def poll(self):
        events = []
        for queue, limit in ((self._scan_events, 8), (self._preview_events, 72)):
            for _ in range(limit):
                try:
                    events.append(queue.get_nowait())
                except Empty:
                    break
        return tuple(events)

    # {
    # 責務: [ MediaIOを終了し、ワーカーを止めて所有するジョブ管理を閉じる ]
    # 処理: [ 1: 停止と取消しを立てる, 2: 走査ジョブを取り消す, 3: 待ち要求を消す, 4: 所有しているJobRuntimeなら閉じる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def close(self):
        with self._condition:
            self._stop.set()
            self._cancel.set()
            if self._scan_job_id:
                self._jobs.cancel(self._scan_job_id)
            self._scan_request = None
            self._thumbnails.clear()
            self._preview = None
            self._condition.notify_all()
        if self._jobs_owned:
            self._jobs.close()
