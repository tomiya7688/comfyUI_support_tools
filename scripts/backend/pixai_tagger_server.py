import os

from ..context import *
from ..runtime_python import venv_python

# {
# 責務: [ PixAITaggerServer: GUIから起動するPixAI Tagger APIプロセスを管理する ]
# フィールド: [ _process: GUIが起動した子プロセス（未起動はNone）, _lock: プロセス状態を守る排他ロック ]
# 処理: [ 1: APIの起動状態を確認する, 2: 子プロセスを起動し出力を転送する, 3: 起動完了を待つ, 4: 終了要求を出して停止する ]
# }
class PixAITaggerServer:
    # {
    # 責務: [ __init__: PixAI Taggerサーバー管理の初期状態を作る ]
    # 処理: [ 1: 子プロセス参照をNoneにする, 2: 状態保護用のロックを作る ]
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
    # 責務: [ _is_online: PixAI Tagger APIのヘルスチェックが応答するか確認する ]
    # 処理: [ 1: requestsが無ければオフラインとする, 2: /healthへ2秒以内に問い合わせる, 3: 200ならtrueを返す, 4: 例外時はfalseを返す ]
    # 引数: []
    # 戻り値: [ online: 応答すればtrue ]
    # 副作用: [ 通信: 127.0.0.1:7861へHTTP GETを送る ]
    # }
    def _is_online(self):
        if requests is None:
            return False
        try:
            response = requests.get("http://127.0.0.1:7861/health", timeout=2)
            return response.status_code == 200
        except Exception:
            return False

    # {
    # 責務: [ _forward_output: 子プロセスの標準出力をログへ転送し、終了時に状態を片付ける ]
    # 処理: [ 1: 出力を1行ずつ取り出してログへ渡す, 2: 終了コードを待つ, 3: 管理中のプロセスが同じならNoneに戻す, 4: 終了をログに出す ]
    # 引数: [ process: 監視するプロセス, log: ログ関数（None可） ]
    # 戻り値: []
    # 副作用: [ 状態: _processを解放する場合がある ]
    # }
    def _forward_output(self, process, log):
        if process.stdout is not None:
            for line in process.stdout:
                line = line.rstrip()
                if line:
                    self._write_log(log, f"PixAI: {line}")
        return_code = process.wait()
        with self._lock:
            if self._process is process:
                self._process = None
        self._write_log(log, f"PixAI Tagger API終了（コード: {return_code}）")

    # {
    # 責務: [ start: PixAI Tagger APIを起動し、応答可能になるまで待つ ]
    # 処理: [ 1: API専用モードなら起動せず戻る, 2: 既に応答していれば戻る, 3: 起動中の子プロセスがあれば戻る, 4: Python・スクリプトの存在を確認する, 5: 環境変数とCUDA用PATHを整えて子プロセスを起動する, 6: 出力転送スレッドを開始する, 7: 最大60回ヘルスチェックを行う, 8: 起動完了ならログを出して戻る, 9: 途中終了なら例外を上げる, 10: 制限時間を超えたら停止処理をして例外を上げる ]
    # 引数: [ log: ログ関数（None可） ]
    # 戻り値: []
    # エラー: [ FileNotFoundError: PixAI TaggerのPythonまたはAPIスクリプトがない, RuntimeError: 起動前に終了した, TimeoutError: 30秒以内に起動しない ]
    # 副作用: [ プロセス: PixAI Tagger APIを子プロセスとして起動する ]
    # }
    def start(self, log=None):
        if API_ONLY_MODE:
            self._write_log(log, "API専用モードではPixAI Taggerを起動せず、設定済みAPIへ接続します")
            return
        if self._is_online():
            self._write_log(log, "✅ PixAI Tagger APIは既に起動しています")
            return
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                self._write_log(log, "PixAI Tagger APIは起動処理中です")
                return
            python_path = venv_python(PIXAI_TAGGER_DIR / ".venv")
            script_path = PIXAI_TAGGER_DIR / "api_server.py"
            if not python_path.is_file():
                raise FileNotFoundError(f"PixAI TaggerのPythonがありません: {python_path}")
            if not script_path.is_file():
                raise FileNotFoundError(f"PixAI Tagger APIがありません: {script_path}")
            creationflags = 0x00000200 if os.name == "nt" else 0
            environment = os.environ.copy()
            environment.setdefault("ONNX_MODE", "gpu")
            site_packages = python_path.parent.parent / "Lib" / "site-packages"
            nvidia_bin_dirs = [str(path) for path in (site_packages / "nvidia").glob("*/bin") if path.is_dir()]
            if nvidia_bin_dirs:
                environment["PATH"] = os.pathsep.join(nvidia_bin_dirs + [environment.get("PATH", "")])
            process = subprocess.Popen(
                [str(python_path), str(script_path), "--host", "127.0.0.1", "--port", "7861"],
                cwd=str(PIXAI_TAGGER_DIR),
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creationflags,
            )
            self._process = process
        threading.Thread(target=self._forward_output, args=(process, log), daemon=True).start()
        self._write_log(log, "🚀 PixAI Tagger APIを起動中: http://127.0.0.1:7861")
        for _ in range(60):
            if self._is_online():
                self._write_log(log, "✅ PixAI Tagger APIが起動しました")
                return
            if process.poll() is not None:
                raise RuntimeError(f"PixAI Tagger APIが終了しました（コード: {process.returncode}）")
            time.sleep(0.5)
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        with self._lock:
            if self._process is process:
                self._process = None
        raise TimeoutError("PixAI Tagger APIが30秒以内に起動しませんでした")

    # {
    # 責務: [ stop: GUIが起動したPixAI Tagger APIを停止する ]
    # 処理: [ 1: 管理中のプロセスを取得する, 2: 無ければ通知して戻る, 3: terminateを送り5秒待つ, 4: 応答がなければkillして待つ, 5: 管理状態を解放して停止をログに出す ]
    # 引数: [ log: ログ関数（None可） ]
    # 戻り値: []
    # 副作用: [ プロセス: 子プロセスを終了させる ]
    # }
    def stop(self, log=None):
        with self._lock:
            process = self._process
        if process is None or process.poll() is not None:
            self._write_log(log, "PixAI Tagger APIはGUIから起動されていません")
            return
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        with self._lock:
            if self._process is process:
                self._process = None
        self._write_log(log, "⏹️ PixAI Tagger APIを停止しました")
