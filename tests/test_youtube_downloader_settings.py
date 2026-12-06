from __future__ import annotations

import unittest
from pathlib import Path

from comfyui_support_tools.shared.contracts.youtube_downloader_settings import (
    YouTubeDownloaderSettings,
)
from scripts.backend.youtube_download_command import build_download_command


# {
#   責務: [YouTubeDownloaderSettingsTests: YouTubeダウンロードタブ設定とコマンド組み立てを検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class YouTubeDownloaderSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_to_preset_keeps_original_keys: 保存キーが従来のプリセットと同じであることを検証する]
    #   処理: [既定値の設定をto_presetへ通し、キー集合を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_keeps_original_keys(self):
        self.assertEqual(
            set(YouTubeDownloaderSettings().to_preset()),
            {"url_file", "output_dir", "max_height", "cpu_cores", "remove_downloaded"},
        )

    # {
    #   責務: [test_from_preset_empty_keeps_current: 空のプリセットでは現在値が残ることを検証する]
    #   処理: [現在値を持つ設定と空dictからfrom_presetし、現在値と一致することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_empty_keeps_current(self):
        current = YouTubeDownloaderSettings(
            url_file="u.txt",
            output_dir="o",
            max_height="720",
            cpu_cores="4",
            remove_downloaded=True,
        )
        self.assertEqual(YouTubeDownloaderSettings.from_preset({}, current), current)

    # {
    #   責務: [test_command_includes_optional_flags_when_set: 任意指定があるときだけオプションが付くことを検証する]
    #   処理: [最大解像度と削除指定を有効にしてコマンドを作り、各オプションが末尾に付くことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_command_includes_optional_flags_when_set(self):
        command = build_download_command(Path("yt.exe"), Path("u.txt"), Path("out"), " 720 ", True)
        self.assertEqual(
            command,
            ["yt.exe", "-i", "u.txt", "-o", "out", "--max-height", "720", "--remove-downloaded"],
        )

    # {
    #   責務: [test_command_omits_blank_max_height: 空白だけの最大解像度はオプションにしないことを検証する]
    #   処理: [空白だけの最大解像度と削除無効でコマンドを作り、基本引数だけになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_command_omits_blank_max_height(self):
        command = build_download_command(Path("yt.exe"), Path("u.txt"), Path("out"), "   ", False)
        self.assertEqual(command, ["yt.exe", "-i", "u.txt", "-o", "out"])


if __name__ == "__main__":
    unittest.main()
