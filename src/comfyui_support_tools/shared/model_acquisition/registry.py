"""取得定義（登録簿）の1件を表し、項目の範囲と形式を検証する。

取得元URL・版固定・ファイル名・SHA-256・形式・配置先スロット・ライセンス・商用可否を保持する。
認証トークンの値は保持せず、読み取る環境変数名だけを持つ。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

# 配置先スロット。実際の配置は models/<スロット>/ 配下に限る。
SLOT_CHECKPOINTS = "checkpoints"
SLOT_EMBEDDINGS = "embeddings"
SLOT_VISION = "vision"
SLOT_SEGMENTATION = "segmentation"
SLOT_POSE = "pose"
SLOTS = frozenset({SLOT_CHECKPOINTS, SLOT_EMBEDDINGS, SLOT_VISION, SLOT_SEGMENTATION, SLOT_POSE})

# 取得してよい形式。
FILE_FORMATS = frozenset({"safetensors", "onnx", "pth", "pt"})

# ライセンス上の利用可否。prohibited は取得も同梱もしない。
USAGE_PERMITTED = "permitted"
USAGE_PROHIBITED = "prohibited"
LICENSE_USAGES = frozenset({USAGE_PERMITTED, USAGE_PROHIBITED})

# 商用利用の可否。unknown は未確認を明示する値。
COMMERCIAL_YES = "yes"
COMMERCIAL_NO = "no"
COMMERCIAL_UNKNOWN = "unknown"
COMMERCIAL_VALUES = frozenset({COMMERCIAL_YES, COMMERCIAL_NO, COMMERCIAL_UNKNOWN})

_IDENTIFIER_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_ENV_NAME_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]*$")
_REVISION_MAX_LENGTH = 64


# {
#   責務: [ModelEntry: 登録簿1件の取得定義を保持する]
#   フィールド: [
#     feature: 利用する機能の識別子（例: image_generation）
#     model_id: モデルの識別子（機能内で一意）
#     source_url: 取得元URL（https のみ）
#     revision: 版固定（コミットまたは版番号）
#     file_name: 保存するファイル名（パス区切りを含まない）
#     sha256: 期待するSHA-256（小文字の16進64桁）
#     file_format: 形式（safetensors / onnx / pth / pt）
#     slot: 配置先スロット
#     license_name: ライセンス名
#     license_usage: 利用可否（permitted / prohibited）
#     commercial_use: 商用利用の可否（yes / no / unknown）
#     auth_env: 認証トークンを読む環境変数名。不要なら空文字
#   ]
#   処理: [
#     1: 各項目を保持する（値の検証はしない）
#   ]
#   補足: [
#     認証トークンの値は保持しない。読み取る環境変数名だけを持つ。
#   ]
# }
@dataclass(frozen=True)
class ModelEntry:
    feature: str
    model_id: str
    source_url: str
    revision: str
    file_name: str
    sha256: str
    file_format: str
    slot: str
    license_name: str
    license_usage: str
    commercial_use: str
    auth_env: str = ""


# {
#   責務: [validate_model_entry: 登録簿1件の項目が取得可能な形で埋まっているか検証する]
#   処理: [
#     1: 識別子・版固定・ライセンス名が空でないか確認する
#     2: 取得元URLがhttpsで、認証情報を含まないか確認する
#     3: ファイル名がパス区切りを含まない単一の名前か確認する
#     4: SHA-256が小文字の16進64桁か確認する
#     5: 形式・スロット・利用可否・商用可否が既知の値か確認する
#     6: 認証環境変数名が空か、環境変数名の形式か確認する
#   ]
#   引数: [entry: 検証する取得定義]
#   戻り値: [None: 問題が無い場合]
#   エラー: [ValueError: いずれかの項目が不正な場合]
# }
def validate_model_entry(entry: ModelEntry) -> None:
    # 識別子と版固定を確認する
    if not _IDENTIFIER_PATTERN.match(entry.feature):
        raise ValueError(f"feature が不正です: {entry.feature!r}")
    if not _IDENTIFIER_PATTERN.match(entry.model_id):
        raise ValueError(f"model_id が不正です: {entry.model_id!r}")
    if not entry.revision or len(entry.revision) > _REVISION_MAX_LENGTH:
        raise ValueError("revision は1文字以上64文字以下で指定してください")
    if any(ch.isspace() for ch in entry.revision):
        raise ValueError("revision に空白を含めることはできません")
    if not entry.license_name.strip():
        raise ValueError("license_name が空です")

    # 取得元URLは https のみ、認証情報（userinfo）を含まないものに限る
    parts = urlsplit(entry.source_url)
    if parts.scheme != "https" or not parts.netloc or "@" in parts.netloc:
        raise ValueError("source_url は認証情報を含まない https のURLにしてください")

    # ファイル名はパス区切りを含まない単一の名前に限る
    name = entry.file_name
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise ValueError(f"file_name が不正です: {name!r}")

    # SHA-256 の形式（小文字の16進64桁）を確認する
    if not _SHA256_PATTERN.match(entry.sha256):
        raise ValueError("sha256 は小文字の16進64桁にしてください")

    # 列挙値は既知の値に限る
    if entry.file_format not in FILE_FORMATS:
        raise ValueError(f"file_format が未知の値です: {entry.file_format!r}")
    if entry.slot not in SLOTS:
        raise ValueError(f"slot が未知の値です: {entry.slot!r}")
    if entry.license_usage not in LICENSE_USAGES:
        raise ValueError(f"license_usage が未知の値です: {entry.license_usage!r}")
    if entry.commercial_use not in COMMERCIAL_VALUES:
        raise ValueError(f"commercial_use が未知の値です: {entry.commercial_use!r}")

    # 認証環境変数名は空、または環境変数名の形式に限る（トークンの値は書かない）
    if entry.auth_env and not _ENV_NAME_PATTERN.match(entry.auth_env):
        raise ValueError("auth_env は環境変数名（大文字・数字・_）で指定してください")
