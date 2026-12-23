from __future__ import annotations

from dataclasses import dataclass


# {
# 責務: [ ApplicationConfig: アプリの名前と版の設定を保持する ]
# フィールド: [ name: アプリ名, version: 版 ]
# }
@dataclass(frozen=True)
class ApplicationConfig:
    name: str
    version: str


# {
# 責務: [ ApplicationStatus: アプリの名前・版と準備完了状態を保持する ]
# フィールド: [ name: アプリ名, version: 版, ready: 準備完了か ]
# }
@dataclass(frozen=True)
class ApplicationStatus:
    name: str
    version: str
    ready: bool
