from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [TextMergerSettings: タグテキスト結合タブの設定値をGUI非依存で表す]
#   フィールド: [folder: 結合元フォルダ, output: 出力ファイルのパス, deduplicate: 重複タグを追加しないか]
#   処理: [プリセットのキーとの相互変換を行う]
# }
@dataclass(frozen=True)
class TextMergerSettings:
    folder: str = ""
    output: str = ""
    deduplicate: bool = True

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: folderとoutputは欠けた時に現在値を使う, 2: deduplicateは欠けた時に既存どおりTrueとする]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [TextMergerSettings: 復元した設定値]
    #   補足: [旧実装のdeduplicate既定値Trueを維持する]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: TextMergerSettings
    ) -> TextMergerSettings:
        return cls(
            folder=values.get("folder", current.folder),
            output=values.get("output", current.output),
            deduplicate=values.get("deduplicate", True),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {"folder": self.folder, "output": self.output, "deduplicate": self.deduplicate}
