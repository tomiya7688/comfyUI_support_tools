"""外部モデル取得の共通基盤（登録簿の項目・SHA-256照合・一時ファイル経由の配置）。"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# 1回で読み込むバイト数（SHA-256 計算時のメモリ使用量を抑える）
HASH_CHUNK_SIZE = 1024 * 1024

# 取得処理の実体。(取得元URL, 書き込み先の一時ファイル) を受け取り、内容を一時ファイルへ書く。
Fetcher = Callable[[str, Path], None]

_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


# {
#   責務: [ModelAcquisitionError: モデル取得の失敗（不一致・取得失敗・登録内容の不正）を表す]
#   フィールド: [message: 失敗理由のメッセージ（RuntimeErrorの引数をそのまま保持する）]
# }
class ModelAcquisitionError(RuntimeError):
    pass


# {
#   責務: [ModelAcquisitionEntry: 登録簿の1件（取得元・版・SHA-256・配置先・ライセンス）を保持する]
#   フィールド: [entry_id: 登録ID, source_url: https取得元URL, revision: 版固定値（コミットまたは版番号）, file_name: 配置ファイル名, sha256: 期待するSHA-256（小文字64桁）, file_format: 形式（例: safetensors）, slot: 配置先スロット, license_name: ライセンス名, commercial_use: 商用利用可否]
# }
@dataclass(frozen=True)
class ModelAcquisitionEntry:
    entry_id: str
    source_url: str
    revision: str
    file_name: str
    sha256: str
    file_format: str
    slot: str
    license_name: str
    commercial_use: bool

    # {
    #   責務: [__post_init__: 登録項目の形式を検証し、不正な登録を生成時に拒否する]
    #   処理: [URLのscheme、版固定値、ファイル名がパス区切りを含まないこと、SHA-256の形式を確認する]
    #   引数: []
    #   戻り値: [None: 不正なら ValueError を送出する]
    # }
    def __post_init__(self) -> None:
        if not self.entry_id.strip():
            raise ValueError("登録IDが空です。")
        if not self.source_url.startswith("https://"):
            raise ValueError(f"取得元URLはhttps://で始まる必要があります: {self.entry_id}")
        if not self.revision.strip():
            raise ValueError(f"版固定値が空です: {self.entry_id}")
        if Path(self.file_name).name != self.file_name or self.file_name in ("", ".", ".."):
            raise ValueError(f"配置ファイル名が不正です: {self.file_name}")
        if not _SHA256_PATTERN.match(self.sha256):
            raise ValueError(f"SHA-256は小文字16進64桁で指定してください: {self.entry_id}")


# {
#   責務: [compute_sha256: ファイル内容のSHA-256を小文字16進文字列で求める]
#   処理: [HASH_CHUNK_SIZE単位でファイルを読み、ハッシュを更新する]
#   引数: [file_path: 計算対象のファイルパス]
#   戻り値: [str: 小文字16進64桁のSHA-256]
# }
def compute_sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(HASH_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


# {
#   責務: [acquire_model_file: 登録項目のモデルを取得し、SHA-256が一致したものだけ配置する]
#   処理: [配置済みで照合が一致すれば取得を省く。未配置なら一時ファイルへ取得し、SHA-256を照合して一致した時だけ置換する。不一致・取得失敗時は一時ファイルを削除して失敗を送出する]
#   引数: [entry: 登録簿の1件, destination_dir: 配置先ディレクトリ, fetch: 取得処理（URLと一時ファイルを受け取る）]
#   戻り値: [Path: 配置したモデルファイルのパス]
# }
def acquire_model_file(entry: ModelAcquisitionEntry, destination_dir: Path, fetch: Fetcher) -> Path:
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / entry.file_name
    if destination.is_file() and compute_sha256(destination) == entry.sha256:
        return destination

    # 一時ファイルは配置先と同じディレクトリに作り、os.replace を同一ファイルシステム内で完結させる
    file_descriptor, temporary_name = tempfile.mkstemp(
        dir=destination_dir, prefix=".", suffix=".part"
    )
    os.close(file_descriptor)
    temporary_path = Path(temporary_name)
    try:
        fetch(entry.source_url, temporary_path)
        actual_sha256 = compute_sha256(temporary_path)
        if actual_sha256 != entry.sha256:
            raise ModelAcquisitionError(
                f"SHA-256が一致しません: {entry.entry_id} expected={entry.sha256} actual={actual_sha256}"
            )
        os.replace(temporary_path, destination)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise
    return destination
