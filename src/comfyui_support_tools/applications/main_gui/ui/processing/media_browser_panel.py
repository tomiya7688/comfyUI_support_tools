"""Read-only media browser UI. Workers communicate through bounded DTO queues."""
from datetime import datetime
import time
import tkinter as tk
from tkinter import filedialog, ttk

from comfyui_support_tools.applications.main_gui.ui.commander.media_commander import MediaUiCommander
from comfyui_support_tools.applications.main_gui.ui.processing.media_grid import MediaGrid

SORT_LABELS = {"名前": "name", "更新日時": "modified", "サイズ": "size"}
COLLECTION_LABELS = {"Library": "library", "Dataset": "dataset", "Generated": "generated"}


# {
# 責務: [ 読取専用のメディア閲覧パネル（フォルダ・分類・検索・並び順・サムネイル/リスト・ページ送り）です ]
# フィールド: [ commander: メディアの命令部品, on_selection: 選択変更時の関数, on_preview: プレビュー結果受取の関数, section: 表示分類, folder: 読込中のフォルダ, collection: 分類の表示変数, query: 検索語の変数, sort: 並び順の変数, descending: 降順の変数, mode: 表示形式の変数, status: 状態表示の変数, path_text: フォルダ表示の変数, _page_token: サムネイル要求の識別子, _preview_token: プレビュー要求の識別子, _closed: 終了済みフラグ, _dirty: 再描画が必要か, _rendering: 描画中か, _next_render: 次に描画できる時刻, _filter_after: 検索の遅延予約ID, _after: 定期取得の予約ID, grid_view: サムネイル表示部品, table: リスト表示のTreeview, previous: 前へボタン, next: 次へボタン, status_label: 状態表示ラベル ]
# 処理: [ 1: フォルダ・分類・検索・並び順の操作を命令部品へ渡す, 2: 命令部品の一覧をサムネイルかリストで描く, 3: 定期的にData層の結果を取り出して反映する, 4: 選択変更をコールバックへ渡す ]
# }
class MediaBrowserPanel(ttk.Frame):
    # {
    # 責務: [ 命令部品・選択とプレビューの関数を受け取り、画面を組み立てて描画する ]
    # 処理: [ 1: 状態の初期値を設定する, 2: 操作部品を配置する, 3: 初回の描画と定期取得を始める, 4: 検索語の変化と破棄時の処理を結びつける ]
    # 引数: [ master: 親ウィジェット, commander: メディアの命令部品, on_selection: 選択変更時の関数, on_preview: プレビュー結果受取の関数 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, master, commander: MediaUiCommander, on_selection, on_preview):
        super().__init__(master)
        self.commander = commander
        self.on_selection, self.on_preview = on_selection, on_preview
        self.section, self.folder = "all", ""
        self.collection = tk.StringVar(self, value="Library")
        self.query = tk.StringVar(self)
        self.sort = tk.StringVar(self, value="名前")
        self.descending = tk.BooleanVar(self, value=False)
        self.mode = tk.StringVar(self, value="サムネイル")
        self.status = tk.StringVar(self)
        self.path_text = tk.StringVar(self, value="画像・動画のフォルダを選択してください")
        self._page_token = self._preview_token = 0
        self._closed = self._dirty = self._rendering = False
        self._next_render = 0.0
        self._filter_after = None
        self._build()
        self._render()
        self.query.trace_add("write", self._schedule_filter)
        self._after = self.after(60, self._poll)
        self.bind("<Destroy>", self._destroyed, add=True)

    # {
    # 責務: [ フォルダ・分類・検索・並び順・表示形式・ページ送りの操作部品を作る ]
    # 処理: [ 1: 操作行を順に配置する, 2: サムネイル（MediaGrid）とリスト（Treeview）を用意する, 3: 前へ・次へボタンと状態欄を配置する, 4: 各操作を対応する処理へ結びつける ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _build(self):
        row = ttk.Frame(self)
        row.pack(fill="x", pady=4)
        ttk.Button(row, text="フォルダを開く", command=self.choose_folder).pack(side="left")
        ttk.Button(row, text="再読込", command=self.reload).pack(side="left", padx=4)
        ttk.Label(row, text="分類").pack(side="left", padx=(8, 2))
        ttk.Combobox(row, textvariable=self.collection, values=tuple(COLLECTION_LABELS),
                     state="readonly", width=10).pack(side="left")
        ttk.Label(self, textvariable=self.path_text, wraplength=450).pack(anchor="w", pady=(2, 6))
        row = ttk.Frame(self)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text="検索").pack(side="left")
        ttk.Entry(row, textvariable=self.query, width=16).pack(side="left", padx=4)
        sorts = ttk.Combobox(row, textvariable=self.sort, values=tuple(SORT_LABELS), state="readonly", width=8)
        sorts.pack(side="left")
        sorts.bind("<<ComboboxSelected>>", lambda _event: self.apply_query())
        ttk.Checkbutton(row, text="降順", variable=self.descending, command=self.apply_query).pack(side="left")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=4)
        modes = ttk.Combobox(row, textvariable=self.mode, values=("サムネイル", "リスト"), state="readonly", width=12)
        modes.pack(side="left")
        modes.bind("<<ComboboxSelected>>", lambda _event: self._render())
        ttk.Button(row, text="★ 選択を切替", command=self.toggle_favorites).pack(side="left", padx=6)
        ttk.Label(row, text="Ctrl / Shift: 複数選択").pack(side="left")
        self.deck = ttk.Frame(self)
        self.deck.pack(fill="both", expand=True)
        self.deck.rowconfigure(0, weight=1)
        self.deck.columnconfigure(0, weight=1)
        self.grid_view = MediaGrid(self.deck, self.select)
        self.list_frame = ttk.Frame(self.deck)
        self.table = ttk.Treeview(self.list_frame, show="headings", selectmode="extended",
                                  columns=("name", "kind", "size", "modified", "collection"), height=8)
        for key, title, width in (("name", "ファイル", 200), ("kind", "種類", 60), ("size", "サイズ", 85),
                                  ("modified", "更新日時", 140), ("collection", "分類", 90)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=50, stretch=key == "name")
        self.table.grid(row=0, column=0, sticky="nsew")
        self.list_frame.rowconfigure(0, weight=1)
        self.list_frame.columnconfigure(0, weight=1)
        vertical = ttk.Scrollbar(self.list_frame, orient="vertical", command=self.table.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(self.list_frame, orient="horizontal", command=self.table.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.table.bind("<<TreeviewSelect>>", self._list_selected)
        self.table.bind("<Control-a>", self._select_all)
        row = ttk.Frame(self)
        row.pack(side="bottom", fill="x", pady=4, before=self.deck)
        self.previous = ttk.Button(row, text="← 前", command=lambda: self.move_page(-1))
        self.previous.pack(side="left")
        self.next = ttk.Button(row, text="次 →", command=lambda: self.move_page(1))
        self.next.pack(side="left", padx=4)
        self.status_label = ttk.Label(row, textvariable=self.status, wraplength=200)
        self.status_label.pack(side="left", fill="x", expand=True, padx=6)
        self.status_label.bind("<Configure>", lambda event: self.status_label.configure(wraplength=max(100, event.width)))

    # {
    # 責務: [ フォルダ選択ダイアログで選んだフォルダを読み込む ]
    # 処理: [ 1: ダイアログで選ぶ, 2: 選ばれたら現在の分類で読込を依頼する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def choose_folder(self):
        folder = filedialog.askdirectory(parent=self, title="画像・動画フォルダを選択")
        if folder:
            self.load_folder(folder, COLLECTION_LABELS[self.collection.get()])

    # {
    # 責務: [ 指定フォルダと分類を読込依頼し、表示を更新する ]
    # 処理: [ 1: フォルダと表示名を保存する, 2: 分類の表示名を合わせる, 3: 命令部品のloadを呼ぶ, 4: 選択通知と描画を行う ]
    # 引数: [ folder: 読込フォルダ, collection: 分類の内部名 ]
    # 戻り値: [ なし ]
    # }
    def load_folder(self, folder: str, collection: str = "library"):
        self.folder = folder
        label = next((name for name, value in COLLECTION_LABELS.items() if value == collection), None)
        if label:
            self.collection.set(label)
        self.path_text.set(folder)
        self.commander.load(folder, collection)
        self._notify_selection()
        self._render()

    # {
    # 責務: [ 読込済みフォルダを読み直す ]
    # 処理: [ 1: フォルダが設定されていれば同じ分類で読込を依頼する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def reload(self):
        if self.folder:
            self.load_folder(self.folder, COLLECTION_LABELS[self.collection.get()])

    # {
    # 責務: [ 表示分類を変えて、検索条件を適用し直す ]
    # 処理: [ 1: 分類を保存する, 2: apply_queryを呼ぶ ]
    # 引数: [ section: 分類ID ]
    # 戻り値: [ なし ]
    # }
    def set_section(self, section: str):
        self.section = section
        self.apply_query()

    # {
    # 責務: [ 検索語の入力を180ミリ秒後の適用に予約する（入力のたびに再計算しない） ]
    # 処理: [ 1: 既存の予約を取り消す, 2: 180ミリ秒後のapply_queryを予約する ]
    # 引数: [ _args: トレースの引数（未使用） ]
    # 戻り値: [ なし ]
    # }
    def _schedule_filter(self, *_args):
        if self._filter_after:
            self.after_cancel(self._filter_after)
        self._filter_after = self.after(180, self.apply_query)

    # {
    # 責務: [ 検索語・並び順・降順を命令部品へ適用し、表示を更新する ]
    # 処理: [ 1: 予約を取り消す, 2: 条件を命令部品のqueryへ渡す, 3: 選択通知と描画を行う ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def apply_query(self):
        if self._filter_after:
            self.after_cancel(self._filter_after)
            self._filter_after = None
        self.commander.query(self.section, self.query.get(), SORT_LABELS[self.sort.get()], self.descending.get())
        self._notify_selection()
        self._render()

    # {
    # 責務: [ ページを移動し、表示を更新する ]
    # 処理: [ 1: 命令部品のmove_pageを呼ぶ, 2: 選択通知と描画を行う ]
    # 引数: [ delta: ページの移動量 ]
    # 戻り値: [ なし ]
    # }
    def move_page(self, delta: int):
        self.commander.move_page(delta)
        self._notify_selection()
        self._render()

    # {
    # 責務: [ 項目の選択を命令部品へ渡し、グリッドとリストの表示を揃える ]
    # 処理: [ 1: 命令部品のselectで選択を確定する, 2: リストとグリッドの選択表示を揃える, 3: 選択通知を行う ]
    # 引数: [ keys: 選択するID ]
    # 戻り値: [ なし ]
    # }
    def select(self, keys):
        selected = self.commander.select(keys)
        canonical = tuple(item.id for item in selected)
        if self.mode.get() == "リスト" and self.table.selection() != canonical:
            self.table.selection_set(canonical)
        self.grid_view.selected = set(canonical)
        if self.mode.get() == "サムネイル":
            self.grid_view.redraw()
        self._notify_selection()

    # {
    # 責務: [ 選択変更を通知し、先頭項目のプレビュー要求を出す ]
    # 処理: [ 1: プレビュー要求の識別子を進める, 2: 選択をon_selectionへ渡す, 3: 先頭項目の位置0のプレビューを依頼する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _notify_selection(self):
        self._preview_token += 1
        self.on_selection(self.commander.selection())
        self.commander.preview(self._preview_token, 0.0)

    # {
    # 責務: [ 画面を再構築した後に、現在の選択を通知し直す ]
    # 処理: [ 1: 選択通知を行う ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def restore_selection(self):
        self._notify_selection()

    # {
    # 責務: [ 指定された動画位置のプレビューを依頼する ]
    # 処理: [ 1: プレビュー要求の識別子を進める, 2: 命令部品のpreviewへ位置を渡す ]
    # 引数: [ fraction: 動画の位置（0から1） ]
    # 戻り値: [ なし ]
    # }
    def request_preview(self, fraction: float):
        self._preview_token += 1
        self.commander.preview(self._preview_token, fraction)

    # {
    # 責務: [ 選択中の項目のお気に入りを切り替え、表示を更新する ]
    # 処理: [ 1: 命令部品のtoggle_favoritesを呼ぶ, 2: 選択通知と描画を行う ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def toggle_favorites(self):
        self.commander.toggle_favorites()
        self._notify_selection()
        self._render()

    # {
    # 責務: [ リスト表示での選択変更を、命令部品の選択へ反映する ]
    # 処理: [ 1: 描画中・リスト以外なら何もしない, 2: 選択が現在の選択と違う時だけselectへ渡す ]
    # 引数: [ _event: Treeviewのイベント（省略可） ]
    # 戻り値: [ なし ]
    # }
    def _list_selected(self, _event=None):
        if not self._rendering and self.mode.get() == "リスト":
            keys = self.table.selection()
            if keys != tuple(item.id for item in self.commander.selection()):
                self.select(keys)

    # {
    # 責務: [ リストの全項目を選択する（Ctrl+A） ]
    # 処理: [ 1: 全行を選択する, 2: 既定の動作を止める ]
    # 引数: [ _event: キーイベント（省略可） ]
    # 戻り値: [ str: "break" ]
    # }
    def _select_all(self, _event=None):
        self.table.selection_set(self.table.get_children())
        return "break"

    # {
    # 責務: [ 命令部品の現在のページを、表示形式に合わせて描き直す ]
    # 処理: [ 1: 描画中フラグを立てて項目と概要を取る, 2: サムネイルかリストに切り替えて描く, 3: サムネイル要求を出す（リストでは取り消す）, 4: 状態表示とページボタンを更新する, 5: 次の描画時刻を決める ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _render(self):
        self._rendering = True
        before = self.commander.selection()
        items, info = self.commander.view()
        if before != self.commander.selection():
            self._notify_selection()
        selected = tuple(item.id for item in self.commander.selection())
        self._page_token += 1
        self.grid_view.grid_remove()
        self.list_frame.grid_remove()
        if self.mode.get() == "サムネイル":
            self.grid_view.grid(row=0, column=0, sticky="nsew")
            self.grid_view.render(items, selected)
            self.commander.thumbnails(self._page_token)
        else:
            self.list_frame.grid(row=0, column=0, sticky="nsew")
            self.table.delete(*self.table.get_children())
            for item in items:
                stamp = datetime.fromtimestamp(item.modified_ns / 1_000_000_000).strftime("%Y-%m-%d %H:%M")
                self.table.insert("", "end", iid=item.id,
                                  values=(item.name, item.kind, f"{item.size:,} B", stamp, item.collection))
            self.table.selection_set(tuple(key for key in selected if self.table.exists(key)))
            # Cancel queued thumbnails on list mode; keep only selected preview.
            self.commander.thumbnails(self._page_token, False)
        state = "読込中…" if info["loading"] else info["message"]
        self.status.set(f'{info["total"]:,} 件 / {info["page"]+1}/{info["pages"]}頁\n{state}')
        self.previous.configure(state="normal" if info["page"] > 0 else "disabled")
        self.next.configure(state="normal" if info["page"]+1 < info["pages"] else "disabled")
        self._rendering = False
        self._dirty = False
        self._next_render = time.monotonic() + 0.25

    # {
    # 責務: [ Data層の結果を定期的に取り出し、サムネイル・プレビュー・再描画へ反映する ]
    # 処理: [ 1: 閉じていれば何もしない, 2: 結果を取り出す, 3: 現在の要求のサムネイルを表示する, 4: 現在の要求のプレビューをon_previewへ渡す, 5: 必要なら再描画し、次の取得を予約する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _poll(self):
        if self._closed:
            return
        changed, events = self.commander.poll()
        self._dirty = self._dirty or changed
        thumbnail_changed = False
        for event in events:
            if event.kind == "thumbnail" and event.token == self._page_token and event.preview:
                if self.mode.get() == "サムネイル":
                    self.grid_view.set_preview(event.preview)
                    thumbnail_changed = True
            elif event.kind == "preview" and event.token == self._preview_token and event.preview:
                self.on_preview(event.preview)
        if thumbnail_changed:
            self.grid_view.redraw()
        if self._dirty and time.monotonic() >= self._next_render:
            self._render()
        self._after = self.after(60, self._poll)

    # {
    # 責務: [ 予約を取り消し、命令部品を閉じてパネルを終了する（二重に呼んでも安全） ]
    # 処理: [ 1: 閉じたフラグを立てる, 2: 検索と定期取得の予約を取り消す, 3: 命令部品のcloseを呼ぶ ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def close(self):
        if not self._closed:
            self._closed = True
            if self._filter_after:
                self.after_cancel(self._filter_after)
            self.after_cancel(self._after)
            self.commander.close()

    # {
    # 責務: [ このパネル自身が破棄される時に閉じる ]
    # 処理: [ 1: 破棄イベントの対象がこのパネルか確認する, 2: closeを呼ぶ ]
    # 引数: [ event: 破棄イベント ]
    # 戻り値: [ なし ]
    # }
    def _destroyed(self, event):
        if event.widget is self:
            self.close()
