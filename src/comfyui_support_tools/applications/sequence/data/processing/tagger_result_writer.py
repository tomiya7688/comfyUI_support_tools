"""Write explicit Tagger text and metadata sidecar files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from comfyui_support_tools.shared.artifact_io import atomic_write_bytes
from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy


# {
# 責務: [ TaggerResultWriter: 利用者が指定したTaggerのテキストとメタデータを原子的に書き出す ]
# フィールド: []
# 処理: [ 1: 出力先パスを検証する, 2: テキストまたはJSONの本文を作る, 3: 原子的な書込みで保存する ]
# }
class TaggerResultWriter:
    """Atomically persist user-selected Tagger result sidecars."""

    # {
    # 責務: [ validate_path: 出力先が絶対パスの通常ファイルとして使えるか検証する ]
    # 処理: [ 1: 空でない文字列か確認する, 2: ~を展開して絶対パスか確認する, 3: シンボリックリンクやディレクトリでないか確認する, 4: Pathを返す ]
    # 引数: [ value: 入力された出力先, name: 項目名（エラーメッセージ用） ]
    # 戻り値: [ path: 検証済みのPath ]
    # エラー: [ ValueError: 出力先として使えない時 ]
    # }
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

    # {
    # 責務: [ write_text: タグ文字列を末尾改行付きのテキストとして書き出す ]
    # 処理: [ 1: 末尾の改行を除いて改行を1つ付ける, 2: _writeへ渡して書き出す ]
    # 引数: [ path: 出力先のPath, value: タグ文字列 ]
    # 戻り値: [ path: 書き出したパス ]
    # 副作用: [ 出力先ファイルを作成または置き換える ]
    # エラー: [ OSError: 書込みに失敗した時 ]
    # }
    def write_text(self, path: Path, value: str) -> Path:
        return self._write(path, value.rstrip("\r\n") + "\n")

    # {
    # 責務: [ write_metadata: メタデータをJSONの末尾改行付きテキストとして書き出す ]
    # 処理: [ 1: NaN等を拒否してJSONへ直列化する, 2: 末尾に改行を付ける, 3: _writeへ渡して書き出す ]
    # 引数: [ path: 出力先のPath, value: メタデータのmapping ]
    # 戻り値: [ path: 書き出したパス ]
    # 副作用: [ 出力先ファイルを作成または置き換える ]
    # エラー: [ ValueError: JSONへ直列化できない値の時, OSError: 書込みに失敗した時 ]
    # }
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
