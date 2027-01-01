"""Opt-in shell extension: one Action dispatcher for Inspector, toolbar and menu."""
import tkinter as tk
from tkinter import ttk

from comfyui_support_tools.applications.main_gui.ui.processing.shell_window import ShellWindow
from comfyui_support_tools.applications.main_gui.ui.processing.inspector_panel import InspectorPanel


# {
# 責務: [ Inspector用のAction操作（メニュー・右クリック・ツールバー）を1つの入口にまとめる、ShellWindowの拡張です ]
# フィールド: [ action_panel: Inspectorの操作パネル, action_menu: Actionsメニュー, context_menu: 右クリックメニュー ]
# 処理: [ 1: 親のシェル画面を初期化する, 2: Actionパネルとメニューを追加する, 3: メディア一覧の右クリック・Shift+F10を結びつける, 4: 選択変更に合わせてパネルの表示を切り替える ]
# }
class InspectorShellWindow(ShellWindow):
    # {
    # 責務: [ 親のシェル画面にInspector操作を追加して初期化する ]
    # 処理: [ 1: 親クラスの初期化を行う, 2: InspectorPanelを作って配置する, 3: ツールバーにActionsメニューを作る, 4: メディア一覧の右クリックなどを結びつける ]
    # 引数: [ commander: 画面の命令部品, on_open: 旧UIで開く時の関数, media: メディア閲覧部品, inspector: Inspectorの命令部品, jobs: ジョブ一覧部品（省略可） ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, commander, on_open, media, inspector, jobs=None):
        super().__init__(commander, on_open, media, jobs)
        self.action_panel = InspectorPanel(self.inspector_text.master, inspector, self.append_log)
        self.action_panel.pack(fill="x", before=self.media_preview)
        self.action_panel.select(self.media_selection)
        button = ttk.Menubutton(self.toolbar, text="Actions")
        button.pack(side="right", padx=6)
        self.action_menu = tk.Menu(button, tearoff=False)
        self.action_menu.configure(postcommand=lambda: self.action_panel.fill_menu(self.action_menu))
        button.configure(menu=self.action_menu)
        self.context_menu = tk.Menu(self, tearoff=False)
        browser = self.workspace.media
        browser.grid_view.canvas.bind("<Button-3>", self._grid_context, add=True)
        browser.table.bind("<Button-3>", self._list_context, add=True)
        browser.grid_view.canvas.bind("<Shift-F10>", self._keyboard_context, add=True)
        browser.table.bind("<Shift-F10>", self._keyboard_context, add=True)

    # {
    # 責務: [ メディアの選択を反映し、Inspector操作パネルと情報表示を更新する ]
    # 処理: [ 1: 親の処理を実行する, 2: 操作パネルへ選択を渡す, 3: メディア表示中だけパネルを見せる, 4: 先頭項目の情報を表示する ]
    # 引数: [ items: 選択されたメディア項目の列 ]
    # 戻り値: [ なし ]
    # }
    def inspect_media(self, items):
        super().inspect_media(items)
        if hasattr(self, "action_panel"):
            self.action_panel.select(self.media_selection)
            if self.workspace.mode == "media":
                self.action_panel.pack(fill="x", before=self.media_preview)
            else:
                self.action_panel.pack_forget()
        if self.media_selection:
            item = self.media_selection[0]
            self.inspector_text.configure(text=f"{len(self.media_selection)}件選択\n{item.name}\n"
                                               f"{item.kind} / {item.size:,} B\n{item.path}")

    # {
    # 責務: [ ツールの選択を反映し、ツール表示中は操作パネルを隠す ]
    # 処理: [ 1: 親の処理を実行する, 2: 操作パネルの選択を空にする, 3: パネルを隠す ]
    # 引数: [ tool_id: 選択されたツールのID ]
    # 戻り値: [ なし ]
    # }
    def inspect_tool(self, tool_id):
        super().inspect_tool(tool_id)
        if hasattr(self, "action_panel") and self.workspace.mode == "tools":
            self.action_panel.select(())
            self.action_panel.pack_forget()

    # {
    # 責務: [ 右クリックメニューを内容を更新して表示する ]
    # 処理: [ 1: メニューの項目を操作パネルから作る, 2: マウス位置に表示する, 3: 閉じた後にグラブを解除する ]
    # 引数: [ x: 画面上のx座標, y: 画面上のy座標 ]
    # 戻り値: [ str: "break"（既定の動作を止める） ]
    # }
    def _popup(self, x, y):
        self.action_panel.fill_menu(self.context_menu)
        try:
            self.context_menu.tk_popup(x, y)
        finally:
            self.context_menu.grab_release()
        return "break"

    # {
    # 責務: [ グリッド上で右クリックされた位置の項目を選択してメニューを出す ]
    # 処理: [ 1: クリック位置のセルを求める, 2: 項目の上なら未選択なら選択する, 3: 空白なら選択を解除する, 4: 右クリックメニューを表示する ]
    # 引数: [ event: マウスイベント ]
    # 戻り値: [ str: "break" ]
    # }
    def _grid_context(self, event):
        grid = self.workspace.media.grid_view
        column = int(grid.canvas.canvasx(event.x)) // grid.CELL_W
        row = int(grid.canvas.canvasy(event.y)) // grid.CELL_H
        index = row * grid.columns + column
        if 0 <= column < grid.columns and 0 <= index < len(grid.items):
            item = grid.items[index]
            if item.id not in grid.selected:
                grid._choose(index)
        else:
            self.workspace.media.select(())
        return self._popup(event.x_root, event.y_root)

    # {
    # 責務: [ 一覧（表）上で右クリックされた行を選択してメニューを出す ]
    # 処理: [ 1: クリックされた行のキーを求める, 2: 空白なら選択を解除する, 3: 未選択の行なら選択する, 4: 右クリックメニューを表示する ]
    # 引数: [ event: マウスイベント ]
    # 戻り値: [ str: "break" ]
    # }
    def _list_context(self, event):
        browser = self.workspace.media
        key = browser.table.identify_row(event.y)
        if not key:
            browser.select(())
        elif key not in browser.table.selection():
            browser.select((key,))
        return self._popup(event.x_root, event.y_root)

    # {
    # 責務: [ キーボードの右クリック相当（Shift+F10）で、現在の位置にメニューを出す ]
    # 処理: [ 1: イベント元の位置を求める, 2: 少しずらした位置で_popupを呼ぶ ]
    # 引数: [ event: キーイベント ]
    # 戻り値: [ str: "break" ]
    # }
    def _keyboard_context(self, event):
        return self._popup(event.widget.winfo_rootx()+20, event.widget.winfo_rooty()+20)

    # {
    # 責務: [ 操作パネルを閉じてから画面を破棄する ]
    # 処理: [ 1: 操作パネルがあれば閉じる, 2: 親の破棄処理を行う ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def destroy(self):
        if hasattr(self, "action_panel"):
            self.action_panel.close()
        super().destroy()
