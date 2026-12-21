"""成果物ファイルを途中状態を残さずに書き出す補助モジュール。

Issue #441 の Output Artifact Policy に従い、同一ディレクトリの一時ファイルへ書いてから公開する。
上書きを許可しない時は os.link で宛先を作るため、存在確認の後に別の書込みが宛先を作っても上書きしない。
os.link が使えない環境では排他作成（O_CREAT|O_EXCL）で代替する。失敗時は一時ファイルを削除し、
対象パスに部分書き込みを残さない。
"""

import os
import tempfile
from pathlib import Path

# 一時ファイル名の接頭辞。失敗時の掃除対象を識別するための部分書き込みマーカー。
PARTIAL_MARKER = ".partial-"


# {
#   責務: [_write_exclusive: 宛先を排他作成して内容を書き、失敗時は自分が作った宛先だけを消す]
#   処理: [
#     1: O_CREAT|O_EXCLで宛先を作る（既存ならFileExistsErrorをそのまま送出する）,
#     2: バイト列を書き込みflush・fsyncする,
#     3: 途中で失敗した場合は作った宛先を削除して例外を再送出する
#   ]
#   引数: [
#     target: 作成する宛先のPath（存在しないことを期待する）,
#     data: 書き出すバイト列
#   ]
#   戻り値: [None: 戻り値なし]
#   エラー: [FileExistsError: 宛先が既に存在する場合]
#   副作用: [宛先ファイルを新規作成する。失敗時は作成した宛先を削除する]
# }
def _write_exclusive(target: Path, data: bytes) -> None:
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        # 自分が作った宛先だけを消し、他の書込みの結果には触らない
        try:
            target.unlink()
        except FileNotFoundError:
            pass
        raise


# {
#   責務: [_publish_no_overwrite: 既存の宛先を上書きせずに一時ファイルの内容を公開する]
#   処理: [
#     1: os.linkで一時ファイルの別名として宛先を作る（既存ならFileExistsErrorになる）,
#     2: linkが使えない環境（OSError）では排他作成で宛先を作り内容を書く
#   ]
#   引数: [
#     tmp_path: 書き込み済みの一時ファイルのPath,
#     target: 公開先のPath,
#     data: 排他作成へ切り替えた時に書くバイト列
#   ]
#   戻り値: [None: 戻り値なし]
#   エラー: [FileExistsError: 宛先が既に存在する場合（link・排他作成のどちらでも上書きしない）]
#   副作用: [宛先ファイルを新規作成する。一時ファイルは呼び出し側で削除する]
# }
def _publish_no_overwrite(tmp_path: Path, target: Path, data: bytes) -> None:
    try:
        os.link(tmp_path, target)
        return
    except FileExistsError:
        raise
    except OSError:
        # link非対応のファイルシステムなどでは排他作成で代替する
        pass
    _write_exclusive(target, data)


# {
#   責務: [atomic_write_bytes: バイト列を一時ファイル経由で原子的に書き出し、失敗時に部分ファイルを残さない]
#   処理: [
#     1: dataがbytesであることを検証する,
#     2: 既存ファイルの上書きが許可されているか確認する,
#     3: 親ディレクトリを作成する,
#     4: 同一ディレクトリに部分書き込みマーカー付きの一時ファイルを作る,
#     5: 一時ファイルへ書き込みflush・fsyncする,
#     6: overwrite=Trueならos.replaceで、Falseなら上書きしない公開（os.link、代替は排他作成）で対象パスへ公開する,
#     7: 一時ファイルは成功・失敗を問わず削除し、失敗時は例外を再送出する
#   ]
#   引数: [
#     path: 書き出し先のファイルパス,
#     data: 書き出すバイト列,
#     overwrite: Trueの時のみ既存ファイルを置き換える（Falseの時は既存を上書きしない）
#   ]
#   戻り値: [Path: 書き出した対象ファイルのPath]
#   エラー: {
#     TypeError: dataがbytesではない,
#     FileExistsError: 既存ファイルがあり overwrite=False の場合（公開直前に作られた場合も含む）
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

    # 同一ディレクトリに作ることでos.replace・os.linkが同一ファイルシステム内で動くようにする
    fd, tmp_name = tempfile.mkstemp(
        dir=str(parent), prefix=f"{target.name}{PARTIAL_MARKER}", suffix=".tmp"
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if overwrite:
            os.replace(tmp_path, target)
        else:
            # 存在確認の後に作られた宛先を上書きしないよう、既存があれば FileExistsError にする
            _publish_no_overwrite(tmp_path, target, data)
    finally:
        # 一時ファイルは公開後も残さない（link成功時は宛先だけが残る）
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
    return target
