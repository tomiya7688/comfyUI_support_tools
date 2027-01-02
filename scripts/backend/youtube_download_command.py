from __future__ import annotations

import tempfile
from collections.abc import Sequence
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


# {
#   責務: [prepare_job_url_list: 直接入力されたURL列を1ジョブ用の一時URLリストへ書き出す]
#   処理: [1: 作業フォルダを用意する, 2: 一時ファイルを作る, 3: 1行1件でURLを書き込む, 4: 作成したパスを返す]
#   引数: [urls: 書き出すURLの列, work_dir: 一時ファイルを作るフォルダ]
#   戻り値: [Path: 作成した一時URLリストのパス]
#   補足: [既存実行ファイルのCLI（-iにファイル）を維持するため、直接入力もファイルへ書き出して渡す]
# }
def prepare_job_url_list(urls: Sequence[str], work_dir: Path) -> Path:
    work_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="\n",
        prefix="youtube_url_list_",
        suffix=".txt",
        dir=str(work_dir),
        delete=False,
    ) as handle:
        for url in urls:
            handle.write(f"{url}\n")
        return Path(handle.name)


# {
#   責務: [discard_job_url_list: ジョブ用の一時URLリストを削除する]
#   処理: [1: 対象パスを削除する, 2: 削除できなくても例外にせず後始末を続ける]
#   引数: [path: 削除する一時URLリストのパス]
#   戻り値: []
#   補足: [終了・起動失敗・停止のいずれでも呼べるようにする]
# }
def discard_job_url_list(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return

