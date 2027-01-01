"""Library navigation for local media and legacy-tool migration."""
from collections.abc import Callable
import tkinter as tk
from tkinter import ttk

LABELS = {
    "all": "All / すべて", "images": "Images / 画像", "videos": "Videos / 動画",
    "dataset": "Dataset", "generated": "Generated / 生成物",
    "favorites": "Favorites / お気に入り", "recent": "Recent / 最近使用",
}


# {
# 責務: [ 左側のLIBRARY一覧（すべて・画像・動画・Dataset・生成物・お気に入り・最近使用）を表示するパネルです ]
# フィールド: [ tree: 分類一覧のTreeview ]
# 処理: [ 1: 分類名を一覧に並べる, 2: 選択変更を選択コールバックへ渡す ]
# }
class LibraryPanel(ttk.Frame):
    # {
    # 責務: [ 親ウィジェットと選択時のコールバックを受け取り、一覧を組み立てる ]
    # 処理: [ 1: 見出しとTreeviewを作る, 2: LABELSの分類を入れ、既定で「all」を選ぶ, 3: 選択変更を_selectedへ結びつける ]
    # 引数: [ master: 親ウィジェット, on_select: 分類が選ばれた時の関数 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, master: tk.Misc, on_select: Callable[[str], None]):
        super().__init__(master, padding=12, width=210)
        ttk.Label(self, text="LIBRARY", font=("TkDefaultFont", 11, "bold")).pack(anchor="w", pady=(0, 12))
        self.tree = ttk.Treeview(self, show="tree", selectmode="browse", height=9)
        self.tree.column("#0", width=175, minwidth=100)
        self.tree.pack(fill="both", expand=True)
        for key, label in LABELS.items():
            self.tree.insert("", "end", iid=key, text=label)
        self.tree.selection_set("all")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._selected(on_select))
        ttk.Label(self, text="Media: 選択フォルダ内\n★ / Recent: 今回のセッション\n旧ツール一覧も切替可能", wraplength=180).pack(anchor="w", pady=12)

    # {
    # 責務: [ 現在選ばれている分類のIDを選択コールバックへ渡す ]
    # 処理: [ 1: 選択中の項目を取る, 2: あればon_selectへ最初のIDを渡す ]
    # 引数: [ on_select: 分類が選ばれた時の関数 ]
    # 戻り値: [ なし ]
    # }
    def _selected(self, on_select: Callable[[str], None]) -> None:
        selection = self.tree.selection()
        if selection:
            on_select(selection[0])
