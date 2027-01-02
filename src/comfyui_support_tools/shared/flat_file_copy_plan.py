from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

COPY = "copy"
MOVE = "move"
OPERATIONS = (COPY, MOVE)

SKIP_SAME_FILE = "same_file"
SKIP_SYMLINK = "symlink"
SKIP_IDENTICAL = "identical"


# {
#   責務: [_same_content: 2つのファイルの内容が同じかを判定する]
#   処理: [1: サイズが違えば偽を返す, 2: 分割して読み込み、内容の違いがあれば偽を返す, 3: 最後まで同じなら真を返す]
#   引数: [left: 比較するファイル, right: 比較するファイル]
#   戻り値: [bool: 内容が同じならtrue]
#   エラー: [OSError: 読み込みに失敗した場合]
#   補足: [再実行で同じ内容を増やさないために使う]
# }
def _same_content(left: Path, right: Path) -> bool:
    if left.stat().st_size != right.stat().st_size:
        return False
    with left.open("rb") as left_file, right.open("rb") as right_file:
        while True:
            left_chunk = left_file.read(65536)
            right_chunk = right_file.read(65536)
            if left_chunk != right_chunk:
                return False
            if not left_chunk:
                return True


# {
#   責務: [FlatCopyEntry: 1ファイルの転送予定を表す]
#   フィールド: [source: 元ファイル, target: 出力先, skip_reason: 転送しない理由（空なら転送する）]
#   処理: [skippedで転送対象かどうかを判定できるようにする]
# }
@dataclass(frozen=True)
class FlatCopyEntry:
    source: Path
    target: Path
    skip_reason: str = ""

    # {
    #   責務: [skipped: この予定が転送対象外かどうかを返す]
    #   処理: [skip_reasonが入っているかで判定する]
    #   引数: [self: 予定]
    #   戻り値: [bool: 転送しないならtrue]
    # }
    @property
    def skipped(self) -> bool:
        return bool(self.skip_reason)


# {
#   責務: [FlatCopyPlan: 実行前に確定した転送予定の一覧を表す]
#   フィールド: [entries: 元ファイルごとの予定, renamed: 名前衝突を避けて改名した件数]
#   処理: [転送対象と対象外を分けて取り出せるようにする]
# }
@dataclass(frozen=True)
class FlatCopyPlan:
    entries: tuple[FlatCopyEntry, ...] = ()
    renamed: int = 0

    # {
    #   責務: [planned: 実際に転送する予定だけを返す]
    #   処理: [skip_reasonが空の予定だけを取り出す]
    #   引数: [self: 予定一覧]
    #   戻り値: [tuple[FlatCopyEntry, ...]: 転送する予定]
    # }
    @property
    def planned(self) -> tuple[FlatCopyEntry, ...]:
        return tuple(entry for entry in self.entries if not entry.skipped)

    # {
    #   責務: [skipped: 転送しない予定だけを返す]
    #   処理: [skip_reasonがある予定だけを取り出す]
    #   引数: [self: 予定一覧]
    #   戻り値: [tuple[FlatCopyEntry, ...]: 転送しない予定]
    # }
    @property
    def skipped(self) -> tuple[FlatCopyEntry, ...]:
        return tuple(entry for entry in self.entries if entry.skipped)


# {
#   責務: [_is_within: 子パスが親パスの配下にあるかを判定する]
#   処理: [1: 両方を解決して比較する, 2: 同じパスは配下とみなさない]
#   引数: [child: 子パス, parent: 親パス]
#   戻り値: [bool: 配下ならtrue]
# }
def _is_within(child: Path, parent: Path) -> bool:
    return child != parent and parent in child.parents


