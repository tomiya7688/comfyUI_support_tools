from __future__ import annotations

from dataclasses import dataclass

BOM = "\ufeff"


# {
#   責務: [DuplicateLineResult: 重複行除去の結果と元の書式情報を表す]
#   フィールド: [text: 重複を除いた本文, total_lines: 元の行数, kept_lines: 残した行数, removed_lines: 削除した行数, newline: 使用した改行, has_bom: BOMを保つか, has_trailing_newline: 末尾改行を保つか]
#   処理: [プレビューと実行の両方で同じ結果を使えるようにする]
# }
@dataclass(frozen=True)
class DuplicateLineResult:
    text: str
    total_lines: int
    kept_lines: int
    removed_lines: int
    newline: str
    has_bom: bool
    has_trailing_newline: bool


# {
#   責務: [line_key: 重複判定に使う比較キーを作る]
#   処理: [1: 行末の改行を除く, 2: 空白無視が有効なら前後空白を除き連続空白を1つにする, 3: 大小文字無視が有効なら小文字化する]
#   引数: [line: 比較する行, ignore_case: 大小文字を同一視するか, ignore_spaces: 空白の差を同一視するか]
#   戻り値: [str: 比較キー]
#   補足: [改行は常に比較対象から外す]
# }
def line_key(line: str, ignore_case: bool = False, ignore_spaces: bool = False) -> str:
    key = line.rstrip("\r\n")
    if ignore_spaces:
        key = " ".join(key.split())
    if ignore_case:
        key = key.casefold()
    return key


# {
#   責務: [remove_duplicate_lines: 行の列から重複行を取り除く]
#   処理: [1: 出現順に走査する, 2: 改行を除いた比較キーで初出だけを残す]
#   引数: [lines: 行のlist, ignore_case: 大小文字を同一視するか, ignore_spaces: 空白の差を同一視するか]
#   戻り値: [list[str]: 初出順の一意な行のlist]
#   補足: [改行の有無は重複判定に影響させない]
# }
def remove_duplicate_lines(
    lines: list[str], ignore_case: bool = False, ignore_spaces: bool = False
) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for line in lines:
        key = line_key(line, ignore_case, ignore_spaces)
        if key not in seen:
            seen.add(key)
            unique.append(line)
    return unique


# {
#   責務: [dedupe_text: 本文の重複行を取り除き、元の改行形式・BOM・末尾改行を保つ]
#   処理: [1: BOMと改行形式を検出する, 2: 改行をそろえて行へ分ける, 3: 比較キーで重複を除く, 4: 元の書式で本文を組み立てる]
#   引数: [text: 対象の本文, ignore_case: 大小文字を同一視するか, ignore_spaces: 空白の差を同一視するか]
#   戻り値: [DuplicateLineResult: 重複を除いた本文と件数、保持した書式]
#   補足: [ファイル入出力を持たない純粋関数]
# }
def dedupe_text(
    text: str, ignore_case: bool = False, ignore_spaces: bool = False
) -> DuplicateLineResult:
    has_bom = text.startswith(BOM)
    body = text[len(BOM) :] if has_bom else text
    newline = "\r\n" if "\r\n" in body else ("\r" if "\r" in body and "\n" not in body else "\n")
    normalized = body.replace("\r\n", "\n").replace("\r", "\n")
    has_trailing_newline = normalized.endswith("\n")
    if not normalized:
        lines: list[str] = []
    else:
        lines = normalized.split("\n")
        if has_trailing_newline:
            lines = lines[:-1]
    kept = remove_duplicate_lines(lines, ignore_case, ignore_spaces)
    rebuilt = newline.join(kept)
    if has_trailing_newline and kept:
        rebuilt += newline
    result_text = (BOM if has_bom else "") + rebuilt
    return DuplicateLineResult(
        text=result_text,
        total_lines=len(lines),
        kept_lines=len(kept),
        removed_lines=len(lines) - len(kept),
        newline=newline,
        has_bom=has_bom,
        has_trailing_newline=has_trailing_newline,
    )

