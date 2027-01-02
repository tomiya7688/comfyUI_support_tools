from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

INPUT_MODE_FILE = "file"
INPUT_MODE_DIRECT = "direct"
INPUT_MODES = (INPUT_MODE_FILE, INPUT_MODE_DIRECT)


# {
#   責務: [YouTubeDownloaderSettings: YouTubeダウンロードタブの設定値をGUI非依存で表す]
#   フィールド: [input_mode: 入力方式（fileはURLリストファイル、directは直接入力）, url_file: URLリストのパス, direct_urls: 直接入力されたURL本文, output_dir: 出力先フォルダ, max_height: 最大縦解像度の文字列（空欄は制限なし）, cpu_cores: 使用CPU論理数の文字列（空欄は制限なし）, remove_downloaded: 処理済みURLを削除するか]
#   処理: [プリセットのキーとの相互変換を行い、欠けた項目は現在値で補う]
#   補足: [direct_urlsは実行のたびに渡す一時的な値で、プリセットには保存しない]
# }
@dataclass(frozen=True)
class YouTubeDownloaderSettings:
    input_mode: str = INPUT_MODE_FILE
    url_file: str = ""
    direct_urls: str = ""
    output_dir: str = ""
    max_height: str = ""
    cpu_cores: str = ""
    remove_downloaded: bool = False

    # {
    #   責務: [from_preset: 保存済みプリセットから設定値を作る]
    #   処理: [1: 各キーを読む, 2: 欠けたキーは引数currentの値を使う, 3: 入力方式が既知の値でなければ現在値を保つ, 4: 直接入力のURL本文は常に現在値を保つ]
    #   引数: [values: プリセットのdict, current: 現在の設定値]
    #   戻り値: [YouTubeDownloaderSettings: 復元した設定値]
    #   補足: [入力方式を持たない旧プリセットでは、現在の入力方式をそのまま維持する]
    # }
    @classmethod
    def from_preset(
        cls, values: Mapping[str, object], current: YouTubeDownloaderSettings
    ) -> YouTubeDownloaderSettings:
        mode = values.get("input_mode", current.input_mode)
        if not isinstance(mode, str) or mode not in INPUT_MODES:
            mode = current.input_mode
        return cls(
            input_mode=mode,
            url_file=values.get("url_file", current.url_file),
            direct_urls=current.direct_urls,
            output_dir=values.get("output_dir", current.output_dir),
            max_height=values.get("max_height", current.max_height),
            cpu_cores=values.get("cpu_cores", current.cpu_cores),
            remove_downloaded=values.get("remove_downloaded", current.remove_downloaded),
        )

    # {
    #   責務: [to_preset: 設定値を保存用のプリセットdictへ変換する]
    #   処理: [既存のプリセットキー名のまま辞書を作り、入力方式を追加する]
    #   引数: [self: 設定値]
    #   戻り値: [dict: 保存用のプリセット]
    #   補足: [直接入力のURL本文は保存しない]
    # }
    def to_preset(self) -> dict[str, object]:
        return {
            "input_mode": self.input_mode,
            "url_file": self.url_file,
            "output_dir": self.output_dir,
            "max_height": self.max_height,
            "cpu_cores": self.cpu_cores,
            "remove_downloaded": self.remove_downloaded,
        }
