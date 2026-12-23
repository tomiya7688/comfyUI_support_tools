"""Prompt構文の内部表現（ノード）と構文エラーを定義する。

ノードは不変（frozen）で、解析結果を展開・検証・Brace/Wildcard Check で共通に使えるようにする。
外部依存は持たない。
"""

from __future__ import annotations

from dataclasses import dataclass


# {
#   責務: [PromptSyntaxError: Prompt構文の誤りを、位置付きの検証エラーとして表現する]
#   フィールド: [
#     position: 誤りのある文字位置（0始まり）
#     line: 誤りのある行（1始まり）
#     column: 誤りのある列（1始まり）
#   ]
#   処理: [
#     1: 文字位置から行と列を求める
#     2: 位置・行・列を含むメッセージを組み立てて親クラスへ渡す
#   ]
#   補足: [ValueErrorを継承し、既存の入力検証と同じ例外種別で扱える]
# }
class PromptSyntaxError(ValueError):
    # {
    #   責務: [__init__: 誤りの説明と文字位置から行・列付きのエラーを作る]
    #   処理: [
    #     1: 改行数から行番号を求める
    #     2: 直前の改行からの距離から列番号を求める
    #     3: 位置・行・列を保持し、位置付きメッセージを親へ渡す
    #   ]
    #   引数: [
    #     message: 誤りの説明
    #     text: 解析対象の文字列
    #     position: 誤りのある文字位置（0始まり）
    #   ]
    #   戻り値: []
    # }
    def __init__(self, message: str, text: str, position: int) -> None:
        # 誤り位置より前にある改行の数に1を足して行番号にする
        line = text.count("\n", 0, position) + 1
        # 直前の改行の次の文字からの距離を列番号にする（改行が無ければ先頭から数える）
        column = position - (text.rfind("\n", 0, position) + 1) + 1
        self.position = position
        self.line = line
        self.column = column
        super().__init__(f"{message}（{line}行{column}列）")


# {
#   責務: [Literal: 展開せずそのまま出力する文字列を表す]
#   フィールド: [text: 出力する文字列]
# }
@dataclass(frozen=True)
class Literal:
    text: str


# {
#   責務: [Choice: {a|b} 形式の選択肢群を表す。展開時に1つを選ぶ]
#   フィールド: [options: 選択肢の並び。各選択肢は子ノードの列で、空の選択肢も許す]
# }
@dataclass(frozen=True)
class Choice:
    options: tuple[tuple[PromptNode, ...], ...]


# {
#   責務: [WildcardReference: __name__ 形式のワイルドカード参照を表す]
#   フィールド: [name: 参照するワイルドカード名（前後の空白を除いた値）]
# }
@dataclass(frozen=True)
class WildcardReference:
    name: str


# {
#   責務: [LoraTag: <lora:...> 形式のLoRAタグを表す。内部の選択肢は展開するが、ワイルドカードは展開しない]
#   フィールド: [nodes: 山括弧の内側（lora: で始まる）の子ノード列]
# }
@dataclass(frozen=True)
class LoraTag:
    nodes: tuple[PromptNode, ...]


# 解析結果に現れるノードの型。
PromptNode = Literal | Choice | WildcardReference | LoraTag


# {
#   責務: [ParsedPrompt: 1つのPrompt文字列を解析した結果の根ノード列を保持する]
#   フィールド: [nodes: 文字列の先頭から順に並んだノード列]
# }
@dataclass(frozen=True)
class ParsedPrompt:
    nodes: tuple[PromptNode, ...]
