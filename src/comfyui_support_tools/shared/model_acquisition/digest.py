"""SHA-256 による取得物の照合を行う純粋ロジック。

バイト列のハッシュ計算と、期待値との比較だけを行う。ファイルの読み書きは呼び出し側が行う。
"""

from __future__ import annotations

import hashlib


# {
#   責務: [DigestMismatchError: SHA-256が期待値と一致しない取得物を表すエラー]
#   フィールド: [なし: 例外メッセージだけを持つ]
#   処理: [
#     1: ValueError として送出され、メッセージで期待値と実測値を伝える
#   ]
#   補足: [
#     不一致の取得物は配置せず破棄する。呼び出し側がこのエラーで失敗扱いにする。
#   ]
# }
class DigestMismatchError(ValueError):
    pass


# {
#   責務: [compute_sha256_hex: バイト列のSHA-256を小文字の16進文字列で求める]
#   処理: [
#     1: hashlib.sha256 でバイト列をハッシュする
#     2: 小文字の16進64桁の文字列にして返す
#   ]
#   引数: [data: ハッシュするバイト列]
#   戻り値: [digest: 小文字の16進64桁のSHA-256]
# }
def compute_sha256_hex(data: bytes) -> str:
    # 取得物全体のハッシュを求める
    return hashlib.sha256(data).hexdigest()


# {
#   責務: [check_sha256: 実測のSHA-256が期待値と一致するか確認し、不一致なら例外にする]
#   処理: [
#     1: 期待値と実測値を小文字の16進として比較する
#     2: 一致すれば何もしない
#     3: 不一致なら期待値と実測値を含む DigestMismatchError を送出する
#   ]
#   引数: [
#     actual_hex: 取得物から計算したSHA-256
#     expected_hex: 登録簿の期待するSHA-256
#   ]
#   戻り値: [None: 一致した場合]
#   エラー: [DigestMismatchError: 期待値と一致しない場合]
# }
def check_sha256(actual_hex: str, expected_hex: str) -> None:
    # 大文字小文字の違いは同じ値として扱う
    if actual_hex.lower() != expected_hex.lower():
        raise DigestMismatchError(
            f"SHA-256 が一致しません: 期待値={expected_hex} 実測値={actual_hex}"
        )
