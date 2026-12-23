"""Page-bounded thumbnail grid, with mouse/keyboard multi-selection."""
import base64
import math
import tkinter as tk
from tkinter import ttk


# {
# 責務: [ ページ単位のサムネイルをグリッド表示し、マウスとキーボードの複数選択を扱うウィジェットです ]
# フィールド: [ CELL_W: セルの幅（154）, CELL_H: セルの高さ（166）, on_select: 選択変更時の関数, items: 表示中の項目列, selected: 選択中のID集合, images: ID別のサムネイル画像, anchor: 範囲選択の起点, columns: 列数, canvas: 描画用Canvas ]
# 処理: [ 1: 項目とサムネイルを受け取り描画する, 2: クリックとキー操作で選択を変える, 3: 選択変更をコールバックへ渡す ]
# }
class MediaGrid(ttk.Frame):
    CELL_W, CELL_H = 154, 166

    # {
    # 責務: [ 親ウィジェット・選択コールバックを受け取り、Canvasと操作イベントを作る ]
    # 処理: [ 1: 初期状態を設定する, 2: CanvasとScrollbarを配置する, 3: マウス・キーのイベントを結びつける ]
    # 引数: [ master: 親ウィジェット, on_select: 選択変更時の関数 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, master, on_select):
        super().__init__(master)
        self.on_select = on_select
        self.items = ()
        self.selected = set()
        self.images = {}
        self.anchor = 0
        self.columns = 1
        self.canvas = tk.Canvas(self, highlightthickness=0, takefocus=True)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.canvas.bind("<Configure>", lambda _event: self.redraw())
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Control-a>", self._all)
        for key in ("Left", "Right", "Up", "Down", "Home", "End"):
            self.canvas.bind("<" + key + ">", self._key)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", lambda _event: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda _event: self.canvas.yview_scroll(1, "units"))

    # {
    # 責務: [ 表示項目と選択状態を置き換えて再描画する ]
    # 処理: [ 1: 項目と選択を保存する, 2: サムネイルを空にし先頭へ戻す, 3: redrawで描画する ]
    # 引数: [ items: 表示する項目列, selected: 選択中のID ]
    # 戻り値: [ なし ]
    # }
    def render(self, items, selected):
        self.items = items
        self.selected = set(selected)
        self.images = {}
        self.anchor = 0
        self.canvas.yview_moveto(0)
        self.redraw()

    # {
    # 責務: [ 1件分のプレビューPNGを画像として保存する ]
    # 処理: [ 1: PNGがあれば画像を作って保存する, 2: 無ければ読込不可として空を保存する ]
    # 引数: [ preview: MediaPreview（PNGまたはエラー） ]
    # 戻り値: [ なし ]
    # }
    def set_preview(self, preview):
        if preview.png:
            self.images[preview.item_id] = tk.PhotoImage(master=self.canvas, data=base64.b64encode(preview.png))
        else:
            self.images[preview.item_id] = None

    # {
    # 責務: [ 現在の幅から列数を決め、全セルを描き直す ]
    # 処理: [ 1: 列数と行数を計算する, 2: スクロール範囲と配色を設定する, 3: 各項目の枠・画像または代替文字・ファイル名を描く ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def redraw(self):
        canvas = self.canvas
        canvas.delete("all")
        self.columns = max(1, canvas.winfo_width() // self.CELL_W)
        rows = math.ceil(len(self.items) / self.columns)
        canvas.configure(scrollregion=(0, 0, self.columns * self.CELL_W, rows * self.CELL_H))
        style = ttk.Style(self)
        background = style.lookup("TFrame", "background") or "#f0f0f0"
        foreground = style.lookup("TLabel", "foreground") or "#202020"
        selection_bg = style.lookup("Treeview", "background", ("selected",)) or "#2d60a5"
        selection_fg = style.lookup("Treeview", "foreground", ("selected",)) or "#ffffff"
        canvas.configure(background=background)
        for index, item in enumerate(self.items):
            x = (index % self.columns) * self.CELL_W
            y = (index // self.columns) * self.CELL_H
            selected = item.id in self.selected
            fg = selection_fg if selected else foreground
            canvas.create_rectangle(x+3, y+3, x+self.CELL_W-3, y+self.CELL_H-3,
                                    fill=selection_bg if selected else background, outline=foreground)
            photo = self.images.get(item.id)
            if photo:
                canvas.create_image(x+77, y+66, image=photo)
            else:
                caption = "IMAGE" if item.kind == "image" else "VIDEO"
                if item.id in self.images:
                    caption += " / 読込不可"
                canvas.create_text(x+77, y+65, text=caption, fill=fg)
            canvas.create_text(x+77, y+141, text=item.name[:36], width=144, fill=fg)

    # {
    # 責務: [ 指定位置の項目を選択状態に反映する（Ctrl・Shiftの組合せに対応） ]
    # 処理: [ 1: 範囲外なら何もしない, 2: Shiftなら起点からの範囲を選ぶ, 3: Ctrlなら選択を反転する, 4: 通常は1件だけ選ぶ, 5: 再描画して選択を通知する ]
    # 引数: [ index: 項目の位置, control: Ctrlが押されたか, shift: Shiftが押されたか ]
    # 戻り値: [ なし ]
    # }
    def _choose(self, index, control=False, shift=False):
        if not 0 <= index < len(self.items):
            return
        if shift:
            start, end = sorted((self.anchor, index))
            keys = {item.id for item in self.items[start:end+1]}
            self.selected = self.selected | keys if control else keys
        elif control:
            key = self.items[index].id
            self.selected.symmetric_difference_update({key})
            self.anchor = index
        else:
            self.selected = {self.items[index].id}
            self.anchor = index
        self.redraw()
        self.on_select(tuple(item.id for item in self.items if item.id in self.selected))

    # {
    # 責務: [ クリックされたセルを特定して選択する ]
    # 処理: [ 1: Canvasへフォーカスを移す, 2: クリック位置から行と列を求める, 3: 列が有効なら_chooseへ渡す ]
    # 引数: [ event: マウスイベント ]
    # 戻り値: [ なし ]
    # }
    def _click(self, event):
        self.canvas.focus_set()
        row = int(self.canvas.canvasy(event.y)) // self.CELL_H
        column = int(self.canvas.canvasx(event.x)) // self.CELL_W
        if column < self.columns:
            self._choose(row * self.columns + column, bool(event.state & 4), bool(event.state & 1))

    # {
    # 責務: [ 全項目を選択する（Ctrl+A） ]
    # 処理: [ 1: 全IDを選択集合にする, 2: 再描画して通知する, 3: 既定の動作を止める ]
    # 引数: [ _event: キーイベント（省略可） ]
    # 戻り値: [ str: "break" ]
    # }
    def _all(self, _event=None):
        self.selected = {item.id for item in self.items}
        self.redraw()
        self.on_select(tuple(item.id for item in self.items))
        return "break"

    # {
    # 責務: [ 矢印・Home・Endキーで選択位置を動かす ]
    # 処理: [ 1: キーに応じて移動先の位置を決める, 2: 範囲内に収めて_chooseへ渡す, 3: Shiftが無ければ起点を更新する, 4: 移動先が見えるようスクロールする ]
    # 引数: [ event: キーイベント ]
    # 戻り値: [ str: "break" ]
    # }
    def _key(self, event):
        index = self.anchor
        if event.keysym == "Home":
            index = 0
        elif event.keysym == "End":
            index = len(self.items)-1
        else:
            index += {"Left": -1, "Right": 1, "Up": -self.columns, "Down": self.columns}[event.keysym]
        self._choose(max(0, min(len(self.items)-1, index)), shift=bool(event.state & 1))
        if not event.state & 1:
            self.anchor = max(0, min(len(self.items)-1, index))
        rows = max(1, math.ceil(len(self.items) / self.columns))
        self.canvas.yview_moveto((max(0, index) // self.columns) / rows)
        return "break"

    # {
    # 責務: [ マウスホイールでグリッドを上下にスクロールする ]
    # 処理: [ 1: 回転方向からスクロール量を決める, 2: Canvasをスクロールする ]
    # 引数: [ event: マウスホイールのイベント ]
    # 戻り値: [ str: "break" ]
    # }
    def _wheel(self, event):
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"
