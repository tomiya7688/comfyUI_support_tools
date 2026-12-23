from __future__ import annotations

from dataclasses import dataclass

# 採用項目の由来として使う接頭辞（variant:<variant_id>）
VARIANT_SOURCE_PREFIX = "variant:"
# マスコット本体（profile）由来を表す由来値
PROFILE_SOURCE = "profile"


# {
#   責務: [AdoptedItem: プロンプトへ採用した1項目の項目名・値・由来を不変に保持する]
#   フィールド: [field: 項目名（例 kind, palette, material, accessory:<name>）, value: 採用した値の文字列, source: 由来（profile または variant:<id>）]
#   処理: [項目名と値の非空、由来の形式を検証する]
# }
@dataclass(frozen=True)
class AdoptedItem:
    field: str
    value: str
    source: str

    # {
    #   責務: [__post_init__: 採用項目の文字列と由来の形式を検証する]
    #   処理: [fieldとvalueの非空、sourceがprofileまたはvariant:<id>であることを確認する]
    #   引数: [self: 採用項目]
    #   戻り値: []
    #   エラー: [ValueError: 採用項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.field, str) or not self.field.strip():
            raise ValueError("採用項目の項目名を指定してください")
        if not isinstance(self.value, str) or not self.value.strip():
            raise ValueError("採用項目の値を指定してください")
        if not isinstance(self.source, str) or not (
            self.source == PROFILE_SOURCE
            or (
                self.source.startswith(VARIANT_SOURCE_PREFIX)
                and len(self.source) > len(VARIANT_SOURCE_PREFIX)
            )
        ):
            raise ValueError("sourceはprofileまたはvariant:<id>で指定してください")


# {
#   責務: [MascotPromptResult: プロンプト展開の結果（本文・ネガティブ・採用項目の一覧）を不変に保持する]
#   フィールド: [prompt: 展開したプロンプト文字列, negative_prompt: 避けたい要素の文字列, adopted: 採用項目の一覧（採用順）]
#   処理: [各フィールドの型を検証する]
# }
@dataclass(frozen=True)
class MascotPromptResult:
    prompt: str
    negative_prompt: str
    adopted: tuple[AdoptedItem, ...]

    # {
    #   責務: [__post_init__: 展開結果の型を検証する]
    #   処理: [promptとnegative_promptが文字列、adoptedがAdoptedItemのtupleであることを確認する]
    #   引数: [self: 展開結果]
    #   戻り値: []
    #   エラー: [ValueError: 展開結果の型が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.prompt, str) or not isinstance(self.negative_prompt, str):
            raise ValueError("promptとnegative_promptは文字列で指定してください")
        if not isinstance(self.adopted, tuple) or any(
            not isinstance(item, AdoptedItem) for item in self.adopted
        ):
            raise ValueError("adoptedはAdoptedItemのtupleで指定してください")
