"""Resolve Python interpreters without depending on a former C: install.

The project keeps application virtual environments beside each backend, while
the base Python installation is configured through ``KADOKA_PYTHON_ROOT``.
This module is intentionally stdlib-only so every launcher can use it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


# {
#   責務: [利用者が設定したKADOKA_PYTHON_ROOTの基底Python rootを返す]
#   処理: [1: 環境変数を読む, 2: 空白を除く, 3: 未設定ならNone、設定があればexpanduserしたPathを返す]
#   引数: [なし]
#   戻り値: [Path | None: 設定されたroot、無ければNone]
# }
def python_root() -> Path | None:
    """Return the standalone Python root only when the user configured one."""
    configured = os.environ.get("KADOKA_PYTHON_ROOT", "").strip()
    return Path(configured).expanduser() if configured else None


# {
#   責務: [現在のprocessがPyInstallerで凍結された実行fileか判定する]
#   処理: [1: sys.frozenを読む, 2: boolへ変換する]
#   引数: [なし]
#   戻り値: [bool: 凍結実行ならTrue]
# }
def is_frozen() -> bool:
    """Return whether the current process is a PyInstaller-frozen executable."""
    return bool(getattr(sys, "frozen", False))


# {
#   責務: [使う基底Python interpreterを決め、凍結実行で不正な場合は失敗させる]
#   処理: [1: 設定rootにpython{version}\python.exeがあればそれを返す, 2: 設定rootはあるが無く凍結時はFileNotFoundErrorにする, 3: 設定が無く凍結時はRuntimeErrorにする, 4: それ以外はsys.executableを返す]
#   引数: [version: Pythonの版番号文字列（既定3.10）]
#   戻り値: [Path: interpreterのpath]
#   エラー: [FileNotFoundError: 設定されたPythonが無い凍結実行の場合, RuntimeError: 凍結実行でroot未設定の場合]
# }
def preferred_python(version: str = "3.10") -> Path:
    """Return the preferred base interpreter without treating a frozen exe as Python."""
    root = python_root()
    if root is not None:
        candidate = root / f"python{version}" / "python.exe"
        if candidate.is_file():
            return candidate
        if is_frozen():
            raise FileNotFoundError(f"Configured Python interpreter was not found: {candidate}")
    elif is_frozen():
        raise RuntimeError("Set KADOKA_PYTHON_ROOT to use an external Python from a frozen app.")
    return Path(sys.executable)


# {
#   責務: [venvのinterpreterを解決し、無ければ基底Pythonへ戻す]
#   処理: [1: windowedならpythonw.exe、それ以外はpython.exeを選ぶ, 2: Scripts配下の候補があればそれを返す, 3: 無ければpreferred_pythonの結果を返す]
#   引数: [venv_dir: venvのdirectory, windowed: pythonwを使うか]
#   戻り値: [Path: interpreterのpath]
# }
def venv_python(venv_dir: Path, *, windowed: bool = False) -> Path:
    """Resolve a venv interpreter, with a portable base-Python fallback."""
    executable = "pythonw.exe" if windowed else "python.exe"
    candidate = Path(venv_dir) / "Scripts" / executable
    if candidate.is_file():
        return candidate
    return preferred_python()
