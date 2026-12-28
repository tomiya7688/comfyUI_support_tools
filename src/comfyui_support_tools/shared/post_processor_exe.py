"""外部実行ファイルを Post Processor として実行する Processor。

宣言された argv をそのまま起動し、入力・出力パスと設定JSONを引数で渡す。
タイムアウトとキャンセルでプロセスを止め、失敗は結果として返す。
ユーザー環境のPythonやvenvは暗黙に使わず、起動する実行ファイルは呼び出し側が明示する。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from collections.abc import Mapping, Sequence

from comfyui_support_tools.shared.post_processor_manifest import ProcessorManifest
from comfyui_support_tools.shared.post_processor_runtime import (
    PostProcessor,
    PostProcessorRuntimeError,
    ProcessorHealth,
    ProcessRequest,
    ProcessResult,
)

# 失敗理由に含める標準エラー出力の末尾の最大文字数
_STDERR_TAIL_CHARS = 500


# {
#   責務: [ExecutableProcessor: 外部実行ファイルを宣言された argv で起動する Post Processor]
#   フィールド: [
#     _argv: 起動するコマンドの列（先頭が実行ファイル）,
#     _lock: 実行中プロセスを守る排他ロック,
#     _running: 実行中の子プロセス（無ければ None）
#   ]
#   処理: [入出力パスと設定JSONを引数に加えて起動し、終了コードと出力ファイルで成否を決める]
#   補足: [shell を使わず、標準入力は閉じ、タイムアウトと cancel で子プロセスを終了させる]
# }
class ExecutableProcessor(PostProcessor):
    # {
    #   責務: [__init__: 処理器の宣言と起動コマンドを保持する]
    #   処理: [1: 親クラスへ manifest を渡す, 2: argv が空でない文字列の列か確認する, 3: 実行中プロセス用の状態を作る]
    #   引数: [manifest: 処理器の宣言, argv: 起動コマンドの列（先頭が実行ファイル）]
    #   戻り値: []
    #   エラー: [PostProcessorRuntimeError: argv が空、または文字列でない要素を含む場合]
    # }
    def __init__(self, manifest: ProcessorManifest, argv: Sequence[str]) -> None:
        super().__init__(manifest)
        items = list(argv)
        if not items or not all(isinstance(arg, str) and arg for arg in items):
            raise PostProcessorRuntimeError("argv は空でない文字列の列で指定してください")
        self._argv = tuple(items)
        self._lock = threading.Lock()
        self._running: subprocess.Popen[str] | None = None

    # {
    #   責務: [health: 実行ファイルが存在するか確認する]
    #   処理: [1: 先頭の要素がファイルとして存在するか確認する, 2: PATH 上にあるかも確認する]
    #   引数: []
    #   戻り値: [health: 稼働状態]
    # }
    def health(self) -> ProcessorHealth:
        exe = self._argv[0]
        if shutil.which(exe) is not None:
            return ProcessorHealth(ok=True, detail=exe)
        return ProcessorHealth(ok=False, detail=f"実行ファイルが見つかりません: {exe}")

    # {
    #   責務: [_execute: 外部プロセスを起動し、終了を待って結果を作る]
    #   処理: [
    #     1: 入出力パスと設定JSONを引数に加えて起動する,
    #     2: タイムアウトまで待つ（超えたら終了させる）,
    #     3: キャンセルされていれば失敗にする,
    #     4: 終了コードが0で出力ファイルがあれば成功にする
    #   ]
    #   引数: [request: 入出力パスと設定, settings: 検証済みの設定]
    #   戻り値: [result: 処理結果]
    # }
    def _execute(self, request: ProcessRequest, settings: Mapping[str, object]) -> ProcessResult:
        settings_json = json.dumps(dict(settings), ensure_ascii=False, sort_keys=True)
        command = [
            *self._argv,
            "--input",
            request.input_path,
            "--output",
            request.output_path,
            "--settings-json",
            settings_json,
        ]
        try:
            proc = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except OSError as exc:
            return self._failure(f"起動に失敗しました: {exc}")
        with self._lock:
            self._running = proc
        try:
            # 宣言されたタイムアウトを超えたら子プロセスを止めて失敗にする
            try:
                _stdout, stderr = proc.communicate(timeout=self._manifest.spec.timeout_seconds)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                return self._failure("タイムアウトしました")
        finally:
            with self._lock:
                self._running = None
        if self._cancel_requested.is_set():
            return self._failure("キャンセルされました")
        if proc.returncode != 0:
            tail = (stderr or "").strip()[-_STDERR_TAIL_CHARS:]
            return self._failure(f"終了コード {proc.returncode}: {tail}")
        return ProcessResult(
            ok=True, processor=self._manifest.name, output_path=request.output_path
        )

    # {
    #   責務: [_on_cancel: 実行中の子プロセスを終了させる]
    #   処理: [1: 実行中の子プロセスがあるか確認する, 2: あれば終了させる]
    #   引数: []
    #   戻り値: []
    # }
    def _on_cancel(self) -> None:
        with self._lock:
            proc = self._running
        if proc is not None and proc.poll() is None:
            proc.kill()
