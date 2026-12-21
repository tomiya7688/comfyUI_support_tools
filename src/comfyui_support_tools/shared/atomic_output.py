"""成果物ファイルを途中状態を残さずに書き出す補助モジュール。

Issue #441 の Output Artifact Policy に従い、同一ディレクトリの一時ファイルへ書いてから
os.replace で公開する。失敗時は一時ファイルを削除し、対象パスに部分書き込みを残さない。
"""

import os
import tempfile
from pathlib import Path

# 一時ファイル名の接頭辞。失敗時の掃除対象を識別するための部分書き込みマーカー。
PARTIAL_MARKER = ".partial-"


# {
#   責務: [atomic_write_bytes: バイト列を一時ファイル経由で原子的に書き出し、失敗時に部分ファイルを残さない]
#   処理: [
#     1: dataがbytesであることを検証する,
#     2: 既存ファイルの上書きが許可されているか確認する,
#     3: 親ディレクトリを作成する,
#     4: 同一ディレクトリに部分書き込みマーカー付きの一時ファイルを作る,
#     5: 一時ファイルへ書き込みflush・fsyncする,
#     6: os.replaceで対象パスへ公開する,
#     7: 途中で失敗した場合は一時ファイルを削除して例外を再送出する
#   ]
#   引数: [
#     path: 書き出し先のファイルパス,
#     data: 書き出すバイト列,
#     overwrite: Trueの時のみ既存ファイルを置き換える
#   ]
#   戻り値: [Path: 書き出した対象ファイルのPath]
#   エラー: {
#     TypeError: dataがbytesではない,
#     FileExistsError: 既存ファイルがあり overwrite=False の場合
#   }
#   副作用: {対象パス: 書き込み・置換を行う, 親ディレクトリ: 不足していれば作成する}
# }
def atomic_write_bytes(path, data: bytes, overwrite: bool = False) -> Path:
    # 型違いは書き込み前に弾き、ディレクトリや一時ファイルを作らない
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")

    target = Path(path)
    if target.exists() and not overwrite:
        raise FileExistsError(f"output already exists: {target}")

    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)

    # 同一ディレクトリに作ることでos.replaceがrenameとして動くようにする
    fd, tmp_name = tempfile.mkstemp(
        dir=str(parent), prefix=f"{target.name}{PARTIAL_MARKER}", suffix=".tmp"
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        # 失敗時は一時ファイルだけを消し、対象パスは触らない
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
        raise
    return target
