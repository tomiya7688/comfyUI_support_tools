"""Pixiv作品の保存先フォルダとファイル名の計画（純粋ロジック）。

作品タイトルや投稿者名をパスへ入れず、数字の作品IDとページ番号だけでファイル名を決める。
ファイルシステムへの作成・書き込みは行わず、パスの組み立てだけを返す。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from .models import PixivWorkMetadata

# 画像ページとして受け付ける拡張子。小文字・ドット無しで比較する。
ALLOWED_PAGE_EXTENSIONS = frozenset({"jpg", "png", "gif", "webp"})

# 論理パスは常に PurePosixPath で扱う（OSのパス形式に依存させない）。
# 保存先の固定名。作品ごとのフォルダ直下に置く。
DATASET_WORKS_DIRNAME = "works"
WORK_IMAGES_DIRNAME = "images"
WORK_JSON_FILENAME = "work.json"
PROVENANCE_JSON_FILENAME = "provenance.json"


# {
#   責務: [WorkLayout: 1作品ぶんの保存先パスを保持する]
#   フィールド: [
#     work_dir: 作品フォルダ（works/<work_id>）
#     images_dir: 画像フォルダ（works/<work_id>/images）
#     work_json: 作品metadataの保存先
#     provenance_json: 出典情報の保存先
#     page_files: ページ順の画像ファイルパス（1ページ目から順）
#   ]
#   処理: [なし: 値の保持のみを行う]
#   引数: []
#   戻り値: []
# }
@dataclass(frozen=True)
class WorkLayout:
    work_dir: PurePosixPath
    images_dir: PurePosixPath
    work_json: PurePosixPath
    provenance_json: PurePosixPath
    page_files: tuple[PurePosixPath, ...]


# {
#   責務: [plan_work_layout: 作品1件の保存先パスとページ順のファイル名を決める]
#   処理: [
#     1: ページごとの拡張子の数が page_count と一致するか検証する
#     2: 各拡張子が許可された画像形式か検証する
#     3: dataset_root/works/<work_id> を作品フォルダとして組み立てる
#     4: <work_id>_p<NNNN>.<ext> の形式でページ順にファイル名を決める
#     5: work.json と provenance.json の保存先を決める
#   ]
#   引数: [
#     dataset_root: データセットの保存ルート（パスとして扱うだけで作成しない）,
#     metadata: 対象作品のmetadata（work_id と page_count を使う）,
#     page_extensions: ページ順の拡張子（ドット無し、長さは page_count と一致させる）
#   ]
#   戻り値: [WorkLayout: 作品1件ぶんの保存先パス]
#   エラー: [ValueError: 拡張子の数が不一致、または未許可の拡張子の場合]
# }
def plan_work_layout(
    dataset_root: PurePosixPath | str,
    metadata: PixivWorkMetadata,
    page_extensions: Sequence[str],
) -> WorkLayout:
    # ページ数と拡張子の数が違うと、ページとファイルの対応が壊れるため拒否する
    if len(page_extensions) != metadata.page_count:
        raise ValueError(
            f"page_extensions の数（{len(page_extensions)}）が page_count（{metadata.page_count}）と一致しません"
        )
    # 許可されない拡張子は画像として扱えないため拒否する
    normalized: list[str] = []
    for ext in page_extensions:
        lowered = str(ext).lower()
        if lowered not in ALLOWED_PAGE_EXTENSIONS:
            raise ValueError(f"未許可の拡張子です: {ext!r}")
        normalized.append(lowered)

    root = PurePosixPath(dataset_root)
    # 作品フォルダは作品IDだけで決め、タイトル等の任意文字列をパスへ入れない
    work_dir = root / DATASET_WORKS_DIRNAME / metadata.work_id
    images_dir = work_dir / WORK_IMAGES_DIRNAME
    # ページ番号は1始まりで4桁ゼロ埋めし（MAX_PAGE_COUNT の1000まで辞書順が並び順と一致する）、ファイル名の並び順をページ順に保つ
    page_files = tuple(
        images_dir / f"{metadata.work_id}_p{index:04d}.{ext}"
        for index, ext in enumerate(normalized, start=1)
    )
    return WorkLayout(
        work_dir=work_dir,
        images_dir=images_dir,
        work_json=work_dir / WORK_JSON_FILENAME,
        provenance_json=work_dir / PROVENANCE_JSON_FILENAME,
        page_files=page_files,
    )
