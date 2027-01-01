"""Five-region shell. All Tk work stays on its owning event-loop thread."""
from collections.abc import Callable
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from comfyui_support_tools.applications.main_gui.ui.commander.navigation_commander import NavigationUiCommander
from comfyui_support_tools.applications.main_gui.ui.processing.library_panel import LABELS, LibraryPanel
from comfyui_support_tools.applications.main_gui.ui.processing.workspace_panel import WorkspacePanel
from comfyui_support_tools.applications.main_gui.ui.processing.media_preview_panel import MediaPreviewPanel
from comfyui_support_tools.applications.main_gui.ui.processing.job_queue_panel import JobQueuePanel


# {
# 責務: [ 5領域（ライブラリ・ワークスペース・Inspector・ジョブ・ログ）を持つ新GUIのメイン画面です ]
# フィールド: [ commander: 機能一覧の命令部品, on_open: 旧UIで開く関数, jobs_commander: ジョブ用の命令部品（省略可）, media_selection: 選択中のメディア項目, query: 機能検索文字列の変数, category: カテゴリの変数, visible: 各領域の表示フラグ, vertical: 上下の分割枠, horizontal: 左右の分割枠, library: 分類パネル, workspace: 作業領域, inspector: Inspector領域, inspector_text: Inspectorの説明ラベル, media_preview: メディアの簡易プレビュー, jobs: ジョブ・ログ領域, job_tabs: ジョブとログのタブ, log: UIログ欄, job_panel: ジョブ一覧パネル（未接続ならNone）, toolbar: ツールバー, search: 機能検索欄 ]
# 処理: [ 1: 画面の部品を配置する, 2: 機能一覧と検索に応じて表示を更新する, 3: メディア選択をInspectorへ反映する, 4: 旧UIを開く要求を命令部品へ渡す, 5: ログを上限付きで表示する ]
# }
class ShellWindow(tk.Tk):
    # {
    # 責務: [ 命令部品・旧UIの関数・メディア部品などを受け取り、画面全体を組み立てる ]
    # 処理: [ 1: ウィンドウの大きさと状態を設定する, 2: メニュー・ツールバーを作る, 3: 分割枠と各領域を配置する, 4: 既定の機能一覧を表示し、起動ログを出す ]
    # 引数: [ commander: 機能一覧の命令部品, on_open: 旧UIで開く関数, media: メディア閲覧部品（省略可）, jobs: ジョブ用の命令部品（省略可） ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, commander: NavigationUiCommander, on_open: Callable[[str], None], media=None, jobs=None):
        super().__init__()
        self.commander = commander
        self.on_open = on_open
        self.jobs_commander = jobs
        self.media_selection = ()
        self.title("Kadoka Tools — Workspace Preview")
        self.geometry("1280x800")
        self.minsize(900, 600)
        self.query = tk.StringVar(self)
        self.category = tk.StringVar(self, value="すべて")
        self.visible = {name: tk.BooleanVar(self, value=True) for name in ("library", "inspector", "jobs")}
        self._build_menu()
        self._build_toolbar()
        self.vertical = ttk.Panedwindow(self, orient="vertical")
        self.vertical.pack(fill="both", expand=True, padx=8, pady=8)
        self._initial_layout_pending = True
        self.vertical.bind("<Configure>", self._initialize_layout)
        self.horizontal = ttk.Panedwindow(self.vertical, orient="horizontal")
        self.library = LibraryPanel(self.horizontal, self.select_section)
        self.workspace = WorkspacePanel(self.horizontal, self.open_tool, self.inspect_tool,
                                        media, self.inspect_media, self.render_media_preview)
        self.inspector = ttk.Frame(self.horizontal, padding=12, width=245)
        inspector_canvas = tk.Canvas(self.inspector, highlightthickness=0, width=215)
        inspector_scroll = ttk.Scrollbar(self.inspector, orient="vertical", command=inspector_canvas.yview)
        inspector_scroll.pack(side="right", fill="y")
        inspector_canvas.pack(side="left", fill="both", expand=True)
        inspector_canvas.configure(yscrollcommand=inspector_scroll.set)
        inspector_body = ttk.Frame(inspector_canvas)
        inspector_window = inspector_canvas.create_window(0, 0, window=inspector_body, anchor="nw")
        inspector_body.bind("<Configure>", lambda _event: inspector_canvas.configure(scrollregion=inspector_canvas.bbox("all")))
        inspector_canvas.bind("<Configure>", lambda event: inspector_canvas.itemconfigure(inspector_window, width=event.width))
        ttk.Label(inspector_body, text="INSPECTOR", font=("TkDefaultFont", 11, "bold")).pack(anchor="w")
        self.inspector_text = ttk.Label(inspector_body, text="メディアInspectorは準備中 (#220)\n旧ツールを選ぶと移行先を表示します。", wraplength=205, justify="left")
        self.inspector_text.pack(anchor="w", pady=12)
        self.media_preview = MediaPreviewPanel(inspector_body, self.seek_media)
        if media is not None:
            self.inspector_text.configure(text="メディアを選択すると情報を表示します。")
            self.media_preview.pack(fill="x")
        self.jobs = ttk.Frame(self.vertical, padding=8, height=210)
        self.job_tabs = ttk.Notebook(self.jobs)
        self.job_tabs.pack(fill="both", expand=True)
        job_page = ttk.Frame(self.job_tabs, padding=4)
        log_page = ttk.Frame(self.job_tabs, padding=4)
        self.job_tabs.add(job_page, text="Jobs")
        self.job_tabs.add(log_page, text="UI Log")
        self.log = ScrolledText(log_page, height=5, wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True)
        self.job_panel = None
        if jobs is not None:
            self.job_panel = JobQueuePanel(job_page, jobs, self.append_log)
            self.job_panel.pack(fill="both", expand=True)
        else:
            ttk.Label(job_page, text="Job Queue controller未接続").pack(anchor="w")
        self.horizontal.add(self.library, weight=0)
        self.horizontal.add(self.workspace, weight=1)
        self.horizontal.add(self.inspector, weight=0)
        self.vertical.add(self.horizontal, weight=1)
        self.vertical.add(self.jobs, weight=0)
        self.workspace.render(self.commander.visible_tools())
        self.query.trace_add("write", lambda *_args: self.filter_tools())
        self.update_idletasks()
        self._reset_sashes()
        self.append_log("新GUIを開きました。バックエンドの起動・接続は行いません。")

    # {
    # 責務: [ ファイルと表示のメニューを作る ]
    # 処理: [ 1: 旧UIを開く・終了を項目に入れる, 2: 各領域の表示切替を項目に入れる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _build_menu(self) -> None:
        menu = tk.Menu(self)
        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="旧UIを開く", command=self.open_legacy_home)
        file_menu.add_separator()
        file_menu.add_command(label="終了", command=self.destroy)
        menu.add_cascade(label="ファイル", menu=file_menu)
        view_menu = tk.Menu(menu, tearoff=False)
        for name, label in (("library", "Library"), ("inspector", "Inspector"), ("jobs", "Jobs / Log")):
            view_menu.add_checkbutton(label=label, variable=self.visible[name], command=lambda key=name: self.set_pane_visible(key, self.visible[key].get()))
        menu.add_cascade(label="表示", menu=view_menu)
        self.configure(menu=menu)

    # {
    # 責務: [ 旧UIを開く・機能検索・カテゴリなどを並べたツールバーを作る ]
    # 処理: [ 1: 見出しと旧UIボタンを配置する, 2: 機能検索欄とカテゴリ選択を配置する, 3: Ctrl+Fで検索欄へ移動するよう結びつける ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _build_toolbar(self) -> None:
        self.toolbar = ttk.Frame(self, padding=(16, 10))
        self.toolbar.pack(fill="x")
        ttk.Label(self.toolbar, text="KADOKA TOOLS", font=("TkDefaultFont", 15, "bold")).pack(side="left")
        ttk.Label(self.toolbar, text="Workspace Preview / 段階移行中").pack(side="left", padx=18)
        ttk.Button(self.toolbar, text="旧UIを開く", command=self.open_legacy_home).pack(side="right")
        filters = ttk.Frame(self, padding=(16, 4))
        filters.pack(fill="x")
        ttk.Label(filters, text="機能検索").pack(side="left")
        self.search = ttk.Entry(filters, textvariable=self.query, width=26)
        self.search.pack(side="left", padx=8)
        categories = ttk.Combobox(filters, textvariable=self.category, values=("すべて", *self.commander.categories()), state="readonly", width=16)
        categories.pack(side="left")
        categories.bind("<<ComboboxSelected>>", lambda _event: self.filter_tools())
        ttk.Label(filters, text="Backend API: 未確認 / 自動起動なし").pack(side="right")
        self.bind("<Control-f>", lambda _event: self.search.focus_set())

    # {
    # 責務: [ ライブラリで分類が選ばれた時に、分類の機能一覧と表示を切り替える ]
    # 処理: [ 1: 分類の機能一覧を取得する, 2: 見出しと一覧を更新する, 3: メディア表示へ切り替えて分類を反映する, 4: ログへ残す ]
    # 引数: [ section: 分類ID ]
    # 戻り値: [ なし ]
    # }
    def select_section(self, section: str) -> None:
        tools = self.commander.select_section(section)
        self.workspace.title.configure(text=LABELS[section])
        self.workspace.render(tools)
        self.inspect_tool("")
        if self.workspace.media is not None:
            self.workspace.show_media()
            self.workspace.media.set_section(section)
        self.append_log(f"Library: {LABELS[section]}")

    # {
    # 責務: [ 検索語とカテゴリで機能一覧を絞り込む ]
    # 処理: [ 1: ツール表示へ切り替える, 2: 「すべて」はカテゴリ未指定にする, 3: 絞り込んだ一覧を描き直す, 4: Inspectorのツール表示を初期化する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def filter_tools(self) -> None:
        self.workspace.show_tools()
        category = "" if self.category.get() == "すべて" else self.category.get()
        self.workspace.render(self.commander.filter_tools(self.query.get(), category))
        self.inspect_tool("")

    # {
    # 責務: [ 機能が選ばれた時のInspector表示を更新する（ツール表示中のみ） ]
    # 処理: [ 1: メディア表示中なら何もしない, 2: メディアプレビューを隠して空にする, 3: 選んだ機能の説明または既定の文言を表示する ]
    # 引数: [ tool_id: 選ばれたツールのID（空なら未選択） ]
    # 戻り値: [ なし ]
    # }
    def inspect_tool(self, tool_id: str) -> None:
        if self.workspace.mode != "tools":
            return
        self.media_preview.pack_forget()
        self.media_preview.select(())
        tool = next((item for item in self.commander.visible_tools() if item.id == tool_id), None)
        text = (f"{tool.label}\n\nカテゴリ: {tool.category}\n旧UIで開きます。\nここから処理は実行しません。" if tool else "メディアInspectorは準備中 (#220)\n旧ツールを選ぶと移行先を表示します。")
        self.inspector_text.configure(text=text)

    # {
    # 責務: [ メディア選択をInspector・プレビューへ反映する（メディア表示中のみ） ]
    # 処理: [ 1: 選択を保存する（ツール表示中は空）, 2: プレビューへ渡す, 3: メディア表示中ならプレビューを出し、先頭項目の説明を表示する, 4: 選択変更イベントを発行する ]
    # 引数: [ items: 選択されたメディア項目の列 ]
    # 戻り値: [ なし ]
    # }
    def inspect_media(self, items) -> None:
        # Stable MediaItem tuple is also the contract for the upcoming Action UI.
        self.media_selection = tuple(items) if self.workspace.mode == "media" else ()
        self.media_preview.select(self.media_selection)
        if self.workspace.mode == "media":
            self.media_preview.pack(fill="x")
            text = "メディア未選択"
            if items:
                item = items[0]
                text = (f"{len(items)} 件選択\n{item.name}\n{item.kind} / {item.size:,} B\n"
                        f"{item.path}\n\n表示のみ。編集Actionは準備中 (#220)。")
            self.inspector_text.configure(text=text)
        self.event_generate("<<MediaSelectionChanged>>", when="tail")

    # {
    # 責務: [ メディアのプレビュー結果を、メディア表示中だけプレビュー部品へ渡す ]
    # 処理: [ 1: メディア表示中か確認する, 2: プレビュー部品へ渡す ]
    # 引数: [ preview: MediaPreview（PNGまたはエラー） ]
    # 戻り値: [ なし ]
    # }
    def render_media_preview(self, preview) -> None:
        if self.workspace.mode == "media":
            self.media_preview.render(preview)

    # {
    # 責務: [ プレビューの位置変更を、メディア部品のプレビュー要求へ渡す ]
    # 処理: [ 1: メディア部品があるか確認する, 2: 割合をrequest_previewへ渡す ]
    # 引数: [ fraction: 動画の位置（0から1） ]
    # 戻り値: [ なし ]
    # }
    def seek_media(self, fraction: float) -> None:
        if self.workspace.media is not None:
            self.workspace.media.request_preview(fraction)

    # {
    # 責務: [ 機能を開く要求を命令部品で受け付け、旧UIへ渡す ]
    # 処理: [ 1: 命令部品のrequest_openでIDを確定する, 2: 旧UIのオープン関数へ渡す, 3: 失敗はログへ出す ]
    # 引数: [ tool_id: 開く機能のID ]
    # 戻り値: [ なし ]
    # }
    def open_tool(self, tool_id: str) -> None:
        try:
            target = self.commander.request_open(tool_id)
            self.on_open(target)
        except (ValueError, OSError) as exc:
            self.append_log(f"旧UIを開けません: {exc}")

    # {
    # 責務: [ 旧UIのホーム画面を開く ]
    # 処理: [ 1: 空の指定でon_openを呼ぶ ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def open_legacy_home(self) -> None:
        self.on_open("")

    # {
    # 責務: [ 指定した領域の表示・非表示を切り替え、分割枠を整える ]
    # 処理: [ 1: 未知の領域名を拒否する, 2: 表示フラグを更新する, 3: 表示なら分割枠へ追加し、非表示なら外す, 4: 次の描画後に分割位置を整える ]
    # 引数: [ name: 領域名（library・inspector・jobs）, visible: 表示するか ]
    # 戻り値: [ なし ]
    # }
    def set_pane_visible(self, name: str, visible: bool) -> None:
        if name not in self.visible:
            raise ValueError(f"Unknown pane: {name}")
        self.visible[name].set(visible)
        pane = getattr(self, name)
        parent = self.vertical if name == "jobs" else self.horizontal
        present = str(pane) in parent.panes()
        if present and not visible:
            parent.forget(pane)
        elif not present and visible:
            parent.insert(0 if name == "library" else "end", pane, weight=0)
        self.after_idle(self._reset_sashes)

    # {
    # 責務: [ 初回の大きさ確定後に、分割位置を一度だけ設定する（Windows対策） ]
    # 処理: [ 1: 初回待ちでなく十分な大きさか確認する, 2: 待ちを解除して分割位置の設定を予約する ]
    # 引数: [ event: 大きさ変更イベント ]
    # 戻り値: [ なし ]
    # }
    def _initialize_layout(self, event: tk.Event) -> None:
        # On Windows geometry is negotiated after construction. Never freeze the
        # initial sash positions while a Panedwindow still measures 1 x 1.
        if self._initial_layout_pending and event.width > 700 and event.height > 400:
            self._initial_layout_pending = False
            self.after_idle(self._reset_sashes)

    # {
    # 責務: [ 表示中の領域に合わせて上下・左右の分割位置を設定する ]
    # 処理: [ 1: ジョブ領域の高さを決めて上の分割位置を設定する, 2: 描画を更新する, 3: ライブラリとInspectorの幅を設定する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def _reset_sashes(self) -> None:
        # Size the outer pane first; the horizontal pane may still be unmapped.
        if self.visible["jobs"].get():
            self.vertical.sashpos(0, max(300, self.vertical.winfo_height() - 210))
        self.update_idletasks()
        if self.visible["library"].get():
            self.horizontal.sashpos(0, 210)
        if self.visible["inspector"].get():
            self.horizontal.sashpos(len(self.horizontal.panes()) - 2, max(420, self.horizontal.winfo_width() - 245))

    # {
    # 責務: [ UIログへ1行追加し、200行を超えたら古い行を消す ]
    # 処理: [ 1: 編集可能にして末尾へ追加する, 2: 201行以上なら先頭を消す, 3: 末尾へスクロールして読み取り専用に戻す ]
    # 引数: [ message: 追加する文字列 ]
    # 戻り値: [ なし ]
    # }
    def append_log(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", message + "\n")
        if int(self.log.index("end-1c").split(".")[0]) > 200:
            self.log.delete("1.0", "2.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    # {
    # 責務: [ ジョブパネルとジョブ用の命令部品を閉じてから画面を破棄する ]
    # 処理: [ 1: ジョブパネルがあれば閉じる, 2: ジョブ用の命令部品があれば閉じる, 3: 親の破棄処理を行う ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def destroy(self) -> None:
        if getattr(self, "job_panel", None) is not None:
            self.job_panel.close()
        if getattr(self, "jobs_commander", None) is not None:
            self.jobs_commander.close()
        super().destroy()
