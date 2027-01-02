from __future__ import annotations

import re
from dataclasses import dataclass

SIMPLE_MODE = "simple"
SYNTAX_MODE = "syntax"
MODES = (SIMPLE_MODE, SYNTAX_MODE)

_OPEN = "([{<"
_CLOSE = ")]}>"
_PAIRS = {"(": ")", "[": "]", "{": "}", "<": ">"}
_SPLIT_CHARS = ",\n\r"


# {
#   責務: [PromptSplitResult: プロンプト入力を要素へ分けた結果を表す]
#   フィールド: [entries: 分割した要素の列, warnings: 構文の気になる点の警告列]
#   処理: [呼出し側が要素と警告を分けて扱えるようにする]
# }
@dataclass(frozen=True)
class PromptSplitResult:
    entries: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


# {
#   責務: [_split_syntax_entries: 深さ0のカンマと改行だけで要素を分ける]
#   処理: [1: エスケープを考慮して括弧の深さを数える, 2: 深さ0の区切りだけで分割する, 3: 対応しない閉じ記号や未閉じ記号を警告に集める]
#   引数: [text: 入力文字列]
#   戻り値: [tuple[list[str], list[str]]: 分割した要素と警告]
#   補足: [重み・エスケープ・wildcard・LoRA構文の中の区切りでは分割しない]
# }
def _split_syntax_entries(text: str) -> tuple[list[str], list[str]]:
    entries: list[str] = []
    warnings: list[str] = []
    buffer: list[str] = []
    stack: list[str] = []
    escaped = False
    for char in text:
        if escaped:
            buffer.append(char)
            escaped = False
            continue
        if char == "\\":
            buffer.append(char)
            escaped = True
            continue
        if char in _OPEN:
            stack.append(char)
            buffer.append(char)
            continue
        if char in _CLOSE:
            if stack and _PAIRS[stack[-1]] == char:
                stack.pop()
            else:
                warnings.append(f"対応しない閉じ記号があります: {char}")
            buffer.append(char)
            continue
        if char in _SPLIT_CHARS and not stack:
            entries.append("".join(buffer))
            buffer = []
            continue
        buffer.append(char)
    if escaped:
        warnings.append("末尾にエスケープが残っています")
    for char in stack:
        warnings.append(f"閉じられていない記号があります: {char}")
    entries.append("".join(buffer))
    return entries, warnings


# {
#   責務: [split_prompt_entries: 入力方式に応じてプロンプト入力を要素へ分ける]
#   処理: [1: 単純モードならカンマと改行で分割する, 2: 構文保持モードなら深さ0の区切りだけで分割する, 3: 空白だけの要素を除く]
#   引数: [text: 入力文字列, mode: 入力方式（simple または syntax）]
#   戻り値: [PromptSplitResult: 要素の列と警告の列]
#   エラー: [ValueError: 未知の入力方式を渡した場合]
# }
def split_prompt_entries(text: str, mode: str = SYNTAX_MODE) -> PromptSplitResult:
    if mode not in MODES:
        raise ValueError(f"未知の入力方式です: {mode}")
    if mode == SIMPLE_MODE:
        parts = re.split(r"[,\n\r]+", text)
        warnings: list[str] = []
    else:
        parts, warnings = _split_syntax_entries(text)
    entries = tuple(part.strip() for part in parts if part.strip())
    return PromptSplitResult(entries=entries, warnings=tuple(warnings))


# {
#   責務: [entry_key: 重複判定に使う比較キーを作る]
#   処理: [1: アンダースコアを空白として扱う, 2: 連続空白を1つにする, 3: 大小文字を無視する]
#   引数: [entry: 比較する要素]
#   戻り値: [str: 比較キー]
# }
def entry_key(entry: str) -> str:
    return re.sub(r"\s+", " ", entry.replace("_", " ")).casefold()


# {
#   責務: [normalize_entries: 要素の重複を取り除き初出順に並べる]
#   処理: [1: 比較キーを作る, 2: 初出だけを残す]
#   引数: [entries: 要素の列]
#   戻り値: [list[str]: 初出順の一意な要素]
# }
def normalize_entries(entries: tuple[str, ...] | list[str]) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        key = entry_key(entry)
        if key not in seen:
            seen.add(key)
            unique.append(entry)
    return unique


# {
#   責務: [compose_entries: 先頭文字列・要素・末尾文字列から1つのプロンプトを作る]
#   処理: [1: 先頭と末尾の前後空白を除く, 2: 空でない部分だけをカンマで連結する]
#   引数: [prefix: 先頭に追加する文字列, entries: 要素の列, suffix: 末尾に追加する文字列]
#   戻り値: [str: 組み立てたプロンプト]
# }
def compose_entries(prefix: str, entries: list[str], suffix: str) -> str:
    parts = (prefix.strip(), ", ".join(entries), suffix.strip())
    return ", ".join(part for part in parts if part)
