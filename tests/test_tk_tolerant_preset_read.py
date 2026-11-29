"""プリセット読込が、不正な数値欄があっても現在値を読めることを検証する。"""

from __future__ import annotations

import os
import sys
import tkinter as tk
import unittest

from comfyui_support_tools.shared.contracts.folder_tagger_settings import FolderTaggerSettings
from scripts.tabs.folder_tagger import FolderTaggerTab
from scripts.tabs.prompt_generate import _readable_or_none


# {
#   責務: [TolerantPresetReadTests: 不正な数値欄があってもプリセットの現在値読込が失敗しないことを検証する]
#   フィールド: [なし: 各testで表示環境と一時的なTk変数を作る]
#   補足: [表示環境が無い環境ではskipする]
# }
@unittest.skipUnless(
    sys.platform == "win32" or os.environ.get("DISPLAY"), "表示環境がないためskipします"
)
class TolerantPresetReadTests(unittest.TestCase):
    # {
    #   責務: [test_readable_or_none_returns_none_for_invalid_int: 数値に変換できない変数はNoneになることを検証する]
    #   処理: [空文字のIntVarを読み、Noneになり、正常な値は通常どおり読めることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_readable_or_none_returns_none_for_invalid_int(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        variable = tk.IntVar(master=root, value=3)
        self.assertEqual(_readable_or_none(variable), 3)
        variable.set("")
        self.assertIsNone(_readable_or_none(variable))

    # {
    #   責務: [test_folder_tagger_tolerant_settings_survive_invalid_field: 不正な欄があっても現在の設定を作れることを検証する]
    #   処理: [video_framesを空にし、_tolerant_settingsは例外なく既定値で埋め、settingsは例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_folder_tagger_tolerant_settings_survive_invalid_field(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        tab = FolderTaggerTab(root)
        self.addCleanup(tab.destroy)
        tab.video_frames.set("")
        tolerant = tab._tolerant_settings()
        self.assertEqual(tolerant.video_frames, FolderTaggerSettings().video_frames)
        with self.assertRaises(tk.TclError):
            tab.settings()


if __name__ == "__main__":
    unittest.main()
