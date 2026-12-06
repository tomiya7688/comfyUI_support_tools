from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [TagSplitterSettings: タグ分割タブの設定値をGUI非依存で表す]
#   フィールド: [input_dir: 入力タグフォルダ, output_dir: 出力先フォルダ, recursive: サブフォルダも処理するか]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class TagSplitterSettings:
    input_dir: str = ""
    output_dir: str = ""
    recursive: bool = True

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [TagSplitterSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: TagSplitterSettings
    ) -> TagSplitterSettings:
        return cls(
            input_dir=values.get("input_dir", current.input_dir),
            output_dir=values.get("output_dir", current.output_dir),
            recursive=values.get("recursive", current.recursive),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "input_dir": self.input_dir,
            "output_dir": self.output_dir,
            "recursive": self.recursive,
        }
