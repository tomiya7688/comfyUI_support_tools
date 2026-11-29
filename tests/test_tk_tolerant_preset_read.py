"""プリセット読込が、不正な数値欄があっても現在値を読めることを検証する。"""

from __future__ import annotations

import os
import sys
import tkinter as tk
import unittest

from comfyui_support_tools.shared.contracts.folder_tagger_settings import FolderTaggerSettings
from comfyui_support_tools.shared.contracts.movie_to_text_settings import MovieToTextSettings
from scripts.tabs.folder_tagger import FolderTaggerTab
from scripts.tabs.movie_to_text import MovieToTextTab
from scripts.tabs.prompt_generate import _readable_or_none
from scripts.tabs.zipper import ZipperTab
from scripts.widgets.tk_tolerant_read import read_or_default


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

    # {
    #   責務: [test_movie_to_text_and_zipper_tolerate_invalid_numbers: 数値欄が不正でも現在の設定を作れることを検証する]
    #   処理: [不正な閾値とCPU上限を入れ、既定値で埋まることと、実行用のsettingsは例外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_movie_to_text_and_zipper_tolerate_invalid_numbers(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        movie = MovieToTextTab(root)
        self.addCleanup(movie.destroy)
        movie.threshold.set("")
        self.assertEqual(movie._tolerant_settings().threshold, MovieToTextSettings().threshold)
        with self.assertRaises(tk.TclError):
            movie.settings()
        zipper = ZipperTab(root)
        self.addCleanup(zipper.destroy)
        zipper.max_cpu_percent.set("")
        self.assertIsNotNone(zipper._tolerant_settings())
        with self.assertRaises(tk.TclError):
            zipper.settings()

    # {
    #   責務: [test_read_or_default_returns_default_on_error: 読めない変数で既定値を返すことを検証する]
    #   処理: [正常な値と空文字のIntVarで戻り値を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_read_or_default_returns_default_on_error(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        variable = tk.IntVar(master=root, value=7)
        self.assertEqual(read_or_default(variable, 1), 7)
        variable.set("")
        self.assertEqual(read_or_default(variable, 1), 1)


if __name__ == "__main__":
    unittest.main()