# {
#   責務: [validate_directories: 入力・出力フォルダと操作種別を検証する]
#   処理: [1: 空欄と操作種別を確認する, 2: 入力を解決して存在を確認する, 3: 同一・入れ子の関係を拒否する]
#   引数: [input_dir: 入力フォルダの文字列, output_dir: 出力フォルダの文字列, operation: 操作種別]
#   戻り値: [list[str]: 問題の一覧（空なら実行可能）]
#   補足: [出力が入力の配下にあると再走査で二重処理になるため、入れ子は明示的に拒否する]
# }
def validate_directories(input_dir: str, output_dir: str, operation: str) -> list[str]:
    errors: list[str] = []
    if operation not in OPERATIONS:
        errors.append(f"操作は {COPY} または {MOVE} を指定してください")
    if not input_dir.strip():
        errors.append("入力フォルダを指定してください")
    if not output_dir.strip():
        errors.append("出力フォルダを指定してください")
    if errors:
        return errors
    source = Path(input_dir).expanduser().resolve()
    destination = Path(output_dir).expanduser().resolve()
    if not source.is_dir():
        errors.append(f"入力フォルダが存在しません: {source}")
    if source == destination:
        errors.append("入力フォルダと出力フォルダが同じです")
    elif _is_within(destination, source):
        errors.append("出力フォルダを入力フォルダの中には置けません")
    elif _is_within(source, destination):
        errors.append("入力フォルダを出力フォルダの中には置けません")
    return errors


# {
#   責務: [_iter_source_files: 入力フォルダ配下のファイルを決定的な順序で列挙する]
#   処理: [1: サブフォルダを昇順でたどる, 2: ファイル名の大小文字を無視して並べる]
#   引数: [root: 入力フォルダ]
#   戻り値: [list[Path]: 相対パス順のファイル一覧]
# }
def _iter_source_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs.sort(key=str.casefold)
        for name in sorted(files, key=str.casefold):
            found.append(Path(current) / name)
    return sorted(found, key=lambda item: str(item.relative_to(root)).casefold())


# {
#   責務: [build_plan: 入力フォルダのファイルから実行前の転送予定を作る]
#   処理: [1: 出力先の既存名を集める, 2: 入力を決定的な順で列挙する, 3: シンボリックリンクと同一ファイルを対象外にする, 4: 名前衝突は連番で決定的に解決する]
#   引数: [input_dir: 入力フォルダ, output_dir: 出力フォルダ, operation: 操作種別]
#   戻り値: [FlatCopyPlan: 転送予定一覧と改名件数]
#   補足: [ファイル入出力は行わない。実際の転送は呼出し側が行う]
# }
def build_plan(input_dir: Path, output_dir: Path, operation: str) -> FlatCopyPlan:
    source_root = input_dir.resolve()
    destination_root = output_dir.resolve()
    used: set[str] = set()
    if destination_root.is_dir():
        used = {path.name for path in destination_root.iterdir()}
    entries: list[FlatCopyEntry] = []
    renamed = 0
    for path in _iter_source_files(source_root):
        resolved = path.resolve()
        if path.is_symlink() or not resolved.exists():
            entries.append(FlatCopyEntry(path, destination_root / path.name, SKIP_SYMLINK))
            continue
        existing_target = destination_root / path.name
        if existing_target.is_file() and resolved != existing_target.resolve():
            if _same_content(resolved, existing_target):
                entries.append(FlatCopyEntry(path, existing_target, SKIP_IDENTICAL))
                continue
        if resolved.parent == destination_root:
            entries.append(FlatCopyEntry(path, destination_root / path.name, SKIP_SAME_FILE))
            continue
        target_name = path.name
        if target_name in used:
            stem = path.stem
            suffix = path.suffix
            index = 1
            while True:
                candidate = f"{stem}_{index}{suffix}"
                if candidate not in used:
                    target_name = candidate
                    break
                index += 1
            renamed += 1
        used.add(target_name)
        entries.append(FlatCopyEntry(path, destination_root / target_name))
    return FlatCopyPlan(entries=tuple(entries), renamed=renamed)
