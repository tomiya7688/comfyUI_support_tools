"""Processor契約: Processorの宣言（名前・版・入力型・出力型）と処理の呼出し形を定める。

Coreは具体的なProcessorを知らず、この契約だけを通して扱う。
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


# {
# 責務: [ ProcessorSpec: Processorの宣言（名前・版・入力型・出力型）を保持する ]
# フィールド: [ name: Processorの一意な名前, version: Processorの版, input_types: 受け付ける入力型の集合, output_types: 返しうる出力型の集合 ]
# 処理: [ 1: 名前と版が空でないことを検証する, 2: 入力型・出力型を集合へ変換する, 3: 入力型・出力型が1つ以上あり空でないことを検証する ]
# 補足: [ frozenのため登録後に宣言を書き換えられない ]
# }
@dataclass(frozen=True)
class ProcessorSpec:
    name: str
    version: str
    input_types: frozenset[str]
    output_types: frozenset[str]

    # {
    # 責務: [ __post_init__: 宣言の必須項目を検証し、型の集合を正規化する ]
    # 処理: [ 1: nameを検証する, 2: versionを検証する, 3: input_typesをfrozensetへ変換して検証する, 4: output_typesをfrozensetへ変換して検証する ]
    # 副作用: [ input_types・output_typesを正規化したfrozensetへ置き換える ]
    # エラー: [ ValueError: name・version・型が空、または型が文字列でない時 ]
    # 補足: [ 同じ宣言は同じ値になり、型の順序や重複に依存しない ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def __post_init__(self) -> None:
        _require_non_empty(self.name, "name")
        _require_non_empty(self.version, "version")
        object.__setattr__(self, "input_types", _normalize_types(self.input_types, "input_types"))
        object.__setattr__(
            self, "output_types", _normalize_types(self.output_types, "output_types")
        )


# {
# 責務: [ _require_non_empty: 文字列が空でないことを検証する ]
# 処理: [ 1: 文字列型かを確認する, 2: 前後の空白を除いた長さが1以上か確認する ]
# 引数: [ value: 検証する値, field_name: エラー文言に出す項目名 ]
# 戻り値: [ なし ]
# エラー: [ ValueError: 文字列でない、または空の時 ]
# }
def _require_non_empty(value: object, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"ProcessorSpec.{field_name} は空でない文字列にしてください: {value!r}")


# {
# 責務: [ _normalize_types: 型名の列を空でない文字列のfrozensetへ正規化する ]
# 処理: [ 1: 列をfrozensetへ変換する, 2: 空の集合を拒否する, 3: 各要素が空でない文字列か確認する ]
# 引数: [ types: 型名の列, field_name: エラー文言に出す項目名 ]
# 戻り値: [ normalized: 正規化された型名の集合 ]
# エラー: [ ValueError: 型名が0件、または空文字・非文字列を含む時 ]
# }
def _normalize_types(types: Iterable[str], field_name: str) -> frozenset[str]:
    normalized = frozenset(types)
    if not normalized:
        raise ValueError(f"ProcessorSpec.{field_name} は1つ以上の型が必要です")
    for type_name in normalized:
        _require_non_empty(type_name, field_name)
    return normalized


# {
# 責務: [ PostProcessor: 全Processorが満たす共通契約（宣言の公開と処理の呼出し形）を定める ]
# 処理: [ 1: specで宣言を公開する, 2: processで入力を受けて出力を返す ]
# 補足: [ 標準・ユーザー定義・外部実行のどれも、この形を満たせば同じAPIで扱える ]
# フィールド: [ なし ]
# }
@runtime_checkable
class PostProcessor(Protocol):
    # {
    # 責務: [ spec: Processorの宣言を返す ]
    # 処理: [ 1: 登録時に保持している宣言を返す ]
    # 戻り値: [ spec: 名前・版・入力型・出力型の宣言 ]
    # 引数: [ なし ]
    # }
    @property
    def spec(self) -> ProcessorSpec: ...

    # {
    # 責務: [ process: 入力値を受けて処理結果を返す ]
    # 処理: [ 1: 入力値に対して処理を行う, 2: 出力値を返す ]
    # 引数: [ payload: 宣言済みの入力型に従う入力値 ]
    # 戻り値: [ output: 処理結果（判定・スコア・画像などProcessorごとの値） ]
    # }
    def process(self, payload: Any) -> Any: ...
