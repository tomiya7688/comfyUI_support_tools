"""Prompt文字列を内部表現（PromptNode の列）へ変換する純粋ロジック。

展開・乱数・ファイル読込を行わず、同じ文字列からは必ず同じ内部表現を返す。
構文の誤り（閉じていない { や対応しない }、空の選択肢）は位置付きの PromptSyntaxError で報告する。
閉じていない __ や閉じていない <lora: は、従来の文字列置換と同じく通常の文字として扱う。
"""

from __future__ import annotations

import re

from .nodes import (
    Choice,
    Literal,
    LoraTag,
    ParsedPrompt,
    PromptNode,
    PromptSyntaxError,
    WildcardReference,
)

# 文脈。どの文字で子ノード列を終えるか、どの記法を有効にするかを決める。
# 最上位は }、選択肢内は | と }、LoRAタグ内は > で列を終える。
# LoRAタグ内の選択肢は、LoRAの外側の文脈を引き継ぎ、ワイルドカードを無効のまま保つ。
CONTEXT_TOP = "top"
CONTEXT_CHOICE = "choice"
CONTEXT_LORA = "lora"
CONTEXT_LORA_CHOICE = "lora_choice"
# 選択肢として | と } で列を終える文脈
CHOICE_CONTEXTS = frozenset({CONTEXT_CHOICE, CONTEXT_LORA_CHOICE})
# ワイルドカード参照を無効にする文脈（LoRAタグ内と、その中の選択肢）
WILDCARD_DISABLED_CONTEXTS = frozenset({CONTEXT_LORA, CONTEXT_LORA_CHOICE})

# <lora: で始まるタグの開始（大文字小文字は区別しない）
LORA_TAG_START = re.compile(r"<lora:", re.IGNORECASE)
# ワイルドカード参照の区切り記号
WILDCARD_DELIMITER = "__"
# ワイルドカード名に含めてはならない文字。含む場合は参照にせず通常の文字として扱う。
WILDCARD_FORBIDDEN_CHARS = frozenset("{}|<>\n\r")


