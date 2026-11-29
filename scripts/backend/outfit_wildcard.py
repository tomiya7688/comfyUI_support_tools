"""タグ付け結果から服装タグだけを取り出し、服装ワイルドカードのテキストを作る。Tkinter非依存。"""

from __future__ import annotations

import re

from src.comfyui_support_tools.applications.character_registry.api import classify_caption_tag

# 服装の表現に使う修飾語。色・素材・柄は、服の種類（outfit）と同じ行にある時だけ残す。
# 出典: DeepFashion-MultiModal の形状属性・素材属性の分け方を参考にした（doc/character_registry/outfit_wildcard.md）。
COLOR_WORDS = (
    "white",
    "black",
    "red",
    "blue",
    "green",
    "yellow",
    "pink",
    "purple",
    "brown",
    "gray",
    "grey",
    "orange",
    "beige",
    "navy",
    "gold",
    "silver",
)
MATERIAL_WORDS = (
    "denim",
    "leather",
    "cotton",
    "silk",
    "wool",
    "knit",
    "lace",
    "satin",
    "velvet",
    "chiffon",
    "linen",
    "fur",
)
PATTERN_WORDS = (
    "striped",
    "plaid",
    "checkered",
    "floral",
    "polka dot",
    "camouflage",
)
# 文の並び順。色 → 柄 → 素材 → 服の種類の順にして、「白いデニムのスカート」のように読めるようにする。
SLOT_ORDER = {"color": 0, "pattern": 1, "material": 2, "garment": 3}


# {
#   責務: [parse_tag_line: タグ付け結果の1行をtagのtupleへ分ける]
#   処理: [1: カンマで分割する, 2: 前後の空白を除く, 3: 空のtagを除く]
#   引数: [line: カンマ区切りのタグ行]
#   戻り値: [tuple[str, ...]: 分けたタグ（順序は元のまま）]
# }
def parse_tag_line(line: str) -> tuple[str, ...]:
    return tuple(tag.strip() for tag in line.split(",") if tag.strip())


# {
#   責務: [normalize_modifier: タグを修飾語の照合用の形（小文字・区切りを空白）へ直す]
#   処理: [アンダースコアとハイフンを空白に置き換え、小文字にして前後の空白を除く]
#   引数: [tag: 1つのタグ]
#   戻り値: [str: 照合用の文字列]
# }
def normalize_modifier(tag: str) -> str:
    return re.sub(r"[_\-]+", " ", tag).strip().lower()


# {
#   責務: [modifier_slot: 修飾語タグが色・柄・素材のどれかを返す]
#   処理: [1: 正規化したタグが語彙と完全に一致するかを調べる, 2: 色・柄・素材の順に一致を探し、無ければNoneを返す]
#   引数: [tag: 1つのタグ]
#   戻り値: [str | None: color, pattern, material のいずれか。該当なしはNone]
#   補足: [部分一致は使わない。white background や red lips のような場面・外見の語句を服装として残さないため]
# }
def modifier_slot(tag: str) -> str | None:
    normalized = normalize_modifier(tag)
    if normalized in COLOR_WORDS:
        return "color"
    if normalized in PATTERN_WORDS:
        return "pattern"
    if normalized in MATERIAL_WORDS:
        return "material"
    return None


# {
#   責務: [extract_outfit_tags: 1行のタグから服装の表現に使うタグだけを取り出す]
#   処理: [1: 服の種類（outfit）のタグを残す, 2: 同じ行に服の種類がある時だけ、色・柄・素材の修飾語を残す, 3: 人物・文脈に分類されたものは修飾語でも除く, 4: 同じ行の重複を元の順序のまま除く]
#   引数: [tags: 1画像分のタグtuple]
#   戻り値: [tuple[str, ...]: 服装タグ（重複なし、元の順序）]
#   補足: [同じ行に服の種類が無い色・素材は、どの服か分からないため残さない]
# }
def extract_outfit_tags(tags: tuple[str, ...]) -> tuple[str, ...]:
    has_garment = any(classify_caption_tag(tag) == "outfit" for tag in tags)
    kept: list[str] = []
    for tag in tags:
        kind = classify_caption_tag(tag)
        if kind == "outfit":
            keep = True
        elif kind == "unclassified" and has_garment:
            keep = modifier_slot(tag) is not None
        else:
            keep = False
        if keep and tag not in kept:
            kept.append(tag)
    return tuple(kept)


# {
#   責務: [order_outfit: 服装タグを色・柄・素材・服の種類の順に並べる]
#   処理: [1: 各タグのスロットを求める, 2: スロット順に並べ、同じスロットは元の順序を保つ]
#   引数: [tags: 服装タグtuple]
#   戻り値: [tuple[str, ...]: 並べ替えた服装タグ]
# }
def order_outfit(tags: tuple[str, ...]) -> tuple[str, ...]:
    # {
    #   責務: [rank: タグの並び順の値をスロット順から返す]
    #   処理: [修飾語のスロットを求め、未該当は服の種類として順位を返す]
    #   引数: [tag: 1つのタグ]
    #   戻り値: [int: 並び順（小さいほど前）]
    # }
    def rank(tag: str) -> int:
        slot = modifier_slot(tag) or "garment"
        return SLOT_ORDER[slot]

    return tuple(sorted(tags, key=rank))


# {
#   責務: [build_outfit_wildcard: タグ付け結果テキストから服装ワイルドカードのテキストを作る]
#   処理: [1: 1行ずつ服装タグを取り出す, 2: 服の種類が無い行は捨てる, 3: 色・柄・素材・種類の順に並べる, 4: 同じ服装の組み合わせ（順不同）は最初の1つだけ残す, 5: 1行1服装で連結する]
#   引数: [text: タグ付け結果のテキスト（1行1画像）]
#   戻り値: [str: 1行1服装のワイルドカードテキスト。該当が無ければ空文字]
#   補足: [人物・文脈などの服装以外のタグは出力に含めない]
# }
def build_outfit_wildcard(text: str) -> str:
    seen: set[frozenset[str]] = set()
    lines: list[str] = []
    for raw in text.splitlines():
        outfit = extract_outfit_tags(parse_tag_line(raw))
        if not any(classify_caption_tag(tag) == "outfit" for tag in outfit):
            continue
        outfit = order_outfit(outfit)
        key = frozenset(outfit)
        if key in seen:
            continue
        seen.add(key)
        lines.append(", ".join(outfit))
    return "".join(f"{line}\n" for line in lines)
