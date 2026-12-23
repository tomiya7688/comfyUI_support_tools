from __future__ import annotations
import shutil
from pathlib import Path

# {
# 責務: [ DependencyChecker: ローカル依存関係と任意APIの利用可否を検査する ]
# フィールド: []
# 処理: [ 1: パスの存在を確認する, 2: ffmpegとffprobeのコマンド有無を確認する, 3: 任意APIへ接続して応答を確認する ]
# }
class DependencyChecker:
    """ローカル依存関係と任意APIの利用可否を検査する。"""
    # {
    # 責務: [ check_paths: 指定されたパスの存在を確認する ]
    # 処理: [ 1: 各パスの存在を調べる, 2: ラベルごとの結果を返す ]
    # 引数: [ paths: ラベルからPathへの辞書 ]
    # 戻り値: [ results: ラベルごとの存在有無 ]
    # }
    def check_paths(self, paths: dict[str, Path]) -> dict[str, bool]:
        return {label: path.exists() for label,path in paths.items()}
    # {
    # 責務: [ check_commands: ffmpegとffprobeの実行可否を確認する ]
    # 処理: [ 1: shutil.whichで各コマンドを探す, 2: コマンドごとの有無を返す ]
    # 引数: []
    # 戻り値: [ results: コマンド名ごとの有無 ]
    # }
    def check_commands(self) -> dict[str, bool]:
        return {name: shutil.which(name) is not None for name in ("ffmpeg","ffprobe")}
    # {
    # 責務: [ check_api: 任意APIへGET要求を送り応答可否を確認する ]
    # 処理: [ 1: requestsが無ければ未導入として返す, 2: 3秒以内にGET要求を送る, 3: 成功可否とHTTP状態を返す, 4: 例外時は例外名を返す ]
    # 引数: [ url: 確認先URL, requests_module: requests互換モジュール（None可） ]
    # 戻り値: [ result: 応答が成功したかと状態の説明の組 ]
    # 副作用: [ 通信: urlへGET要求を送る ]
    # }
    def check_api(self, url: str, requests_module) -> tuple[bool,str]:
        if requests_module is None: return False,"requests未導入"
        try:
            response=requests_module.get(url,timeout=3); return response.ok,f"HTTP {response.status_code}"
        except Exception as error: return False,type(error).__name__
