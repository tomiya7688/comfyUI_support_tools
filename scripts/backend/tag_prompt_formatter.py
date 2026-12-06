from __future__ import annotations

import re


# {
#   責務: [normalize_tags: タグ文字列を区切りで分け、表記揺れを除いた一意なタグlistを作る]
#   処理: [1: カンマと改行で分割する, 2: 前後の空白を除く, 3: アンダースコアと空白を同一視して初出のみ残す]
#   引数: [text: タグを含む文字列]
#   戻り値: [list[str]: 初出順の一意なタグlist]
#   補足: [ファイル入出力を持たないため、テストやGUI以外からも使える]
# }
def normalize_tags(text: str) -> list[str]:
    tokens = [token.strip() for token in re.split(r"[,\n\r]+", text) if token.strip()]
    unique: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        key = re.sub(r"\s+", " ", token.replace("_", " ")).casefold()
        if key not in seen:
            seen.add(key)
            unique.append(token)
    return unique


# {
#   責務: [compose_prompt: 先頭文字列・タグ列・末尾文字列を一つの生成プロンプトへ連結する]
#   処理: [1: 先頭と末尾の前後空白を除く, 2: 空の要素を除く, 3: カンマ区切りで連結する]
#   引数: [prefix: 先頭に追加する文字列, tags: 一意なタグlist, suffix: 末尾に追加する文字列]
#   戻り値: [str: 生成プロンプト]
#   補足: [空のタグ列や空の追加文字列は出力に含めない]
# }
def compose_prompt(prefix: str, tags: list[str], suffix: str) -> str:
    parts = (prefix.strip(), ", ".join(tags), suffix.strip())
    return ", ".join(part for part in parts if part)
