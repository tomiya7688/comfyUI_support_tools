from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [DuplicateLineDeleteSettings: 重複行削除タブの設定値をGUI非依存で表す]
#   フィールド: [target_file: 対象txtのパス, ignore_case: 大小文字を同一視するか, ignore_spaces: 空白の差を同一視するか]
#   処理: [プリセットのキーとの相互変換を行う]
#   補足: [同一視の指定は既定で無効とし、従来の完全一致に近い挙動を保つ]
# }
@dataclass(frozen=True)
class DuplicateLineDeleteSettings:
    target_file: str = ""
    ignore_case: bool = False
    ignore_spaces: bool = False

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [target_fileと同一視の指定が欠けた時は現在値を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [DuplicateLineDeleteSettings: 復元した設定値]
    #   補足: [同一視の指定を持たない旧プリセットでは現在値を維持する]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: DuplicateLineDeleteSettings
    ) -> DuplicateLineDeleteSettings:
        return cls(
            target_file=values.get("target_file", current.target_file),
            ignore_case=values.get("ignore_case", current.ignore_case),
            ignore_spaces=values.get("ignore_spaces", current.ignore_spaces),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作り、同一視の指定を追加する]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "target_file": self.target_file,
            "ignore_case": self.ignore_case,
            "ignore_spaces": self.ignore_spaces,
        }
