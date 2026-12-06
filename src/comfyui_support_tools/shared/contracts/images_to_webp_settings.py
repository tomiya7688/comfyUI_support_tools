from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [ImagesToWebpSettings: 画像WEBP変換タブの設定値をGUI非依存で表す]
#   フィールド: [input_dir: 変換対象フォルダ, quality: 品質の文字列（1-100を想定）, lossless: ロスレス保存するか]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class ImagesToWebpSettings:
    input_dir: str = ""
    quality: str = "90"
    lossless: bool = False

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う, 3: qualityは文字列、losslessは真偽値へ変換する]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [ImagesToWebpSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: ImagesToWebpSettings
    ) -> ImagesToWebpSettings:
        return cls(
            input_dir=values.get("input_dir", current.input_dir),
            quality=str(values.get("quality", current.quality)),
            lossless=bool(values.get("lossless", current.lossless)),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {"input_dir": self.input_dir, "quality": self.quality, "lossless": self.lossless}
