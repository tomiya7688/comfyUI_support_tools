from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from src.comfyui_support_tools.applications.character_registry.ui.messenger.character_registry_ui_messenger import (
    CharacterRegistryUiMessenger,
)
from src.comfyui_support_tools.applications.character_registry.ui.processing.character_registry_panel import (
    CharacterRegistryPanel,
)
from src.comfyui_support_tools.applications.character_registry.ui.processing.character_registry_path_settings_store import (
    CharacterRegistryPathSettingsStore,
)

from ..context import USER_INPUT_DIR, WILDCARDS_DIR


# {
#   責務: [CharacterRegistryTab: 既存Tabbed ToolsへCharacter Registry UIを接続する]
#   フィールド: [panel: 検索・分類確認・登録を行うCharacterRegistryPanel]
# }
class CharacterRegistryTab(ttk.Frame):
    # {
    #   責務: [__init__: Character Registryのcomposition rootを構成する]
    #   処理: [user_data内の設定pathを解決し, API messengerとpanelを接続する]
    #   引数: [self: tab, master: Tk parent]
    #   戻り値: []
    # }
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master)
        # パネルは縦に長いため、ウィンドウが低くても下端の登録まで見えるようスクロール領域に入れる。
        self._canvas = tk.Canvas(self, highlightthickness=0)
        self._scrollbar = ttk.Scrollbar(self, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._scrollbar.set)
        self._scrollbar.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)
        settings_path = USER_INPUT_DIR / "config" / "common" / "character_registry.json"
        settings_store = CharacterRegistryPathSettingsStore(settings_path)
        self.panel = CharacterRegistryPanel(
            self._canvas,
            CharacterRegistryUiMessenger(),
            settings_store,
            WILDCARDS_DIR,
        )
        self._window_id = self._canvas.create_window((0, 0), window=self.panel, anchor="nw")
        self.panel.bind("<Configure>", self._on_panel_configure)
        self._canvas.bind("<Configure>", self._on_canvas_configure)
        self._canvas.bind("<Enter>", self._bind_mousewheel)
        self._canvas.bind("<Leave>", self._unbind_mousewheel)

    # {
    #   責務: [_on_panel_configure: パネルの実寸が変わった時にスクロール範囲を合わせる]
    #   処理: [canvasのscrollregionをcanvas上の全項目の境界に設定する]
    #   引数: [self: tab, event: Tk Configureイベント]
    #   戻り値: []
    # }
    def _on_panel_configure(self, event: tk.Event) -> None:
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    # {
    #   責務: [_on_canvas_configure: canvasの幅に合わせてパネルの幅を揃える]
    #   処理: [パネルを置いたwindow項目の幅をcanvasの幅へ設定する]
    #   引数: [self: tab, event: Tk Configureイベント]
    #   戻り値: []
    # }
    def _on_canvas_configure(self, event: tk.Event) -> None:
        self._canvas.itemconfigure(self._window_id, width=event.width)

    # {
    #   責務: [_bind_mousewheel: canvasにマウスが入った時だけホイール操作を有効にする]
    #   処理: [全体のMouseWheelをこのtabのスクロールへ向ける]
    #   引数: [self: tab, event: Tk Enterイベント]
    #   戻り値: []
    # }
    def _bind_mousewheel(self, event: tk.Event) -> None:
        self._canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    # {
    #   責務: [_unbind_mousewheel: canvasからマウスが出た時にホイールの横取りを解除する]
    #   処理: [全体のMouseWheel割り当てを解除する]
    #   引数: [self: tab, event: Tk Leaveイベント]
    #   戻り値: []
    # }
    def _unbind_mousewheel(self, event: tk.Event) -> None:
        self._canvas.unbind_all("<MouseWheel>")

    # {
    #   責務: [_on_mousewheel: ホイールの回転量に応じてパネルを縦にスクロールする]
    #   処理: [deltaを120単位の行数へ換算してcanvasをyview_scrollする]
    #   引数: [self: tab, event: Tk MouseWheelイベント]
    #   戻り値: []
    # }
    def _on_mousewheel(self, event: tk.Event) -> None:
        self._canvas.yview_scroll(int(-event.delta / 120), "units")
