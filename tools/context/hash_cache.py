"""内容ハッシュに基づくキャッシュ判定の純粋関数群。

ファイル入出力は行わず、引数で渡された値と辞書だけを扱う。
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping

# 判定結果の定数（hit: 未変更で再計算不要 / miss: 未登録で再計算必要 / stale: 変更ありで再計算必要）
HIT = "hit"
MISS = "miss"
STALE = "stale"


# {
#   責務: [文字列または bytes の内容から sha256 の16進ダイジェストを作る]
#   処理: [str は UTF-8 として扱い、sha256 を計算して小文字の16進文字列を返す]
#   引数: [content: 対象の内容（str または bytes）]
#   戻り値: [sha256 の16進文字列（64文字）]
# }
def compute_content_hash(content: str | bytes) -> str:
    # str は UTF-8 のバイト列へ変換してからハッシュする
    data = content.encode("utf-8") if isinstance(content, str) else content
    return hashlib.sha256(data).hexdigest()


# {
#   責務: [キャッシュ項目を一意に識別するキーを、種別と識別子から組み立てる]
#   処理: [種別と識別子を検証し、区切り文字の衝突を避けた形でキー文字列を返す]
#   引数: [kind: 項目の種別（例: file, symbol, receipt）, identifier: 項目の識別子（例: 相対パス）]
#   戻り値: [キャッシュキー文字列（"種別:識別子"）]
# }
def build_cache_key(kind: str, identifier: str) -> str:
    # 空の種別・識別子は別項目との取り違えを招くため拒否する
    if not kind or not identifier:
        raise ValueError("kind と identifier は空にできません")
    # 種別に区切り文字が含まれると別キーと衝突しうるため拒否する
    if ":" in kind:
        raise ValueError("kind に ':' は含められません")
    return f"{kind}:{identifier}"


# {
#   責務: [保存済みハッシュと現在のハッシュを比べ、キャッシュの利用可否を判定する]
#   処理: [キーが無ければ miss、保存値と現在値が一致すれば hit、異なれば stale を返す]
#   引数: [cache: キーから保存ハッシュへの辞書, key: 判定するキー, current_hash: 現在の内容ハッシュ]
#   戻り値: [HIT / MISS / STALE のいずれかの文字列]
# }
def judge_cache(cache: Mapping[str, str], key: str, current_hash: str) -> str:
    # 未登録のキーは再計算が必要
    if key not in cache:
        return MISS
    # 保存ハッシュと一致すれば未変更として再投入候補から外せる
    if cache[key] == current_hash:
        return HIT
    return STALE


# {
#   責務: [読み込んだキャッシュ値から、文字列どうしの正しい項目だけを取り出す]
#   処理: [辞書でない入力は空辞書にし、キーと値が共に文字列の項目だけを残す]
#   引数: [raw: 読み込んだ任意の値（破損している可能性がある）]
#   戻り値: [有効な項目だけを持つ新しい辞書（破損時は空辞書）]
# }
def normalize_cache(raw: object) -> dict[str, str]:
    # 辞書以外（破損・型違い）は全体を無効とし、空から再構築させる
    if not isinstance(raw, Mapping):
        return {}
    # 文字列の組だけを残し、壊れた項目は個別に捨てる
    return {
        key: value for key, value in raw.items() if isinstance(key, str) and isinstance(value, str)
    }


# {
#   責務: [キャッシュへ新しいハッシュを登録した新しい辞書を返す]
#   処理: [元の辞書を変更せず、コピーに key と hash を設定して返す]
#   引数: [cache: 元のキャッシュ辞書, key: 登録するキー, content_hash: 登録するハッシュ]
#   戻り値: [登録後の新しい辞書]
# }
def store_cache_entry(cache: Mapping[str, str], key: str, content_hash: str) -> dict[str, str]:
    # 引数の辞書を変更しないよう、コピーへ登録する
    updated = dict(cache)
    updated[key] = content_hash
    return updated
