"""Random Image タブが生成側の補正設定をTk変数へ復元することを検証する。"""

from __future__ import annotations

import os
import sys
import tkinter as tk
import unittest
from unittest.mock import patch

from scripts.tabs import random_image as random_image_tab


# {
#   責務: [RandomImageTkDefaultsTests: 起動時に生成側の補正設定がTk変数へ反映されることを検証する]
#   フィールド: [なし: 各testで表示環境と生成側の設定を用意する]
#   補足: [表示環境が無い環境ではskipする]
# }
@unittest.skipUnless(
    sys.platform == "win32" or os.environ.get("DISPLAY"), "表示環境がないためskipします"
)
class RandomImageTkDefaultsTests(unittest.TestCase):
    # {
    #   責務: [test_prompt_correction_is_restored_from_backend: プロンプト補正の有効値が起動時にチェック欄へ反映されることを検証する]
    #   処理: [enable_prompt_correctionをTrueにした生成側の設定でタブを作り、Tk変数がTrueになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_prompt_correction_is_restored_from_backend(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        backend = random_image_tab.EMBEDDED_RANDOM_IMAGE
        with patch.object(backend, "enable_prompt_correction", True):
            tab = random_image_tab.RandomImageTab(root)
        self.addCleanup(tab.destroy)
        self.assertTrue(tab.var_enable_prompt_correction.get())


if __name__ == "__main__":
    unittest.main()
