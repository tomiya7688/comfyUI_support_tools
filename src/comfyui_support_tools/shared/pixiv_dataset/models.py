"""Pixiv Dataset Downloader の作品metadata・provenance・権限フラグのデータモデル。

Pixiv APIやネットワーク、ファイル書き込みを呼ばず、値の検証と辞書化だけを行う純粋ロジック。
認証情報（refresh token等）はこのモデルに含めない。権限フラグは推測で allowed にせず、既定は unknown とする。
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

# 作品種別。ugoira は後続段階で原データ・変換結果の扱いを決める。
WORK_TYPE_ILLUSTRATION = "illustration"
WORK_TYPE_MANGA = "manga"
WORK_TYPE_UGOIRA = "ugoira"
WORK_TYPES = frozenset({WORK_TYPE_ILLUSTRATION, WORK_TYPE_MANGA, WORK_TYPE_UGOIRA})

# 学習・再配布の許諾状態。推測で allowed にせず、不明は unknown として保持する。
PERMISSION_UNKNOWN = "unknown"
PERMISSION_ALLOWED = "allowed"
PERMISSION_DISALLOWED = "disallowed"
PERMISSION_USER_REVIEWED = "user-reviewed"
PERMISSION_VALUES = frozenset(
    {PERMISSION_UNKNOWN, PERMISSION_ALLOWED, PERMISSION_DISALLOWED, PERMISSION_USER_REVIEWED}
)

# 出典種別。Pixiv以外のsourceは本段階の対象外。
SOURCE_PIXIV = "pixiv"

# 作品IDはPixivの数字だけの識別子に限る。パスへ入れても区切り文字を含まないことを保証する。
_WORK_ID_PATTERN = re.compile(r"^[0-9]+$")
# 1作品あたりのページ数の上限。Pixivの漫画作品の実用範囲を超える値を弾くための保守的な値。
MAX_PAGE_COUNT = 1000


# {
#   責務: [validate_work_id: 作品IDが数字だけの文字列か検証する]
#   処理: [
#     1: 文字列型であることを確認する
#     2: 数字だけで構成されることを確認する
#   ]
#   引数: [value: 検証する作品ID]
#   戻り値: [str: 検証済みの作品ID]
#   エラー: [ValueError: 文字列でない、または数字以外を含む場合]
# }
def validate_work_id(value: object) -> str:
    # 文字列以外は作品IDとして扱えないため拒否する
    if not isinstance(value, str):
        raise ValueError("work_id は文字列で指定してください")
    # 数字以外を含むIDはパス構成や外部APIの解釈を曖昧にするため拒否する
    if not _WORK_ID_PATTERN.fullmatch(value):
        raise ValueError(f"work_id は数字だけで指定してください: {value!r}")
    return value


# {
#   責務: [validate_permission: 許諾状態の値が既知の値か検証する]
#   処理: [
#     1: 値が既知の許諾状態に含まれるか確認する
#   ]
#   引数: [value: 検証する許諾状態, field_name: エラー表示に使う項目名]
#   戻り値: [str: 検証済みの許諾状態]
#   エラー: [ValueError: 未知の許諾状態の場合]
# }
def validate_permission(value: object, field_name: str) -> str:
    # 既知の値以外は推測での解釈を避けるため拒否する
    if value not in PERMISSION_VALUES:
        raise ValueError(f"{field_name} が未知の許諾状態です: {value!r}")
    return str(value)


# {
#   責務: [PixivWorkMetadata: Pixiv作品1件のmetadataを保持し、必須項目と型を検証する]
#   フィールド: [
#     work_id: 作品ID（数字だけの文字列）
#     title: 作品タイトル
#     user_id: 投稿者ID（数字だけの文字列）
#     user_name: 投稿者名
#     work_type: 作品種別（illustration / manga / ugoira）
#     page_count: ページ数（1以上）
#     tags: Pixiv上のタグ（原文のまま保持し、正規化は別段階）
#     description: 作品説明文
#     creation_date: 作成日時（ISO 8601文字列。解析は行わない）
#     bookmark_count: ブックマーク数（APIが返さない場合は None）
#     view_count: 閲覧数（APIが返さない場合は None）
#     restriction: 年齢制限・閲覧制限の表示値（不明は unknown）
#     ai_generated: AI生成フラグ（不明は None）
#     source_url: 作品の参照URL（認証情報を含まない）
#   ]
#   処理: [
#     1: work_id と user_id を数字だけの文字列として検証する
#     2: work_type が既知の種別か検証する
#     3: page_count が 1 以上 MAX_PAGE_COUNT 以下の整数か検証する
#     4: tags が文字列のタプルか検証する
#   ]
#   引数: []
#   戻り値: []
#   エラー: [ValueError: いずれかの項目が不正な場合]
# }
@dataclass(frozen=True)
class PixivWorkMetadata:
    work_id: str
    title: str
    user_id: str
    user_name: str
    work_type: str
    page_count: int
    tags: tuple[str, ...] = ()
    description: str = ""
    creation_date: str = ""
    bookmark_count: int | None = None
    view_count: int | None = None
    restriction: str = "unknown"
    ai_generated: bool | None = None
    source_url: str = ""

    # {
    #   責務: [__post_init__: 生成直後に作品metadataの必須項目と型を検証する]
    #   処理: [
    #     1: work_id と user_id を数字だけの文字列として検証する
    #     2: work_type が既知の種別か検証する
    #     3: page_count が 1 以上 MAX_PAGE_COUNT 以下の整数か検証する
    #     4: tags が文字列だけを要素とするタプルか検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        validate_work_id(self.work_id)
        validate_work_id(self.user_id)
        if self.work_type not in WORK_TYPES:
            raise ValueError(f"未知の作品種別です: {self.work_type!r}")
        if isinstance(self.page_count, bool) or not isinstance(self.page_count, int):
            raise ValueError("page_count は整数で指定してください")
        if not 1 <= self.page_count <= MAX_PAGE_COUNT:
            raise ValueError(f"page_count は 1 以上 {MAX_PAGE_COUNT} 以下で指定してください")
        if not isinstance(self.tags, tuple) or not all(isinstance(t, str) for t in self.tags):
            raise ValueError("tags は文字列のタプルで指定してください")

    # {
    #   責務: [to_dict: metadataを work.json へ保存できる辞書へ変換する]
    #   処理: [
    #     1: 全フィールドを辞書へ変換する
    #     2: タプルのtagsを一覧へ変換する
    #   ]
    #   引数: []
    #   戻り値: [dict[str, Any]: JSON保存可能な作品metadata]
    # }
    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["tags"] = list(self.tags)
        return data


# {
#   責務: [SourceProvenance: 作品の出典と学習・再配布の許諾状態を保持する]
#   フィールド: [
#     source: 出典種別（現段階は pixiv 固定）
#     work_id: 出典の作品ID（数字だけの文字列）
#     creator_id: 投稿者ID（数字だけの文字列）
#     source_url: 作品の参照URL（認証情報を含まない）
#     query_preset_id: 取得に使った検索プリセットID（無ければ None）
#     downloaded_at: 取得日時（ISO 8601文字列。未取得の段階では空）
#     local_hash: 保存画像の sha256（hex）。未計算の段階では空
#     training_permission: 学習利用の許諾状態（既定 unknown）
#     redistribution_permission: 再配布の許諾状態（既定 unknown）
#     notes: 利用者が残す補足メモ
#   ]
#   処理: [
#     1: work_id と creator_id を数字だけの文字列として検証する
#     2: 学習・再配布の許諾状態が既知の値か検証する
#   ]
#   引数: []
#   戻り値: []
#   エラー: [ValueError: IDや許諾状態が不正な場合]
# }
@dataclass(frozen=True)
class SourceProvenance:
    work_id: str
    creator_id: str
    source_url: str = ""
    query_preset_id: str | None = None
    downloaded_at: str = ""
    local_hash: str = ""
    training_permission: str = PERMISSION_UNKNOWN
    redistribution_permission: str = PERMISSION_UNKNOWN
    notes: str = ""
    source: str = SOURCE_PIXIV

    # {
    #   責務: [__post_init__: 生成直後にIDと許諾状態を検証する]
    #   処理: [
    #     1: work_id と creator_id を数字だけの文字列として検証する
    #     2: training_permission を既知の許諾状態として検証する
    #     3: redistribution_permission を既知の許諾状態として検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: IDまたは許諾状態が不正な場合]
    # }
    def __post_init__(self) -> None:
        validate_work_id(self.work_id)
        validate_work_id(self.creator_id)
        validate_permission(self.training_permission, "training_permission")
        validate_permission(self.redistribution_permission, "redistribution_permission")

    # {
    #   責務: [to_dict: provenanceを provenance.json へ保存できる辞書へ変換する]
    #   処理: [
    #     1: 全フィールドを辞書へ変換する
    #   ]
    #   引数: []
    #   戻り値: [dict[str, Any]: JSON保存可能な出典情報]
    # }
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
