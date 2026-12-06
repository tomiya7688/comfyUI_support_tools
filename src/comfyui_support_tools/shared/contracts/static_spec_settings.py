from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [StaticSpecSettings: 静的仕様書生成タブの設定値をGUI非依存で表す]
#   フィールド: [target: 解析対象のファイルまたはフォルダ, output: 出力Markdownのパス, recursive: サブフォルダも解析するか]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class StaticSpecSettings:
    target: str = ""
    output: str = ""
    recursive: bool = True

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [StaticSpecSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: StaticSpecSettings
    ) -> StaticSpecSettings:
        return cls(
            target=values.get("target", current.target),
            output=values.get("output", current.output),
            recursive=values.get("recursive", current.recursive),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {"target": self.target, "output": self.output, "recursive": self.recursive}
