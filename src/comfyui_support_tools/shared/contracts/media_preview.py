"""Bounded preview payload; never contains a Tk image or an open file handle."""
from dataclasses import dataclass


# {
# 責務: [ MediaPreview: メディアのプレビュー結果を保持する ]
# フィールド: [ item_id: 対象メディアid, png: PNG画像のbytes, width: 幅, height: 高さ, duration: 長さ（秒）, error: エラー文 ]
# }
@dataclass(frozen=True)
class MediaPreview:
    item_id: str
    png: bytes = b""
    width: int = 0
    height: int = 0
    duration: float = 0.0
    error: str = ""
