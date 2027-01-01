from ..context import *
from ..runtime_python import venv_python

# TagGUI's Transformers import can reach torchvision before PyTorch is initialized.
TAGGUI_BOOTSTRAP_CODE = """
import importlib
import runpy
import sys
from pathlib import Path

run_gui = Path(sys.argv[1]).resolve()
image_directory = Path(sys.argv[2]).resolve()
sys.path.insert(0, str(run_gui.parent))
importlib.import_module("torch")
sys.argv = [str(run_gui), str(image_directory)]
runpy.run_path(str(run_gui), run_name="__main__")
"""


# {
# 責務: [ TagGUIController: 指定フォルダを読み込んだTagGUIの起動と停止を管理する ]
# フィールド: [ _process: 起動したTagGUIのプロセス（未起動はNone）, _lock: プロセス状態を守る排他ロック ]
# 処理: [ 1: 画像フォルダを指定してTagGUIを起動する, 2: 起動中なら再起動せず通知する, 3: 終了要求を出してTagGUIを停止する ]
# }
class TagGUIController:
    """指定フォルダを読み込んだ状態でTagGUIを起動する。"""

    # {
    # 責務: [ __init__: TagGUI管理の初期状態を作る ]
    # 処理: [ 1: プロセス参照をNoneにする, 2: 状態保護用のロックを作る ]
    # 引数: []
    # 戻り値: []
    # }
    def __init__(self):
        self._process = None
        self._lock = threading.Lock()

    # {
    # 責務: [ _write_log: ログ関数へメッセージを渡し、失敗を握りつぶす ]
    # 処理: [ 1: ログ関数が無ければ何もしない, 2: メッセージを渡す, 3: ログ関数の例外は無視する ]
    # 引数: [ log: メッセージを受け取る関数（None可）, message: 出力する文字列 ]
    # 戻り値: []
    # }
    @staticmethod
    def _write_log(log, message):
        if log is not None:
            try:
                log(message)
            except Exception:
                pass

    # {
    #   責務: [start: 選択フォルダを渡してTagGUIを起動する]
    #   処理: [1: 入力画像フォルダを検証する, 2: 既存の起動状態を確認する, 3: PyTorchを先に初期化するbootstrapでTagGUIを起動する]
    #   引数: [image_directory: TagGUIへ渡す画像フォルダ, log: 起動結果を受け取る任意logger]
    #   戻り値: []
    #   エラー: [FileNotFoundError: 画像フォルダまたはTagGUIがない場合]
    # }
    def start(self, image_directory, log=None):
        image_directory = Path(image_directory).expanduser().resolve()
        if not image_directory.is_dir():
            raise FileNotFoundError(f"画像フォルダがありません: {image_directory}")

        with self._lock:
            if self._process is not None and self._process.poll() is None:
                self._write_log(
                    log,
                    "TagGUIは既に起動しています。TagGUI側の Load Directory で切り替えてください。",
                )
                return

            run_gui = TAGGUI_DIR / "taggui" / "run_gui.py"
            pythonw = venv_python(TAGGUI_DIR / "venv", windowed=True)
            python = venv_python(TAGGUI_DIR / "venv")
            if run_gui.is_file() and (pythonw.is_file() or python.is_file()):
                executable = pythonw if pythonw.is_file() else python
                command = [
                    str(executable),
                    "-c",
                    TAGGUI_BOOTSTRAP_CODE,
                    str(run_gui),
                    str(image_directory),
                ]
                working_directory = TAGGUI_DIR
            elif TAGGUI_PACKAGED_EXE.is_file():
                command = [str(TAGGUI_PACKAGED_EXE), str(image_directory)]
                working_directory = TAGGUI_PACKAGED_EXE.parent
            else:
                raise FileNotFoundError(f"TagGUIがありません: {run_gui} / {TAGGUI_PACKAGED_EXE}")

            creationflags = 0x00000200 if os.name == "nt" else 0
            self._process = subprocess.Popen(
                command,
                cwd=str(working_directory),
                creationflags=creationflags,
            )
        self._write_log(log, f"✅ TagGUIを起動しました: {image_directory}")

    # {
    # 責務: [ stop: 起動したTagGUIを停止する ]
    # 処理: [ 1: 管理中のプロセスを取り出して参照を外す, 2: 無ければ通知して戻る, 3: terminateを送り5秒待つ, 4: 応答がなければkillして待つ, 5: 停止をログに出す ]
    # 引数: [ log: ログ関数（None可） ]
    # 戻り値: []
    # 副作用: [ プロセス: TagGUIの子プロセスを終了させる ]
    # }
    def stop(self, log=None):
        with self._lock:
            process = self._process
            self._process = None
        if process is None or process.poll() is not None:
            self._write_log(log, "TagGUIは起動していません")
            return
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        self._write_log(log, "TagGUIを停止しました")
