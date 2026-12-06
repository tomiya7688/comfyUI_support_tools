"""Tk変数を読み、変換できない時は既定値を返す小さな補助。"""

from __future__ import annotations

import tkinter as tk


# {
#   責務: [read_or_default: Tk変数の値を読み、変換できない時は既定値を返す]
#   処理: [variable.get()を試し、tk.TclErrorなら既定値を返す]
#   引数: [variable: 読むTk変数, default: 読めない時に使う値]
#   戻り値: [object: 読めた値、または既定値]
#   補足: [プリセット読込で現在の欄を読む時だけ使う。実行時の読取は通常どおり例外を出す]
# }
def read_or_default(variable: tk.Variable, default: object) -> object:
    try:
        return variable.get()
    except tk.TclError:
        return default