# {
#   責務: [_PromptParser: 1つのPrompt文字列を先頭から走査して内部表現へ変換する]
#   フィールド: [
#     text: 解析対象の文字列
#     pos: 次に読む文字の位置（0始まり）
#   ]
#   処理: [
#     1: 文脈ごとに子ノード列を読み、停止文字で列を終える
#     2: { を選択肢、__name__ をワイルドカード参照、<lora: をLoRAタグとして読む
#     3: 読めない記法は通常の文字として扱う
#   ]
#   エラー: [PromptSyntaxError: 閉じていない { や対応しない }、空の選択肢の場合]
# }
class _PromptParser:
    # {
    #   責務: [__init__: 解析対象の文字列を受け取り、読み位置を先頭に置く]
    #   処理: [1: 文字列を保持する, 2: 読み位置を0にする]
    #   引数: [text: 解析対象の文字列]
    #   戻り値: []
    # }
    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0

    # {
    #   責務: [parse: 文字列全体を解析して根ノード列を返す]
    #   処理: [1: 最上位の文脈で子ノード列を読む, 2: 根ノード列を ParsedPrompt にまとめる]
    #   引数: []
    #   戻り値: [ParsedPrompt: 解析結果]
    #   エラー: [PromptSyntaxError: 構文の誤りがある場合]
    # }
    def parse(self) -> ParsedPrompt:
        nodes, _ = self._parse_sequence(CONTEXT_TOP)
        return ParsedPrompt(tuple(nodes))

    # {
    #   責務: [_parse_sequence: 文脈の停止文字まで子ノード列を読む]
    #   処理: [
    #     1: 停止文字（文脈に応じた } | >）なら列を終える
    #     2: { は選択肢として読む（文脈を選択肢へ引き継ぐ）
    #     3: <lora: は LoRAタグとして試し、失敗すれば < を通常の文字にする
    #     4: __ はワイルドカード参照として試し、失敗すれば _ を通常の文字にする（LoRA内・LoRA内の選択肢では読まない）
    #     5: 残りの文字を通常の文字として溜める
    #   ]
    #   引数: [context: 文脈（CONTEXT_TOP / CONTEXT_CHOICE / CONTEXT_LORA / CONTEXT_LORA_CHOICE）。LoRA内の選択肢は CONTEXT_LORA_CHOICE で、| と } で終わりつつワイルドカードを読まない]
    #   戻り値: [tuple[list[PromptNode], str | None]: 子ノード列と、列を終えた停止文字（末尾なら None）]
    #   エラー: [PromptSyntaxError: 最上位で対応しない } を読んだ場合]
    # }
    def _parse_sequence(self, context: str) -> tuple[list[PromptNode], str | None]:
        nodes: list[PromptNode] = []
        # まだ Literal にしていない通常の文字
        pending: list[str] = []
        while self.pos < len(self.text):
            char = self.text[self.pos]
            # 閉じ記号。選択肢内なら列を終え、LoRAタグ内なら LoRA として失敗させ、最上位では誤りにする
            if char == "}":
                if context == CONTEXT_TOP:
                    raise PromptSyntaxError("対応する { がありません", self.text, self.pos)
                _flush_pending(nodes, pending)
                return nodes, "}"
            if char == "|" and context in CHOICE_CONTEXTS:
                _flush_pending(nodes, pending)
                return nodes, "|"
            if char == ">" and context == CONTEXT_LORA:
                _flush_pending(nodes, pending)
                return nodes, ">"
            if char == "{":
                _flush_pending(nodes, pending)
                nodes.append(self._parse_choice(context))
                continue
            if (
                char == "<"
                and context != CONTEXT_LORA
                and LORA_TAG_START.match(self.text, self.pos)
            ):
                lora_tag = self._try_parse_lora_tag()
                if lora_tag is not None:
                    _flush_pending(nodes, pending)
                    nodes.append(lora_tag)
                    continue
            if (
                char == "_"
                and context not in WILDCARD_DISABLED_CONTEXTS
                and self.text.startswith(WILDCARD_DELIMITER, self.pos)
            ):
                reference = self._try_parse_wildcard()
                if reference is not None:
                    _flush_pending(nodes, pending)
                    nodes.append(reference)
                    continue
            pending.append(char)
            self.pos += 1
        _flush_pending(nodes, pending)
        return nodes, None

    # {
    #   責務: [_parse_choice: { から対応する } までを選択肢の列として読む]
    #   処理: [
    #     1: 開き記号の位置を覚えて読み位置を進める
    #     2: 親の文脈がLoRA（内の選択肢を含む）なら LoRA内の選択肢、それ以外は通常の選択肢の文脈を決める
    #     3: | で区切られた各選択肢を決めた文脈で読む
    #     4: } で選択肢の列を終える
    #     5: 選択肢が1つで中身が空の場合は誤りにする
    #   ]
    #   引数: [context: 選択肢を囲む親の文脈。CONTEXT_LORA または CONTEXT_LORA_CHOICE なら、中の選択肢もワイルドカードを読まない]
    #   戻り値: [Choice: 選択肢の列]
    #   エラー: [PromptSyntaxError: 閉じ記号が無い、または選択肢が空の場合]
    # }
    def _parse_choice(self, context: str) -> Choice:
        start = self.pos
        # 開き記号 { を読み飛ばす
        self.pos += 1
        # LoRAの内側なら、選択肢もLoRA内の文脈として読みワイルドカードを無効に保つ
        option_context = (
            CONTEXT_LORA_CHOICE if context in WILDCARD_DISABLED_CONTEXTS else CONTEXT_CHOICE
        )
        options: list[tuple[PromptNode, ...]] = []
        while True:
            nodes, stop = self._parse_sequence(option_context)
            if stop is None:
                raise PromptSyntaxError("閉じ } がありません", self.text, start)
            # 区切りの | または閉じ記号 } を読み飛ばす
            self.pos += 1
            options.append(tuple(nodes))
            if stop == "}":
                break
        if options == [()]:
            raise PromptSyntaxError("選択肢が空です", self.text, start)
        return Choice(tuple(options))

    # {
    #   責務: [_try_parse_lora_tag: <lora: から対応する > までをLoRAタグとして試し読みする]
    #   処理: [
    #     1: 開始位置を覚えて < の次から LoRA 文脈で読む
    #     2: > で終われば読み位置を進めてタグを返す
    #     3: 終わらなければ読み位置を開始位置へ戻し、None を返す
    #   ]
    #   引数: []
    #   戻り値: [LoraTag | None: 読めた場合はタグ、読めない場合は None]
    # }
    def _try_parse_lora_tag(self) -> LoraTag | None:
        start = self.pos
        # 開き記号 < を読み飛ばす
        self.pos += 1
        nodes, stop = self._parse_sequence(CONTEXT_LORA)
        if stop == ">":
            # 閉じ記号 > を読み飛ばす
            self.pos += 1
            return LoraTag(tuple(nodes))
        # 閉じていない場合は < を通常の文字として扱うため、読み位置を戻す
        self.pos = start
        return None

    # {
    #   責務: [_try_parse_wildcard: __name__ 形式のワイルドカード参照を試し読みする]
    #   処理: [
    #     1: 次の __ までの名前を取り出す
    #     2: 名前が空、または禁止文字を含む場合は参照にしない
    #     3: 有効なら読み位置を閉じ記号の後へ進めて参照を返す
    #   ]
    #   引数: []
    #   戻り値: [WildcardReference | None: 参照として読めた場合は参照、読めない場合は None]
    # }
    def _try_parse_wildcard(self) -> WildcardReference | None:
        name_start = self.pos + len(WILDCARD_DELIMITER)
        name_end = self.text.find(WILDCARD_DELIMITER, name_start)
        if name_end == -1:
            return None
        name = self.text[name_start:name_end].strip()
        if not name or any(char in WILDCARD_FORBIDDEN_CHARS for char in name):
            return None
        self.pos = name_end + len(WILDCARD_DELIMITER)
        return WildcardReference(name)


