"""Fixed media/tools views; feature migration never adds more top-level tabs."""
from collections.abc import Callable
import tkinter as tk
from tkinter import ttk

from comfyui_support_tools.shared.contracts.tool_entry import ToolEntry
from comfyui_support_tools.applications.main_gui.ui.processing.media_browser_panel import MediaBrowserPanel


# {
# 責務: [ 「メディア」と「旧ツール一覧」の2つの固定表示を切り替える作業領域です（タブを増やさない） ]
# フィールド: [ title: 見出しラベル, mode: 表示中のモード（media・tools）, _on_tool_select: ツール選択時の関数, _on_media_select: メディア選択時の関数, tools_frame: 旧ツール一覧の表示部品, media: メディア閲覧パネル（無効時はNone）, tree: ツール一覧のTreeview, empty: 件数表示ラベル, open_button: 旧UIで開くボタン ]
# 処理: [ 1: 見出しと切替ボタンを作る, 2: ツール一覧とメディア閲覧を配置する, 3: 初期モードを決める ]
# }
class WorkspacePanel(ttk.Frame):
    # {
    # 責務: [ コールバックと任意のメディアパネルを受け取り、画面部品を組み立てる ]
    # 処理: [ 1: 見出し・モード・コールバックを保存する, 2: メディアがあればMediaBrowserPanelを作る, 3: ツール一覧のTreeviewとスクロールバーを作る, 4: ダブルクリック・Enter・選択変更を結びつける ]
    # 引数: [ master: 親ウィジェット, on_open: 旧UIで開く時の関数, on_select: ツール選択時の関数, media: メディア閲覧の部品（省略可）, on_media_select: メディア選択時の関数（省略可）, on_media_preview: メディアプレビュー要求の関数（省略可） ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, master: tk.Misc, on_open: Callable[[str], None], on_select: Callable[[str], None],
                 media=None, on_media_select=None, on_media_preview=None):
        super().__init__(master, padding=16)
        self.title = ttk.Label(self, text="All / すべて", font=("TkDefaultFont", 18, "bold"))
        self.title.pack(anchor="w")
        self.mode = "tools"
        self._on_tool_select = on_select
        self._on_media_select = on_media_select
        switches = ttk.Frame(self)
        switches.pack(fill="x", pady=6)
        self.tools_frame = ttk.Frame(self)
        self.media = None
        if media is not None:
            self.media = MediaBrowserPanel(self, media, on_media_select, on_media_preview)
            ttk.Button(switches, text="メディア", command=self.show_media).pack(side="left")
        ttk.Button(switches, text="旧ツール一覧", command=self.show_tools).pack(side="left", padx=4)
        ttk.Label(self.tools_frame, text="移行中のツール — 旧UIで開きます", font=("TkDefaultFont", 11, "bold")).pack(anchor="w", pady=(0, 8))
        table = ttk.Frame(self.tools_frame)
        table.pack(fill="both", expand=True)
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=("name", "category"), show="headings", selectmode="browse")
        self.tree.heading("name", text="機能")
        self.tree.heading("category", text="カテゴリ")
        self.tree.column("name", width=250, minwidth=130)
        self.tree.column("category", width=130, minwidth=90)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.empty = ttk.Label(self.tools_frame, text="")
        self.empty.pack(anchor="w", pady=6)
        self.open_button = ttk.Button(self.tools_frame, text="選択した機能を旧UIで開く", command=lambda: self._open(on_open), state="disabled")
        self.open_button.pack(anchor="w")
        self.tree.bind("<Double-1>", lambda _event: self._open(on_open))
        self.tree.bind("<Return>", lambda _event: self._open(on_open))
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._selected(on_select))
        if self.media is not None:
            self.mode = "media"
            self.media.pack(fill="both", expand=True)
        else:
            self.tools_frame.pack(fill="both", expand=True)

    # {
    # 責務: [ メディア表示に切り替え、ツール一覧を隠す ]
    # 処理: [ 1: メディアパネルがあれば表示モードを変える, 2: ツール一覧を隠してメディアを表示する, 3: 選択を復元する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def show_media(self):
        if self.media is not None:
            self.mode = "media"
            self.tools_frame.pack_forget()
            self.media.pack(fill="both", expand=True)
            self.media.restore_selection()

    # {
    # 責務: [ 旧ツール一覧に切り替え、メディアの選択を解除する ]
    # 処理: [ 1: モードをtoolsにする, 2: メディアを隠して選択を空にする, 3: ツール一覧を表示し、選択中のツールIDを通知する ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def show_tools(self):
        self.mode = "tools"
        if self.media is not None:
            self.media.pack_forget()
            self._on_media_select(())
        self.tools_frame.pack(fill="both", expand=True)
        selection = self.tree.selection()
        self._on_tool_select(selection[0] if selection else "")

    # {
    # 責務: [ ツール一覧を指定内容で描き直す ]
    # 処理: [ 1: 現在の選択を覚える, 2: 行を全て消して並べ直す, 3: 選択を戻し、件数または該当なしの表示を更新する ]
    # 引数: [ tools: 表示するツールの列 ]
    # 戻り値: [ なし ]
    # }
    def render(self, tools: tuple[ToolEntry, ...]) -> None:
        selection = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for tool in tools:
            self.tree.insert("", "end", iid=tool.id, values=(tool.label, tool.category))
        self.open_button.configure(state="disabled")
        if selection and self.tree.exists(selection[0]):
            self.tree.selection_set(selection[0])
        self.empty.configure(text=f"{len(tools)} 件" if tools else "該当する機能はありません。検索条件やRecentを確認してください。")

    # {
    # 責務: [ ツールの選択変更を反映し、選択コールバックへ通知する ]
    # 処理: [ 1: 旧UIボタンの有効・無効を選択状態に合わせる, 2: 選択中のIDを通知する ]
    # 引数: [ on_select: ツール選択時の関数 ]
    # 戻り値: [ なし ]
    # }
    def _selected(self, on_select: Callable[[str], None]) -> None:
        selection = self.tree.selection()
        self.open_button.configure(state="normal" if selection else "disabled")
        on_select(selection[0] if selection else "")

    # {
    # 責務: [ 選択中のツールを旧UIで開く ]
    # 処理: [ 1: 選択があるか確認する, 2: 選択IDをon_openへ渡す ]
    # 引数: [ on_open: 旧UIで開く時の関数 ]
    # 戻り値: [ なし ]
    # }
    def _open(self, on_open: Callable[[str], None]) -> None:
        selection = self.tree.selection()
        if selection:
            on_open(selection[0])
