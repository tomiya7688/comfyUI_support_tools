from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [TagReplacerSettings: タグ置換タブの設定値をGUI非依存で表す]
#   フィールド: [input_dir: 入力タグフォルダ, output_dir: 出力先フォルダ, recursive: サブフォルダも処理するか, overwrite: 元TXTを上書きするか, rules: 置換規則のdictの列]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う（規則は欠けた場合に空の列とする）]
# }
@dataclass(frozen=True)
class TagReplacerSettings:
    input_dir: str = ""
    output_dir: str = ""
    recursive: bool = True
    overwrite: bool = False
    rules: tuple[Mapping[str, str], ...] = ()

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う, 3: 規則は欠けた場合に空の列とする]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [TagReplacerSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: TagReplacerSettings
    ) -> TagReplacerSettings:
        return cls(
            input_dir=values.get("input_dir", current.input_dir),
            output_dir=values.get("output_dir", current.output_dir),
            recursive=values.get("recursive", current.recursive),
            overwrite=values.get("overwrite", current.overwrite),
            rules=tuple(values.get("rules", ())),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作り、規則はdictの列に戻す]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "input_dir": self.input_dir,
            "output_dir": self.output_dir,
            "recursive": self.recursive,
            "overwrite": self.overwrite,
            "rules": [dict(rule) for rule in self.rules],
        }
