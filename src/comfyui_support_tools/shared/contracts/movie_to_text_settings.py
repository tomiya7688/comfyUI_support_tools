from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [MovieToTextSettings: 動画からテキストへのタブの設定値をGUI非依存で表す]
#   フィールド: [input_file: 入力動画, output_file: 出力TXT, api_url: PixAI APIのURL, model: タガーモデル名, frame_count: 抽出フレーム数, threshold: タグ採用の閾値, minimum_coverage: タグの出現率の下限, output_mode: 出力形式(common または wildcard_frames)]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class MovieToTextSettings:
    input_file: str = ""
    output_file: str = ""
    api_url: str = ""
    model: str = ""
    frame_count: int = 12
    threshold: float = 0.35
    minimum_coverage: float = 0.5
    output_mode: str = "common"

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う, 3: output_modeだけは従来どおり欠けた時に"common"を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [MovieToTextSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: MovieToTextSettings
    ) -> MovieToTextSettings:
        return cls(
            input_file=values.get("input_file", current.input_file),
            output_file=values.get("output_file", current.output_file),
            api_url=values.get("api_url", current.api_url),
            model=values.get("model", current.model),
            frame_count=values.get("frame_count", current.frame_count),
            threshold=values.get("threshold", current.threshold),
            minimum_coverage=values.get("minimum_coverage", current.minimum_coverage),
            output_mode=values.get("output_mode", "common"),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名と順序のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "input_file": self.input_file,
            "output_file": self.output_file,
            "api_url": self.api_url,
            "model": self.model,
            "frame_count": self.frame_count,
            "threshold": self.threshold,
            "minimum_coverage": self.minimum_coverage,
            "output_mode": self.output_mode,
        }
