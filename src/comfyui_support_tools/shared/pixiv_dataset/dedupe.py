"""保存済み画像の完全一致（sha256）による重複グループ化（純粋ロジック）。

画像の読み込み・ハッシュ計算は行わず、呼び出し側が渡した (キー, sha256) の組だけを扱う。
自動削除は行わず、グループ情報を #356 Dataset Curator へ渡す材料として返す。
near-duplicate（知覚ハッシュ・埋め込み類似度）は画像処理を伴うため後続段階に残す。
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

# sha256 の16進表記（小文字64文字）。大文字や別長のハッシュは不正として扱う。
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


# {
#   責務: [DuplicateGroup: 同一内容（sha256が一致）の画像キー群を保持する]
#   フィールド: [
#     sha256: グループ共通のハッシュ値（小文字hex）
#     members: 同一内容のファイルキー（昇順に並べて保持する）
#   ]
#   処理: [なし: 値の保持のみを行う]
#   引数: []
#   戻り値: []
# }
@dataclass(frozen=True)
class DuplicateGroup:
    sha256: str
    members: tuple[str, ...]


# {
#   責務: [group_exact_duplicates: 同じsha256を持つ画像キーを重複グループへまとめる]
#   処理: [
#     1: 各項目のsha256が小文字64文字のhexか検証する
#     2: sha256ごとにファイルキーを集める
#     3: 2件以上のキーを持つハッシュだけを重複グループとする
#     4: sha256の昇順・キーの昇順に並べて決定的な順序を作る
#   ]
#   引数: [entries: (ファイルキー, sha256) の組の反復可能オブジェクト]
#   戻り値: [tuple[DuplicateGroup, ...]: 2件以上の同一内容グループ（無ければ空タプル）]
#   副作用: [なし: 入力を変更しない]
#   エラー: [ValueError: sha256 の形式が不正、またはファイルキーが重複している場合]
# }
def group_exact_duplicates(entries: Iterable[tuple[str, str]]) -> tuple[DuplicateGroup, ...]:
    by_hash: dict[str, list[str]] = {}
    seen_keys: set[str] = set()
    for key, digest in entries:
        # ハッシュ形式が崩れていると同一判定が静かに外れるため拒否する
        if not isinstance(digest, str) or not _SHA256_PATTERN.fullmatch(digest):
            raise ValueError(f"sha256 の形式が不正です: {digest!r}")
        # 同じキーを二重に数えると重複件数を誤るため拒否する
        if key in seen_keys:
            raise ValueError(f"ファイルキーが重複しています: {key!r}")
        seen_keys.add(key)
        by_hash.setdefault(digest, []).append(key)

    groups = [
        DuplicateGroup(sha256=digest, members=tuple(sorted(keys)))
        for digest, keys in by_hash.items()
        if len(keys) >= 2
    ]
    # 出力順を入力順に依存させないため、ハッシュ値の昇順に並べる
    groups.sort(key=lambda group: group.sha256)
    return tuple(groups)
