from __future__ import annotations

from tkinter import ttk


# {
#   責務: [子部品を幅に合わせて複数行へ折り返して配置する行]
#   フィールド: [controls: 追加済みの子部品の一覧]
# }
class ResponsiveButtonRow(ttk.Frame):
    """Wrap child controls onto additional rows when the available width is small."""

    # {
    #   責務: [空の折り返し行を作り、幅が変わった時に再配置する]
    #   処理: [1: 親のttk.Frameを初期化する, 2: controlsを空で作る, 3: <Configure>で_layoutへ接続する]
    #   引数: [master: 親widget, kwargs: 親frameへ渡す設定]
    #   戻り値: [None]
    # }
    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.controls = []
        self.bind("<Configure>", self._layout)

    # {
    #   責務: [子部品を末尾へ追加し、すぐに配置する]
    #   処理: [1: controlsへ追加する, 2: _layoutで配置し直す, 3: 追加した部品を返す]
    #   引数: [control: 追加するwidget]
    #   戻り値: [追加したcontrol]
    # }
    def add(self, control):
        self.controls.append(control)
        self._layout()
        return control

    # {
    #   責務: [幅に応じて子部品をgridへ折り返して配置する]
    #   処理: [1: 子部品が無ければ何もしない, 2: 幅と各部品の必要幅を求める, 3: 行に収まらなければ次の行へ移す, 4: gridで配置し、余った列のweightを0にする]
    #   引数: [_event: Configureイベント（未使用可）]
    #   戻り値: [None]
    #   副作用: [grid配置を変更する]
    # }
    def _layout(self, _event=None):
        if not self.controls:
            return
        width = max(1, self.winfo_width())
        row = column = used = 0
        for control in self.controls:
            requested = max(80, control.winfo_reqwidth()) + 8
            if column and used + requested > width:
                row += 1; column = 0; used = 0
            control.grid(row=row, column=column, padx=4, pady=2, sticky="w")
            used += requested; column += 1
        for index in range(column):
            self.columnconfigure(index, weight=0)
