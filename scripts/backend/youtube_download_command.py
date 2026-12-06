from __future__ import annotations

from pathlib import Path


# {
#   責務: [build_download_command: YouTube Downloader外部実行ファイルへ渡すコマンド列を作る]
#   処理: [1: 実行ファイルとURLリスト・出力先を並べる, 2: 最大解像度が空白以外なら--max-heightを付ける, 3: 処理済み削除が有効なら--remove-downloadedを付ける]
#   引数: [executable: 実行ファイルのパス, url_path: URLリストのパス, out_path: 出力先フォルダ, max_height: 最大縦解像度の文字列, remove_downloaded: 処理済みURLを削除するか]
#   戻り値: [list[str]: subprocessへ渡すコマンド列]
#   補足: [プロセスの起動は行わず、引数だけから組み立てる]
# }
def build_download_command(
    executable: Path,
    url_path: Path,
    out_path: Path,
    max_height: str,
    remove_downloaded: bool,
) -> list[str]:
    command = [str(executable), "-i", str(url_path), "-o", str(out_path)]
    if max_height.strip():
        command += ["--max-height", max_height.strip()]
    if remove_downloaded:
        command += ["--remove-downloaded"]
    return command
