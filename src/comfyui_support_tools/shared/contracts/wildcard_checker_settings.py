from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [WildcardCheckerSettings: ワイルドカード検査タブの設定値をGUI非依存で表す]
#   フィールド: [root_dir: wildcardルートフォルダ, auto_fix: 確認できた表記ゆれを自動修正するか]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class WildcardCheckerSettings:
    root_dir: str = ""
    auto_fix: bool = False

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う, 3: auto_fixは真偽値へ変換する]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [WildcardCheckerSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: WildcardCheckerSettings
    ) -> WildcardCheckerSettings:
        return cls(
            root_dir=values.get("root_dir", current.root_dir),
            auto_fix=bool(values.get("auto_fix", current.auto_fix)),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {"root_dir": self.root_dir, "auto_fix": self.auto_fix}
