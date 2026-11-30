"""同じ人物（identityタグが一致するフレーム）の服装を部位ごとに集め、全身の服装1行にまとめる。Tkinter非依存。"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence

from scripts.backend.outfit_wildcard import (
    extract_outfit_tags,
    modifier_slot,
    normalize_modifier,
    order_outfit,
    parse_tag_line,
)
from src.comfyui_support_tools.applications.character_registry.api import classify_caption_tag

# 服の種類を身体の部位へ分ける。未登録の服は other にまとめ、部位が特定できなくても全身の組み立てに使う。
GARMENT_SLOTS = {
    "top": ("shirt", "t-shirt", "blouse", "sweater", "hoodie", "tank top", "dress shirt"),
    "bottom": ("skirt", "pants", "jeans", "shorts", "trousers"),
    "outer": ("jacket", "coat", "blazer", "vest"),
    "footwear": ("boots", "shoes", "heels", "sandals", "loafers"),
}


# {
#   責務: [garment_slot: 服の種類タグを身体の部位（top/bottom/outer/footwear/other）へ分ける]
#   処理: [1: 小文字・前後の空白を除いて照合する, 2: 部位の語彙に一致すればその部位を返す, 3: 一致しなければotherを返す]
#   引数: [tag: outfitに分類された服の種類のタグ]
#   戻り値: [str: 部位名]
#   補足: [語彙に無い服もotherとして全身の組み立てに使う。部位の語彙は分類表とは別に持つ]
# }
def garment_slot(tag: str) -> str:
    normalized = normalize_modifier(tag)
    for slot, words in GARMENT_SLOTS.items():
        for word in words:
            if re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", normalized):
                return slot
    return "other"


# {
#   責務: [group_frames_by_identity: 同じ人物（identityタグの組み合わせが同じ）のフレームをまとめる]
#   処理: [1: 各フレームのタグからidentityだけを集めて順不同の集合にする, 2: 同じ集合のフレームを同じ人物として時間順のまま集める]
#   引数: [frames: 1フレーム分のタグtupleの列（時間順）]
#   戻り値: [dict[frozenset[str], list[tuple[str, ...]]]: identityの集合から、そのフレームのタグ列への対応]
#   補足: [identityの一致だけで同一人物とみなす。顔や外見の埋め込みで区別する処理は別途差し込める]
# }
def group_frames_by_identity(
    frames: Sequence[tuple[str, ...]],
) -> dict[frozenset[str], list[tuple[str, ...]]]:
    groups: dict[frozenset[str], list[tuple[str, ...]]] = {}
    for tags in frames:
        identity = frozenset(tag for tag in tags if classify_caption_tag(tag) == "identity")
        if not identity:
            continue
        groups.setdefault(identity, []).append(tags)
    return groups


# {
#   責務: [is_stable: 出現回数が安定の基準を満たすかを判定する]
#   処理: [出現回数が最低回数以上で、かつ総フレーム数に対する割合が基準以上なら真を返す]
#   引数: [count: 出現したフレーム数, total: 人物のフレーム総数, min_count: 最低フレーム数, min_share: 最低割合]
#   戻り値: [bool: 安定していれば真]
#   補足: [タグ付けの揺れで1枚だけ出た服を捨てるための基準]
# }
def is_stable(count: int, total: int, min_count: int, min_share: float) -> bool:
    return count >= min_count and count / total >= min_share


# {
#   責務: [compose_person_outfit: 1人分のフレームから、部位ごとに安定した服を選んで全身の服装1行にまとめる]
#   処理: [1: 各フレームの服装タグを抽出する, 2: 服の種類ごとの出現数を数え、安定したものだけ残す, 3: 部位ごとに最も多い服の種類を選ぶ, 4: その服と同じフレームに出た安定した修飾語を付ける, 5: 色・柄・素材・種類の順に並べる]
#   引数: [frames: 1人分のタグtupleの列, min_count: 安定とみなす最低フレーム数, min_share: 安定とみなす最低割合]
#   戻り値: [tuple[str, ...] | None: 全身の服装タグ。服の種類が安定して見つからなければNone]
#   補足: [服装が途中で変わった場合は区別せず、最も多く出た組み合わせを使う。変化ごとの分割は今後の作業とする]
# }
def compose_person_outfit(
    frames: Sequence[tuple[str, ...]],
    min_count: int = 2,
    min_share: float = 0.25,
) -> tuple[str, ...] | None:
    outfits = [extract_outfit_tags(tags) for tags in frames]
    total = len(outfits)
    # フレームが最低数より少ない時（短い動画や1枚だけ）は、その枚数を最低数とする。
    # そうしないと1枚の動画から服装が一切作られない。
    min_count = min(min_count, total)
    counts: Counter[str] = Counter()
    for outfit in outfits:
        counts.update(set(outfit))
    stable = {tag for tag, count in counts.items() if is_stable(count, total, min_count, min_share)}
    # 出現順で並べ、同数の服は先に出た方を選ぶ（実行ごとに結果が変わらないようにする）
    first_seen: list[str] = []
    for outfit in outfits:
        for tag in outfit:
            if tag not in first_seen:
                first_seen.append(tag)
    garments = [
        tag for tag in first_seen if tag in stable and classify_caption_tag(tag) == "outfit"
    ]
    if not garments:
        return None

    chosen: list[str] = []
    for slot in ("top", "bottom", "outer", "footwear", "other"):
        candidates = [tag for tag in garments if garment_slot(tag) == slot]
        if not candidates:
            continue
        best = max(candidates, key=lambda tag: (counts[tag], -garments.index(tag)))
        chosen.append(best)
        # 服と同じフレームで、色・柄・素材の種類ごとに最も多く出た修飾語を1つだけ付ける。
        # 色が途中で変わった時に、どのフレームにも無い組み合わせを作らないため。
        with_garment = [set(outfit) for outfit in outfits if best in outfit]
        for kind in ("color", "pattern", "material"):
            # 服ごとに独立して選ぶ。既に出力に入った修飾語は後で重複除去するだけにする
            modifiers = [tag for tag in first_seen if tag in stable and modifier_slot(tag) == kind]
            scored = [
                (sum(tag in frame_tags for frame_tags in with_garment), tag) for tag in modifiers
            ]
            scored = [(count, tag) for count, tag in scored if count >= min_count]
            if scored:
                picked = max(scored, key=lambda item: (item[0], -first_seen.index(item[1])))[1]
                if picked not in chosen:
                    chosen.append(picked)
    return order_outfit(tuple(dict.fromkeys(chosen)))


# {
#   責務: [build_composed_wildcard: タグ付け結果テキストから、人物ごとの全身服装の服装ワイルドカードを作る]
#   処理: [1: 行ごとにタグを分けて時間順に集める, 2: identityで人物ごとにまとめる, 3: 人物ごとに全身の服装を組み立てる, 4: 組み立てられた服装を順序無視で重複除去して1行1服装にする]
#   引数: [text: タグ付け結果のテキスト（1行1フレーム）]
#   戻り値: [str: 1行1服装のワイルドカードテキスト。該当が無ければ空文字]
# }
def build_composed_wildcard(text: str) -> str:
    frames = [parse_tag_line(line) for line in text.splitlines() if line.strip()]
    seen: set[frozenset[str]] = set()
    lines: list[str] = []
    for person_frames in group_frames_by_identity(frames).values():
        outfit = compose_person_outfit(person_frames)
        if not outfit:
            continue
        key = frozenset(outfit)
        if key in seen:
            continue
        seen.add(key)
        lines.append(", ".join(outfit))
    return "".join(f"{line}\n" for line in lines)
