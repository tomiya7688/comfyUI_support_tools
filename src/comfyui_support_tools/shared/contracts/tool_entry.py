"""Display metadata for a tool, never a reference to its implementation."""
from dataclasses import dataclass


# {
# 責務: [ ToolEntry: ナビゲーションに出すツール1件を保持する ]
# フィールド: [ id: ツールid, label: 表示名, category: カテゴリ ]
# }
@dataclass(frozen=True)
class ToolEntry:
    id: str
    label: str
    category: str
