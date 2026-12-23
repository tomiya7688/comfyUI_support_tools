"""Stable, framework-neutral media identity and selection contract."""
from dataclasses import dataclass


# {
# 責務: [ MediaItem: 1件のメディアファイルの識別情報を保持する ]
# フィールド: [ id: メディアid, path: ファイルパス, name: ファイル名, kind: 種別, collection: 所属コレクション, size: サイズ（bytes）, modified_ns: 更新時刻（ns） ]
# }
@dataclass(frozen=True)
class MediaItem:
    id: str
    path: str
    name: str
    kind: str
    collection: str
    size: int
    modified_ns: int
