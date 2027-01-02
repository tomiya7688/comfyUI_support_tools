"""ワイルドカード定義を seed で決定的に解決する純粋関数群。

既存の wildcard 実装には依存せず、定義（候補と相対重み）と seed だけから
解決後の文字列と採用した選択の記録を返す。
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass


# {
#   責務: [WildcardEntry: ワイルドカード定義の1候補を表す]
#   処理: [本文と相対重みを保持する]
#   フィールド: [text: 候補の本文, weight: 相対重み（正の有限値）]
# }
@dataclass(frozen=True)
class WildcardEntry:
    text: str
    weight: float = 1.0


# {
#   責務: [WildcardDefinition: 名前付きのワイルドカード定義を表す]
#   処理: [名前と候補列を保持する]
#   フィールド: [name: ワイルドカード名, entries: 候補列]
# }
@dataclass(frozen=True)
class WildcardDefinition:
    name: str
    entries: tuple[WildcardEntry, ...]


# {
#   責務: [WildcardResolution: 解決結果と採用した選択の記録を表す]
#   処理: [解決後の文字列と選択の根拠を保持する]
#   フィールド: [name: ワイルドカード名, value: 解決後の文字列, entry_index: 採用した候補の位置, weight: 採用した候補の相対重み, seed: 解決に使ったseed]
# }
@dataclass(frozen=True)
class WildcardResolution:
    name: str
    value: str
    entry_index: int
    weight: float
    seed: int


# {
#   責務: [validate_wildcard_definition: 定義と候補の型・重みを検証する]
#   処理: [1: 名前の型と空を確認する, 2: 候補が空でないことを確認する, 3: 各候補の本文と重みを確認する]
#   引数: [definition: 検証対象のワイルドカード定義]
#   戻り値: [None: 検証に成功した場合]
#   エラー: [ValueError: 名前・候補・重みが不正な場合, TypeError: 型が不正な場合]
# }
def validate_wildcard_definition(definition: WildcardDefinition) -> None:
    """Raise when the definition cannot be resolved deterministically."""
    if not isinstance(definition.name, str) or not definition.name.strip():
        raise ValueError("ワイルドカード名が空、または文字列ではありません")
    if not definition.entries:
        raise ValueError(f"ワイルドカード {definition.name!r} に候補がありません")
    for index, entry in enumerate(definition.entries):
        if not isinstance(entry.text, str) or not entry.text.strip():
            raise ValueError(f"候補 {index} の本文が空、または文字列ではありません")
        if isinstance(entry.weight, bool) or not isinstance(entry.weight, (int, float)):
            raise TypeError(f"候補 {index} の重みは数値である必要があります")
        if not math.isfinite(entry.weight) or entry.weight < 0:
            raise ValueError(f"候補 {index} の重みは0以上の有限値である必要があります")
    if sum(entry.weight for entry in definition.entries) <= 0:
        raise ValueError(f"ワイルドカード {definition.name!r} に正の重みの候補がありません")


# {
#   責務: [resolve_wildcard_definition: seedに従って定義から1候補を決定的に選び解決する]
#   処理: [1: 定義を検証する, 2: seedから独立した乱数生成器を作る, 3: 相対重みに従って候補位置を選ぶ, 4: 採用した候補と選択記録を返す]
#   引数: [definition: ワイルドカード定義, seed: 同じ値なら同じ結果になる整数seed]
#   戻り値: [WildcardResolution: 解決後の文字列と採用した選択の記録]
#   副作用: [グローバルな乱数状態を変更しない]
#   エラー: [ValueError: 定義が不正な場合, TypeError: seedが整数でない場合]
# }
def resolve_wildcard_definition(definition: WildcardDefinition, seed: int) -> WildcardResolution:
    """Pick one entry with a local seeded RNG so the same seed gives the same result."""
    validate_wildcard_definition(definition)
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seedは整数である必要があります")
    # グローバル乱数に影響させないため、seedごとの専用生成器を使う
    rng = random.Random(seed)
    weights = [entry.weight for entry in definition.entries]
    entry_index = rng.choices(range(len(weights)), weights=weights, k=1)[0]
    chosen = definition.entries[entry_index]
    return WildcardResolution(
        name=definition.name,
        value=chosen.text,
        entry_index=entry_index,
        weight=chosen.weight,
        seed=seed,
    )
