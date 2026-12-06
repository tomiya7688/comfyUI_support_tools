from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [ZipperSettings: 7-Zip圧縮タブの設定値をGUI非依存で表す]
#   フィールド: [input_dir: 入力フォルダ, output_dir: 出力フォルダ, seven_zip: 7-Zip実行ファイルのパス, split_size: 分割サイズ, max_cpu_percent: 使用CPUの上限パーセント, priority_mode: 優先度(idle, below_normal または normal)]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class ZipperSettings:
    input_dir: str = ""
    output_dir: str = ""
    seven_zip: str = ""
    split_size: str = "3G"
    max_cpu_percent: int = 10
    priority_mode: str = "below_normal"

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [ZipperSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(cls, values: Mapping[str, object], current: ZipperSettings) -> ZipperSettings:
        return cls(
            input_dir=values.get("input_dir", current.input_dir),
            output_dir=values.get("output_dir", current.output_dir),
            seven_zip=values.get("seven_zip", current.seven_zip),
            split_size=values.get("split_size", current.split_size),
            max_cpu_percent=values.get("max_cpu_percent", current.max_cpu_percent),
            priority_mode=values.get("priority_mode", current.priority_mode),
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
            "seven_zip": self.seven_zip,
            "split_size": self.split_size,
            "max_cpu_percent": self.max_cpu_percent,
            "priority_mode": self.priority_mode,
        }
