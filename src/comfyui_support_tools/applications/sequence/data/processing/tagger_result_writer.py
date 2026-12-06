"""Write explicit Tagger text and metadata sidecar files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from comfyui_support_tools.shared.artifact_io import atomic_write_bytes
from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy


class TaggerResultWriter:
    """Atomically persist user-selected Tagger result sidecars."""

    @staticmethod
    def validate_path(value: Any, name: str) -> Path:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty absolute file path")
        path = Path(value).expanduser()
        if not path.is_absolute():
            raise ValueError(f"{name} must be an absolute file path")
        if path.is_symlink() or path.exists() and not path.is_file():
            raise ValueError(
                f"{name} must be a regular file path, not a symbolic link or directory"
            )
        return path

    def write_text(self, path: Path, value: str) -> Path:
        return self._write(path, value.rstrip("\r\n") + "\n")

    def write_metadata(self, path: Path, value: Mapping[str, Any]) -> Path:
        serialized = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        return self._write(path, serialized)

    # {
    # 責務: [ _write: 利用者が選んだ出力先へ本文を原子的に書く ]
    # 処理: [ 1: 本文をUTF-8にする, 2: 共通の原子的な書込みで置き換える ]
    # 引数: [ path: 出力先のパス, value: 書き込む本文 ]
    # 戻り値: [ path: 出力先のパス ]
    # 副作用: [ 出力先のファイルを作成または置き換える ]
    # エラー: [ OSError: 書込みに失敗した時 ]
    # 補足: [ 利用者が明示的に選んだ先なので、既存は置き換える（OVERWRITE）。途中で失敗しても不完全な内容は残さない ]
    # }
    @staticmethod
    def _write(path: Path, value: str) -> Path:
        ref = atomic_write_bytes(path, value.encode("utf-8"), policy=ConflictPolicy.OVERWRITE)
        return ref.path
