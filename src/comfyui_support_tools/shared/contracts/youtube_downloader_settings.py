from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


# {
#   責務: [YouTubeDownloaderSettings: YouTubeダウンロードタブの設定値をGUI非依存で表す]
#   フィールド: [url_file: URLリストのパス, output_dir: 出力先フォルダ, max_height: 最大縦解像度の文字列（空欄は制限なし）, cpu_cores: 使用CPU論理数の文字列（空欄は制限なし）, remove_downloaded: 処理済みURLを削除するか]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
# }
@dataclass(frozen=True)
class YouTubeDownloaderSettings:
    url_file: str = ""
    output_dir: str = ""
    max_height: str = ""
    cpu_cores: str = ""
    remove_downloaded: bool = False

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [YouTubeDownloaderSettings: 復元した設定値]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: YouTubeDownloaderSettings
    ) -> YouTubeDownloaderSettings:
        return cls(
            url_file=values.get("url_file", current.url_file),
            output_dir=values.get("output_dir", current.output_dir),
            max_height=values.get("max_height", current.max_height),
            cpu_cores=values.get("cpu_cores", current.cpu_cores),
            remove_downloaded=values.get("remove_downloaded", current.remove_downloaded),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作る]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "url_file": self.url_file,
            "output_dir": self.output_dir,
            "max_height": self.max_height,
            "cpu_cores": self.cpu_cores,
            "remove_downloaded": self.remove_downloaded,
        }
