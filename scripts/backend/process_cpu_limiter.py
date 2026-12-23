from __future__ import annotations

import ctypes
import os


# {
# 責務: [ ProcessCpuLimiter: 起動したプロセスへWindowsのCPUアフィニティ制限を適用する ]
# フィールド: []
# 処理: [ 1: 指定コア数を実CPU数の範囲に収める, 2: Windowsでプロセスハンドルを開く, 3: アフィニティマスクを設定して閉じる, 4: 結果の説明を返す ]
# }
class ProcessCpuLimiter:
    """Apply a Windows CPU affinity limit to a spawned process."""

    # {
    # 責務: [ core_count: 指定されたCPUコア数を実行可能な範囲の整数にする ]
    # 処理: [ 1: 未指定または空ならNoneを返す, 2: 文字列を整数にする, 3: 1からCPU数までの範囲に収める ]
    # 引数: [ value: 指定されたコア数（None・文字列・整数） ]
    # 戻り値: [ cores: 有効なコア数、制限なしはNone ]
    # エラー: [ ValueError: 数値に変換できない場合 ]
    # }
    @staticmethod
    def core_count(value: str | int | None) -> int | None:
        if value is None or str(value).strip() == "":
            return None
        requested = int(str(value).strip())
        return max(1, min(requested, os.cpu_count() or 1))

    # {
    # 責務: [ apply: 指定プロセスへCPUコア数の制限を適用し、結果を文字列で返す ]
    # 処理: [ 1: コア数を解釈する, 2: 制限なしや非Windowsなら説明を返す, 3: kernel32の関数を準備する, 4: プロセスハンドルを開く, 5: マスクを設定して必ずハンドルを閉じる, 6: 適用した論理CPU範囲を返す ]
    # 引数: [ pid: 対象プロセスID, value: 指定されたコア数 ]
    # 戻り値: [ message: 適用結果または失敗理由の説明 ]
    # 副作用: [ プロセス: Windowsで対象プロセスのCPUアフィニティを変更する ]
    # }
    @classmethod
    def apply(cls, pid: int, value: str | int | None) -> str:
        try:
            cores = cls.core_count(value)
        except ValueError:
            return f"CPU制限を適用しません: 数値を指定してください ({value})"
        if cores is None:
            return "CPU制限: なし"
        if os.name != "nt":
            return "CPU制限はこのOSでは未対応です"
        from ctypes import wintypes
        access = 0x0200 | 0x0400
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.SetProcessAffinityMask.argtypes = (wintypes.HANDLE, ctypes.c_size_t)
        kernel32.SetProcessAffinityMask.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.OpenProcess(access, False, int(pid))
        if not handle:
            return f"CPU制限の適用に失敗しました (PID {pid})"
        try:
            mask = (1 << cores) - 1
            if not kernel32.SetProcessAffinityMask(handle, mask):
                return f"CPUアフィニティの設定に失敗しました (PID {pid})"
        finally:
            kernel32.CloseHandle(handle)
        return f"CPU制限: 論理CPU 0-{cores - 1}"
