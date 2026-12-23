#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kadoka Tools entrypoint. Existing UI remains the default; --new-ui is opt-in."""
from pathlib import Path
import sys

SD_ROOT = Path(__file__).resolve().parent
if str(SD_ROOT) not in sys.path:
    sys.path.insert(0, str(SD_ROOT))
# Only this application's own source tree, never another app's Python environment.
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(SD_ROOT / "src"))


# {
#   責務: [旧GUIのwindowを同一process内で開き、新GUIへ戻る要求の有無を返す]
#   処理: [1: tool_idから表示するタブ番号を求める, 2: TabbedToolsAppを生成して「Workspace (新GUI)へ戻る」ボタンを追加する, 3: 指定タブを表示してmainloopを実行する, 4: 戻るボタンが押されたかを返す]
#   引数: [tool_id: 表示するツールID（空なら先頭タブ）]
#   戻り値: [bool: 新GUIへ戻る要求があればTrue]
#   副作用: [Tk windowを作ってmainloopを実行する]
#   補足: [別のPython・サブアプリのprocessは起動しない]
# }
def _legacy_window(tool_id: str) -> bool:
    """Sequential roots in the SAME Main GUI app; no Python/sub-app subprocess."""
    from tkinter import ttk
    from scripts.app import TabbedToolsApp
    from scripts.tab_catalog import tab_index

    index = tab_index(tool_id) if tool_id else 0
    app = TabbedToolsApp()
    return_to_shell = False

    # {
    #   責務: [戻るボタン押下時に戻り要求を記録し、windowを閉じる]
    #   処理: [1: return_to_shellをTrueにする, 2: app._closeで設定を保存して閉じる]
    #   引数: [なし]
    #   戻り値: [None]
    #   副作用: [設定を保存しwindowを閉じる]
    # }
    def go_back() -> None:
        nonlocal return_to_shell
        return_to_shell = True
        app._close()

    button = ttk.Button(app, text="Workspace (新GUI)へ戻る", command=go_back)
    button.pack(side="bottom", fill="x", before=app.winfo_children()[0])
    app.show_tab(index)
    app.mainloop()
    return return_to_shell


# {
#   責務: [CLI引数により新UI（workspace）または旧GUIを起動する]
#   処理: [1: --shell-smoke-testか--new-uiならworkspace shellを実行し、ツールが選ばれたら_legacy_windowで旧GUIを開く, 2: --smoke-testなら確認表示だけで終える, 3: それ以外はscripts.appのmainを起動する]
#   引数: [なし（sys.argvを読む）]
#   戻り値: [None]
# }
def _run() -> None:
    if "--shell-smoke-test" in sys.argv or "--new-ui" in sys.argv:
        from comfyui_support_tools.entrypoints.workspace import create_navigation, run_shell, smoke_test
        from comfyui_support_tools.shared.contracts.tool_entry import ToolEntry
        from scripts.tab_catalog import TAB_CATALOG

        tools = tuple(ToolEntry(*entry) for entry in TAB_CATALOG)
        if "--smoke-test" in sys.argv:
            print("KadokaTools workspace import smoke test: OK")
            return
        if "--shell-smoke-test" in sys.argv:
            smoke_test(tools)
            return
        commander = create_navigation(tools)
        while True:
            tool_id = run_shell(commander)
            if tool_id is None or not _legacy_window(tool_id):
                return
    else:
        from scripts.app import main
        if "--smoke-test" in sys.argv:
            print("KadokaTools import smoke test: OK")
            return
        main()


if __name__ == "__main__":
    _run()
