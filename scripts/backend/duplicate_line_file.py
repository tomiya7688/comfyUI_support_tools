from __future__ import annotations

from pathlib import Path

from comfyui_support_tools.shared.artifact_io import atomic_write_bytes
from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy

from .duplicate_line_remover import DuplicateLineResult, dedupe_text


# {
#   責務: [read_text_keep_bom: BOMを本文の一部として保ったままテキストを読む]
#   処理: [1: バイト列を読む, 2: UTF-8として文字列へ変換する]
#   引数: [path: 読むファイルのパス]
#   戻り値: [str: BOMを含む本文]
#   エラー: [OSError: 読み込みに失敗した場合, UnicodeDecodeError: UTF-8として読めない場合]
# }
def read_text_keep_bom(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


# {
#   責務: [clean_file: 対象ファイルの重複行を取り除く。プレビューでは書き込まない]
#   処理: [1: 本文を読む, 2: 重複行を取り除いた本文を作る, 3: 実行時だけ原子的に書き換える]
#   引数: [path: 対象ファイル, ignore_case: 大小文字を同一視するか, ignore_spaces: 空白の差を同一視するか, dry_run: 書き込まずに結果だけ返すか]
#   戻り値: [DuplicateLineResult: 除去結果と保持した書式]
#   副作用: [dry_runが偽のとき対象ファイルを原子的に更新する]
#   エラー: [OSError: 読み込みまたは書き込みに失敗した場合]
#   補足: [書き込みは一時ファイル経由なので、失敗しても元の内容が壊れない]
# }
def clean_file(
    path: Path,
    ignore_case: bool = False,
    ignore_spaces: bool = False,
    dry_run: bool = True,
) -> DuplicateLineResult:
    result = dedupe_text(read_text_keep_bom(path), ignore_case, ignore_spaces)
    if not dry_run:
        atomic_write_bytes(path, result.text.encode("utf-8"), policy=ConflictPolicy.OVERWRITE)
    return result
