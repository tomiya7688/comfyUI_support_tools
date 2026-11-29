from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [FfmpegRepairSettings: ffmpeg修復タブの設定値をGUI非依存で表す]
#   フィールド: [input_file: 入力動画ファイル, output_file: 出力ファイル, mode: 修復モード, cpu_cores: 使用CPU論理数の文字列]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class FfmpegRepairSettings:
    input_file: str = ""
    output_file: str = ""
    mode: str = "auto"
    cpu_cores: str = ""

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [FfmpegRepairSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: FfmpegRepairSettings
    ) -> FfmpegRepairSettings:
        return cls(
            input_file=values.get("input_file", current.input_file),
            output_file=values.get("output_file", current.output_file),
            mode=values.get("mode", current.mode),
            cpu_cores=values.get("cpu_cores", current.cpu_cores),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "input_file": self.input_file,
            "output_file": self.output_file,
            "mode": self.mode,
            "cpu_cores": self.cpu_cores,
        }
