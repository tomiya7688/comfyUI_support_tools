from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [ScreenshotFromMovieSettings: 動画からスクリーンショットタブの設定値をGUI非依存で表す]
#   フィールド: [input_dir: 入力動画フォルダ, output_dir: 出力先フォルダ, frames: 動画ごとの抽出枚数の文字列, image_format: 画像形式, max_workers: 同時実行数の文字列, cpu_cores: 使用CPU論理数の文字列, low_priority: ffmpegを低優先度で動かすか]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う（frames/max_workers/cpu_coresは文字列、low_priorityは真偽値に変換する）]
# }
@dataclass(frozen=True)
class ScreenshotFromMovieSettings:
    input_dir: str = ""
    output_dir: str = ""
    frames: str = "100"
    image_format: str = "jpg"
    max_workers: str = "1"
    cpu_cores: str = "1"
    low_priority: bool = True

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う, 3: 数値系は文字列、低優先度は真偽値へ変換する]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [ScreenshotFromMovieSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: ScreenshotFromMovieSettings
    ) -> ScreenshotFromMovieSettings:
        return cls(
            input_dir=values.get("input_dir", current.input_dir),
            output_dir=values.get("output_dir", current.output_dir),
            frames=str(values.get("frames", current.frames)),
            image_format=values.get("image_format", current.image_format),
            max_workers=str(values.get("max_workers", current.max_workers)),
            cpu_cores=str(values.get("cpu_cores", current.cpu_cores)),
            low_priority=bool(values.get("low_priority", current.low_priority)),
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
            "frames": self.frames,
            "image_format": self.image_format,
            "max_workers": self.max_workers,
            "cpu_cores": self.cpu_cores,
            "low_priority": self.low_priority,
        }
