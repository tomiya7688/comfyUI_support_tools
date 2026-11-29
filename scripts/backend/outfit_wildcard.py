"""タグ付け結果から服装タグだけを取り出し、服装ワイルドカードのテキストを作る。Tkinter非依存。"""

from __future__ import annotations

from comfyui_support_tools.applications.character_registry.process.processing.character_tag_taxonomy import (
    classify_character_tag,
)


# {
#   責務: [parse_tag_line: タグ付け結果の1行をtagのtupleへ分ける]
#   処理: [1: カンマで分割する, 2: 前後の空白を除く, 3: 空のtagを除く]
#   引数: [line: カンマ区切りのタグ行]
#   戻り値: [tuple[str, ...]: 分けたタグ（順序は元のまま）]
# }
def parse_tag_line(line: str) -> tuple[str, ...]:
    return tuple(tag.strip() for tag in line.split(",") if tag.strip())


# {
#   責務: [extract_outfit_tags: 1行のタグから服装に分類されたタグだけを取り出す]
#   処理: [1: タグを分ける, 2: outfitに分類されたものだけ残す, 3: 同じ行の重複を元の順序のまま除く]
#   引数: [tags: 1画像分のタグtuple]
#   戻り値: [tuple[str, ...]: 服装タグ（重複なし）]
# }
def extract_outfit_tags(tags: tuple[str, ...]) -> tuple[str, ...]:
    kept: list[str] = []
    for tag in tags:
        if classify_character_tag(tag) == "outfit" and tag not in kept:
            kept.append(tag)
    return tuple(kept)


# {
#   責務: [build_outfit_wildcard: タグ付け結果テキストから服装ワイルドカードのテキストを作る]
#   処理: [1: 1行ずつ服装タグを取り出す, 2: 服装タグが無い行は捨てる, 3: 同じ服装の組み合わせ（順不同）は最初の1つだけ残す, 4: 1行1服装で連結する]
#   引数: [text: タグ付け結果のテキスト（1行1画像）]
#   戻り値: [str: 1行1服装のワイルドカードテキスト。該当が無ければ空文字]
#   補足: [人物・文脈などの服装以外のタグは出力に含めない]
# }
def build_outfit_wildcard(text: str) -> str:
    seen: set[frozenset[str]] = set()
    lines: list[str] = []
    for raw in text.splitlines():
        outfit = extract_outfit_tags(parse_tag_line(raw))
        if not outfit:
            continue
        key = frozenset(outfit)
        if key in seen:
            continue
        seen.add(key)
        lines.append(", ".join(outfit))
    return "".join(f"{line}\n" for line in lines)
