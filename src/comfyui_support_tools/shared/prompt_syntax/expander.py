"""解析済みPrompt（内部表現）を文字列へ展開する純粋ロジック。

展開順序は次のとおり（文字列の左から右へ1回で進める）。
1. 選択肢は、出現位置の順に choose_index で1つを選び、選んだ中身だけを展開する（外側を先に決める）。
2. ワイルドカード参照は、resolve_wildcard で得た文字列を解析し、参照位置へその場で展開する（入れ子は深さ上限まで）。
3. LoRAタグは山括弧で囲んだまま、内部の選択肢だけを展開する。内部のワイルドカードは展開しない。
乱数は choose_index に閉じ込めるため、同じ引数と同じ選択列からは必ず同じ結果になる。
"""

from __future__ import annotations

import random
from collections.abc import Callable

from .nodes import Choice, Literal, LoraTag, ParsedPrompt, PromptNode, WildcardReference
from .parser import parse_prompt

# ワイルドカードの入れ子の上限。これを超える参照は無限再帰の疑いとして拒否する。
MAX_WILDCARD_DEPTH = 50


# {
#   責務: [expand_parsed_prompt: 解析済みPromptを選択とワイルドカード解決に従って文字列へ展開する]
#   処理: [1: 根ノード列を先頭から展開する, 2: 展開結果を1つの文字列にする]
#   引数: [
#     prompt: 解析済みのPrompt
#     resolve_wildcard: ワイルドカード名から本文を返す関数
#     choose_index: 選択肢の個数を受け取り、0以上その個数未満の番号を返す関数
#   ]
#   戻り値: [str: 展開済みのPrompt]
#   エラー: [ValueError: 入れ子が上限を超える、または choose_index が範囲外の値を返した場合]
# }
def expand_parsed_prompt(
    prompt: ParsedPrompt,
    resolve_wildcard: Callable[[str], str],
    choose_index: Callable[[int], int] = random.randrange,
) -> str:
    return _expand_nodes(prompt.nodes, resolve_wildcard, choose_index, 0)


# {
#   責務: [expand_prompt_text: Prompt文字列を解析してから展開する]
#   処理: [1: parse_promptで内部表現へ変換する, 2: expand_parsed_promptで展開する]
#   引数: [
#     text: 展開するPrompt文字列
#     resolve_wildcard: ワイルドカード名から本文を返す関数
#     choose_index: 選択肢の個数を受け取り、番号を返す関数
#   ]
#   戻り値: [str: 展開済みのPrompt]
#   エラー: [PromptSyntaxError: 構文の誤りがある場合, ValueError: 入れ子超過または範囲外の選択の場合]
# }
def expand_prompt_text(
    text: str,
    resolve_wildcard: Callable[[str], str],
    choose_index: Callable[[int], int] = random.randrange,
) -> str:
    return expand_parsed_prompt(parse_prompt(text), resolve_wildcard, choose_index)


# {
#   責務: [_expand_nodes: ノード列を先頭から順に文字列へ変換して連結する]
#   処理: [
#     1: 通常の文字はそのまま出力する
#     2: 選択肢は選択番号に従って1つの中身を展開する
#     3: ワイルドカード参照は本文を解析して深さを1つ上げて展開する
#     4: LoRAタグは山括弧で囲んで内部を展開する
#   ]
#   引数: [
#     nodes: 展開するノード列
#     resolve_wildcard: ワイルドカード名から本文を返す関数
#     choose_index: 選択肢の番号を決める関数
#     depth: 現在のワイルドカードの入れ子の深さ
#   ]
#   戻り値: [str: 展開結果]
#   エラー: [ValueError: 入れ子が上限を超える、または選択番号が範囲外の場合]
# }
def _expand_nodes(
    nodes: tuple[PromptNode, ...],
    resolve_wildcard: Callable[[str], str],
    choose_index: Callable[[int], int],
    depth: int,
) -> str:
    parts: list[str] = []
    for node in nodes:
        if isinstance(node, Literal):
            parts.append(node.text)
        elif isinstance(node, Choice):
            index = _checked_choice(choose_index, len(node.options))
            parts.append(_expand_nodes(node.options[index], resolve_wildcard, choose_index, depth))
        elif isinstance(node, WildcardReference):
            if depth >= MAX_WILDCARD_DEPTH:
                raise ValueError(f"ワイルドカードの入れ子が上限 {MAX_WILDCARD_DEPTH} を超えました")
            resolved = resolve_wildcard(node.name)
            if not isinstance(resolved, str):
                raise ValueError(f"ワイルドカード {node.name!r} の本文は文字列で返してください")
            # 解決した本文にも構文があるため、同じ解析と展開を深さを1つ上げて行う
            parts.append(
                _expand_nodes(
                    parse_prompt(resolved).nodes,
                    resolve_wildcard,
                    choose_index,
                    depth + 1,
                )
            )
        elif isinstance(node, LoraTag):
            parts.append(
                "<" + _expand_nodes(node.nodes, resolve_wildcard, choose_index, depth) + ">"
            )
    return "".join(parts)


# {
#   責務: [_checked_choice: 選択関数の返した番号が有効な範囲にあるか確認する]
#   処理: [1: 選択関数を呼んで番号を得る, 2: 整数で0以上個数未満か確認する]
#   引数: [choose_index: 選択肢の番号を決める関数, count: 選択肢の個数]
#   戻り値: [int: 有効な選択番号]
#   エラー: [ValueError: 番号が整数でない、または範囲外の場合]
# }
def _checked_choice(choose_index: Callable[[int], int], count: int) -> int:
    index = choose_index(count)
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < count:
        raise ValueError(f"選択番号が範囲外です: {index!r}（選択肢 {count} 個）")
    return index
