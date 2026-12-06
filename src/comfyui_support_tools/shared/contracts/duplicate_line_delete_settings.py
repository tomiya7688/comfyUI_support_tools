from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [DuplicateLineDeleteSettings: 重複行削除タブの設定値をGUI非依存で表す]
#   フィールド: [target_file: 対象txtのパス]
#   処理: [プリセットのキーとの相互変換を行う]
# }
@dataclass(frozen=True)
class DuplicateLineDeleteSettings:
    target_file: str = ""

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [target_fileが欠けた時は現在値を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [DuplicateLineDeleteSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: DuplicateLineDeleteSettings
    ) -> DuplicateLineDeleteSettings:
        return cls(target_file=values.get("target_file", current.target_file))

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {"target_file": self.target_file}
