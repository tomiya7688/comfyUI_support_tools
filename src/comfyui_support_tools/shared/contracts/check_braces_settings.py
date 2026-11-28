from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [CheckBracesSettings: 波括弧チェックタブの設定値をGUI非依存で表す]
#   フィールド: [input_dir: 検査対象txtを置くフォルダ]
#   処理: [プリセットのキーとの相互変換を行う]
# }
@dataclass(frozen=True)
class CheckBracesSettings:
    input_dir: str = ""

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [input_dirが欠けた時は現在値を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [CheckBracesSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: CheckBracesSettings
    ) -> CheckBracesSettings:
        return cls(input_dir=values.get("input_dir", current.input_dir))

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {"input_dir": self.input_dir}
