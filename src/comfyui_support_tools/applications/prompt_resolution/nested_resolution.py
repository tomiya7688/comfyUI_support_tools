"""ワイルドカード定義の中のネスト参照を seed で決定的に展開する純粋関数群。

定義の候補本文に含まれる `__name__` 形式の参照を、参照先の定義から再帰的に解決する。
循環参照と深さ上限超過は例外で拒否する。既存の wildcard_resolution.py の関数だけに依存する。
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping

from .wildcard_resolution import WildcardDefinition, resolve_wildcard_definition

# 既定の最大ネスト深さ（ルートを1段目として数える）
DEFAULT_MAX_DEPTH = 8

# 参照記法 `__name__` を検出する正規表現（既存の wildcard 記法と同じ）
NESTED_REFERENCE_PATTERN = re.compile(r"__(.*?)__")


# {
#   責務: [WildcardReferenceError: 参照先が存在しない、または名前が不正な参照を表す]
#   処理: [ValueError を継承し、呼び出し側が参照エラーとして扱えるようにする]
#   フィールド: []
# }
class WildcardReferenceError(ValueError):
    pass


# {
#   責務: [WildcardCycleError: 循環参照を検出したことを表す]
#   処理: [ValueError を継承し、循環の経路を文字列として保持する]
#   フィールド: []
# }
class WildcardCycleError(ValueError):
    pass


# {
#   責務: [WildcardDepthError: ネストの深さ上限を超えたことを表す]
#   処理: [ValueError を継承し、呼び出し側が深さ超過として扱えるようにする]
#   フィールド: []
# }
class WildcardDepthError(ValueError):
    pass


# {
#   責務: [_derive_child_seed: 親seedと出現順から子参照用のseedを決定的に作る]
#   処理: [1: 親seedと出現順の文字列をsha256で混ぜる, 2: 先頭8バイトを非負整数として返す]
#   引数: [seed: 親の整数seed, ordinal: 同じ展開内での参照の出現順]
#   戻り値: [int: 子参照に使う非負整数seed]
# }
def _derive_child_seed(seed: int, ordinal: int) -> int:
    digest = hashlib.sha256(f"{seed}:{ordinal}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


# {
#   責務: [_expand_text: 本文中の参照を再帰的に展開する]
#   処理: [1: 本文内の参照を出現順に走査する, 2: 循環と深さを確認する, 3: 参照先を解決して子本文を再帰展開する, 4: 展開後の文字列を返す]
#   引数: [definitions: 名前から定義への対応, text: 展開対象の本文, seed: この本文を解決するseed, path: 現在展開中の名前の経路]
#   戻り値: [str: 参照をすべて展開した本文]
#   エラー: [WildcardReferenceError: 参照先が無い場合, WildcardCycleError: 循環参照の場合, WildcardDepthError: 深さ上限を超える場合]
# }
def _expand_text(
    definitions: Mapping[str, WildcardDefinition],
    text: str,
    seed: int,
    path: tuple[str, ...],
    max_depth: int,
) -> str:
    ordinal = 0

    # 参照ごとに子seedを割り当てて展開する（出現順で決まるので同じ入力は同じ結果）
    def replace(match: re.Match[str]) -> str:
        nonlocal ordinal
        name = match.group(1)
        child_seed = _derive_child_seed(seed, ordinal)
        ordinal += 1
        return _expand_reference(definitions, name, child_seed, path, max_depth)

    return NESTED_REFERENCE_PATTERN.sub(replace, text)


# {
#   責務: [_expand_reference: 1つの参照名を解決し、採用候補の本文を再帰展開する]
#   処理: [1: 名前の空と定義の有無を確認する, 2: 循環と深さを確認する, 3: 定義を seed で1候補に解決する, 4: 採用本文を次の深さで再帰展開する]
#   引数: [definitions: 名前から定義への対応, name: 参照名, seed: この参照を解決するseed, path: 現在展開中の名前の経路, max_depth: 最大ネスト深さ]
#   戻り値: [str: 参照を展開した本文]
#   エラー: [WildcardReferenceError: 名前が空または定義が無い場合, WildcardCycleError: 経路に同名が既にある場合, WildcardDepthError: 深さ上限を超える場合]
# }
def _expand_reference(
    definitions: Mapping[str, WildcardDefinition],
    name: str,
    seed: int,
    path: tuple[str, ...],
    max_depth: int,
) -> str:
    if not name.strip():
        raise WildcardReferenceError("空の名前のワイルドカード参照があります")
    if name not in definitions:
        raise WildcardReferenceError(f"参照先のワイルドカード {name!r} が見つかりません")
    if name in path:
        cycle = " -> ".join((*path, name))
        raise WildcardCycleError(f"ワイルドカードの循環参照です: {cycle}")
    if len(path) + 1 > max_depth:
        raise WildcardDepthError(
            f"ワイルドカードのネストが上限 {max_depth} を超えています: {name!r}"
        )
    resolution = resolve_wildcard_definition(definitions[name], seed)
    return _expand_text(definitions, resolution.value, seed, (*path, name), max_depth)


# {
#   責務: [expand_nested_wildcards: ルート定義から始めてネスト参照をすべて展開する]
#   処理: [1: 引数の型と深さ上限を確認する, 2: ルート定義を seed で解決する, 3: 採用本文の参照を再帰展開する, 4: 展開後の文字列を返す]
#   引数: [definitions: 名前から定義への対応, root_name: 展開の起点となるワイルドカード名, seed: 整数seed, max_depth: 最大ネスト深さ（ルートを1段目とする）]
#   戻り値: [str: 参照をすべて展開した文字列]
#   副作用: [definitions とグローバルな乱数状態を変更しない]
#   エラー: [TypeError: seedが整数でない場合, ValueError: max_depthが1未満、または参照や定義が不正な場合, WildcardReferenceError: 参照先が無い場合, WildcardCycleError: 循環参照の場合, WildcardDepthError: 深さ上限を超える場合]
# }
def expand_nested_wildcards(
    definitions: Mapping[str, WildcardDefinition],
    root_name: str,
    seed: int,
    max_depth: int = DEFAULT_MAX_DEPTH,
) -> str:
    """Expand `__name__` references recursively; reject cycles and over-deep nesting."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise TypeError("seedは整数である必要があります")
    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 1:
        raise ValueError("max_depthは1以上の整数である必要があります")
    if root_name not in definitions:
        raise WildcardReferenceError(f"起点のワイルドカード {root_name!r} が見つかりません")
    return _expand_reference(definitions, root_name, seed, (), max_depth)