# {
#   責務: [_flush_pending: 溜めた通常の文字を1つの Literal にして列へ追加する]
#   処理: [1: 溜めた文字が無ければ何もしない, 2: 文字を連結して Literal を追加し、溜めを空にする]
#   引数: [nodes: 追加先のノード列, pending: 溜めた通常の文字]
#   戻り値: []
# }
def _flush_pending(nodes: list[PromptNode], pending: list[str]) -> None:
    if not pending:
        return
    nodes.append(Literal("".join(pending)))
    pending.clear()


# {
#   責務: [parse_prompt: Prompt文字列を内部表現へ変換する]
#   処理: [1: 文字列型か確認する, 2: 文字列を先頭から解析して内部表現を返す]
#   引数: [text: 解析するPrompt文字列]
#   戻り値: [ParsedPrompt: 解析結果]
#   エラー: [ValueError: 文字列でない場合, PromptSyntaxError: 構文の誤りがある場合]
# }
def parse_prompt(text: str) -> ParsedPrompt:
    if not isinstance(text, str):
        raise ValueError("prompt は文字列で指定してください")
    return _PromptParser(text).parse()


# {
#   責務: [collect_wildcard_names: 解析結果に現れるワイルドカード名を出現順に重複なしで列挙する]
#   処理: [1: 選択肢とLoRAタグの中身を含めて再帰的に走査する, 2: 出現順の重複を除いて返す]
#   引数: [prompt: 解析済みのPrompt]
#   戻り値: [tuple[str, ...]: ワイルドカード名の一覧]
# }
def collect_wildcard_names(prompt: ParsedPrompt) -> tuple[str, ...]:
    names: list[str] = []
    _collect_from_nodes(prompt.nodes, names)
    return tuple(dict.fromkeys(names))


# {
#   責務: [_collect_from_nodes: ノード列からワイルドカード名を再帰的に集める]
#   処理: [1: 参照ならその名前を追加する, 2: 選択肢とLoRAタグの子ノードを同じ方法で走査する]
#   引数: [nodes: 走査するノード列, names: 集めた名前の追加先]
#   戻り値: []
# }
def _collect_from_nodes(nodes: tuple[PromptNode, ...], names: list[str]) -> None:
    for node in nodes:
        if isinstance(node, WildcardReference):
            names.append(node.name)
        elif isinstance(node, Choice):
            for option in node.options:
                _collect_from_nodes(option, names)
        elif isinstance(node, LoraTag):
            _collect_from_nodes(node.nodes, names)
