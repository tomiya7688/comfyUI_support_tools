import tkinter as tk
from tkinter import ttk


class TabNavigation(ttk.Frame):
    """横幅を超えるタブボタンを横スクロールで扱うナビゲーション。"""

    # {
    #   責務: [__init__: タブボタンを横スクロールできる領域を作る]
    #   処理: [1: 親の部品を初期化する, 2: キャンバスと横スクロールバーを作って連結する]
    #   引数: [master: 親widget]
    #   戻り値: []
    # }
    def __init__(self, master):
        super().__init__(master)
        self.canvas = tk.Canvas(self, height=70, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self.scrollbar.set)
        self.canvas.pack(fill="x", expand=True)
        self.scrollbar.pack(fill="x")
        self.content = ttk.Frame(self.canvas)
        self.first_row = ttk.Frame(self.content)
        self.second_row = ttk.Frame(self.content)
        self.first_row.pack(anchor="w")
        self.second_row.pack(anchor="w")
        self.window = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.content.bind("<Configure>", self._update_scroll_region)
        self.canvas.bind("<Shift-MouseWheel>", self._scroll_horizontal)

    # {
    #   責務: [reveal: 選んだタブのボタンが横幅の中に見えるよう、横スクロールを合わせる]
    #   処理: [1: ボタンの位置と全体の幅を求める, 2: 左端が見える位置へ表示を移す]
    #   引数: [self: ナビゲーション, widget: 見せたいボタンを含む部品]
    #   戻り値: []
    # }
    def reveal(self, widget) -> None:
        self.update_idletasks()
        total = max(1, self.content.winfo_width())
        left = widget.winfo_rootx() - self.content.winfo_rootx()
        self.canvas.xview_moveto(max(0.0, (left - 24) / total))

    def _update_scroll_region(self, _event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _scroll_horizontal(self, event):
        self.canvas.xview_scroll(-1 if event.delta > 0 else 1, "units")
