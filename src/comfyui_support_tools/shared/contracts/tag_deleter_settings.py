from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [TagDeleterSettings: タグ削除タブの設定値をGUI非依存で表す]
#   フィールド: [delete_tag_path: 削除タグ一覧ファイル, prompt_target_path: 処理対象のtxtファイルまたはフォルダ]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class TagDeleterSettings:
    delete_tag_path: str = ""
    prompt_target_path: str = ""

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [TagDeleterSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: TagDeleterSettings
    ) -> TagDeleterSettings:
        return cls(
            delete_tag_path=values.get("delete_tag_path", current.delete_tag_path),
            prompt_target_path=values.get("prompt_target_path", current.prompt_target_path),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "delete_tag_path": self.delete_tag_path,
            "prompt_target_path": self.prompt_target_path,
        }
