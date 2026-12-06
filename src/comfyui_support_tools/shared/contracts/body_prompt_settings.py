from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [BodyPromptSettings: 身体プロンプト生成タブの入力値をGUI非依存で表す]
#   フィールド: [height: 身長(cm)の入力文字列, weight: 体重(kg)の入力文字列, bust: バスト(cm)の入力文字列, waist: ウエスト(cm)の入力文字列, hips: ヒップ(cm)の入力文字列, cup: カップの入力文字列, age: 年齢の入力文字列]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class BodyPromptSettings:
    height: str = ""
    weight: str = ""
    bust: str = ""
    waist: str = ""
    hips: str = ""
    cup: str = ""
    age: str = ""

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う, 3: 値を文字列へ変換する]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [BodyPromptSettings: 復元した設定値]
    #   補足: [従来の読込処理と同じくstr()で文字列化する]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: BodyPromptSettings
    ) -> BodyPromptSettings:
        return cls(
            height=str(values.get("height", current.height)),
            weight=str(values.get("weight", current.weight)),
            bust=str(values.get("bust", current.bust)),
            waist=str(values.get("waist", current.waist)),
            hips=str(values.get("hips", current.hips)),
            cup=str(values.get("cup", current.cup)),
            age=str(values.get("age", current.age)),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "height": self.height,
            "weight": self.weight,
            "bust": self.bust,
            "waist": self.waist,
            "hips": self.hips,
            "cup": self.cup,
            "age": self.age,
        }
