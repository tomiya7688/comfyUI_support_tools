"""Compact Job Queue view. It never starts backend work itself."""
from datetime import datetime
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from comfyui_support_tools.shared.contracts.job_contracts import ACTIVE_JOB_STATES


STATE_LABELS = {
    "queued": "待機",
    "running": "実行中",
    "done": "完了",
    "error": "エラー",
    "cancelled": "取消",
}


# {
# 責務: [ ジョブ一覧（状態・進捗・Action・対象・詳細とログ）を表示し、停止要求を出す小型パネルです ]
# フィールド: [ commander: ジョブ用の命令部品, log: ログ出力の関数, _closed: 終了済みフラグ, _last: 前回描画した状態の署名, tree: ジョブ一覧のTreeview, cancel_button: 停止ボタン, retry_button: 再実行ボタン（未接続のため無効）, detail: 詳細表示欄, _after: 定期更新の予約ID ]
# 処理: [ 1: 定期的にジョブ一覧を取得する, 2: 変化があった時だけ一覧を描き直す, 3: 選択したジョブの詳細と停止可否を表示する, 4: 停止要求を出す ]
# }
class JobQueuePanel(ttk.Frame):
    # {
    # 責務: [ 親ウィジェット・命令部品・ログ関数を受け取り、一覧と詳細欄を組み立てる ]
    # 処理: [ 1: 状態の初期値を設定する, 2: 列を定義したTreeviewを作る, 3: 停止・再実行ボタンと詳細欄を配置する, 4: 定期更新を予約し破棄時の処理を結びつける ]
    # 引数: [ master: 親ウィジェット, commander: ジョブ用の命令部品, log: ログ出力の関数 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, master, commander, log):
        super().__init__(master)
        self.commander = commander
        self.log = log
        self._closed = False
        self._last = None
        self.tree = ttk.Treeview(
            self,
            show="headings",
            selectmode="browse",
            columns=("state", "progress", "action", "source", "started", "message"),
            height=4,
        )
        for key, title, width in (
            ("state", "状態", 65),
            ("progress", "進捗", 65),
            ("action", "Action", 150),
            ("source", "Source", 180),
            ("started", "開始", 80),
            ("message", "Message", 260),
        ):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=55, stretch=key in ("source", "message"))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._show_details())
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=(4, 0))
        self.cancel_button = ttk.Button(buttons, text="停止", command=self.cancel_selected, state="disabled")
        self.cancel_button.pack(side="left")
        self.retry_button = ttk.Button(buttons, text="再実行（handler未接続）", state="disabled")
        self.retry_button.pack(side="left", padx=4)
        self.detail = ScrolledText(self, height=3, wrap="word", state="disabled")
        self.detail.pack(fill="x", pady=(4, 0))
        self._after = self.after(180, self._tick)
        self.bind("<Destroy>", self._destroyed, add=True)

    # {
    # 責務: [ 定期更新の1回分を行い、次の更新を予約する ]
    # 処理: [ 1: 予約IDを消す, 2: 更新する, 3: 閉じていなければ次の更新を予約する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _tick(self):
        self._after = None
        if self._closed:
            return
        self.refresh()
        if not self._closed:
            self._after = self.after(180, self._tick)

    # {
    # 責務: [ ジョブ一覧を取得し、変化があれば一覧と詳細を描き直す ]
    # 処理: [ 1: 閉じていれば何もしない, 2: ジョブのスナップショットを取る, 3: 表示項目の署名を作って前回と比べる, 4: 変化があれば行を追加・更新・削除し並びを揃える, 5: 選択中の詳細を表示する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def refresh(self):
        if self._closed:
            return
        snapshots = self.commander.snapshots()
        signature = tuple(
            (job.id, job.state, job.progress, job.message, job.error, job.logs, job.backend_job_id)
            for job in snapshots
        )
        if signature != self._last:
            selected = self.tree.selection()
            selected_id = selected[0] if selected else ""
            current = set(self.tree.get_children())
            wanted = {job.id for job in snapshots}
            for job_id in current - wanted:
                self.tree.delete(job_id)
            for index, job in enumerate(snapshots):
                values = self._values(job)
                if self.tree.exists(job.id):
                    self.tree.item(job.id, values=values)
                    self.tree.move(job.id, "", index)
                else:
                    self.tree.insert("", "end", iid=job.id, values=values)
            if selected_id and self.tree.exists(selected_id):
                self.tree.selection_set(selected_id)
            self._last = signature
            self._show_details()
    # {
    # 責務: [ ジョブ1件を表の1行分の表示値にする ]
    # 処理: [ 1: 進捗を「—」「不定」「割合」に整える, 2: 対象名（複数は件数付き）を作る, 3: 開始時刻を整える, 4: エラーがあればそれを、無ければメッセージを使う ]
    # 引数: [ job: ジョブのスナップショット ]
    # 戻り値: [ tuple: 表示値（状態・進捗・Action・対象・開始・メッセージ） ]
    # }
    def _values(self, job):
        if job.progress is None:
            progress = "—" if job.state != "running" else "不定"
        else:
            progress = f"{job.progress:.0%}"
        source = job.source_names[0] if job.source_names else "—"
        if len(job.source_names) > 1:
            source += f" +{len(job.source_names)-1}"
        started = datetime.fromtimestamp(job.started_at).strftime("%H:%M:%S") if job.started_at else "—"
        message = job.error or job.message
        return (STATE_LABELS.get(job.state, job.state), progress, job.action, source[:80], started, message[:120])

    # {
    # 責務: [ 選択中の行に対応するジョブのスナップショットを返す ]
    # 処理: [ 1: 選択が無ければNoneを返す, 2: 選択IDのジョブを最新の一覧から探す ]
    # 引数: [ なし ]
    # 戻り値: [ ジョブのスナップショット、または None ]
    # }
    def _selected(self):
        selection = self.tree.selection()
        if not selection:
            return None
        job_id = selection[0]
        return next((job for job in self.commander.snapshots() if job.id == job_id), None)

    # {
    # 責務: [ 選択中ジョブの詳細（ID・種別・時刻・ログなど）と停止ボタンの状態を表示する ]
    # 処理: [ 1: 詳細欄を書き換え可能にして空にする, 2: 詳細行を組み立てて表示する, 3: 停止可否を判定してボタンを切り替える, 4: 詳細欄を読み取り専用に戻す ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _show_details(self):
        job = self._selected()
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if job:
            lines = [
                f"ID: {job.id}",
                f"kind: {job.kind}",
                f"backend_job_id: {job.backend_job_id or '—'}",
                f"source count: {len(job.source_ids) or len(job.source_names)}",
                f"created: {datetime.fromtimestamp(job.created_at).isoformat(timespec='seconds')}",
            ]
            if job.finished_at:
                lines.append(f"finished: {datetime.fromtimestamp(job.finished_at).isoformat(timespec='seconds')}")
            if job.retry_of:
                lines.append(f"retry_of: {job.retry_of}")
            if job.error:
                lines.append("error: " + job.error)
            if job.logs:
                lines.append("")
                lines.extend(job.logs)
            self.detail.insert("1.0", "\n".join(lines))
            self.cancel_button.configure(
                state="normal" if job.cancellable and job.state in ACTIVE_JOB_STATES else "disabled"
            )
            self.retry_button.configure(state="disabled")
        else:
            self.cancel_button.configure(state="disabled")
            self.retry_button.configure(state="disabled")
        self.detail.configure(state="disabled")

    # {
    # 責務: [ 選択中のジョブに停止を要求し、受け付けられたらログへ残す ]
    # 処理: [ 1: 選択中のジョブを取る, 2: 停止を依頼する, 3: 受け付けられたらログへ出す ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def cancel_selected(self):
        job = self._selected()
        if job and self.commander.cancel(job.id):
            self.log(f"Job停止要求: {job.action}")

    # {
    # 責務: [ 定期更新を止めてパネルを閉じる（二重に呼んでも安全） ]
    # 処理: [ 1: 閉じたフラグを立てる, 2: 予約中の更新を取り消す ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def close(self):
        if not self._closed:
            self._closed = True
            if self._after is not None:
                self.after_cancel(self._after)
                self._after = None

    # {
    # 責務: [ このパネル自身が破棄される時に閉じる ]
    # 処理: [ 1: 破棄イベントの対象がこのパネルか確認する, 2: closeを呼ぶ ]
    # 引数: [ event: 破棄イベント ]
    # 戻り値: [ なし ]
    # }
    def _destroyed(self, event):
        if event.widget is self:
            self.close()
