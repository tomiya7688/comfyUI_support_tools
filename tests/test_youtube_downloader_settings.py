from __future__ import annotations

import unittest
from pathlib import Path

from comfyui_support_tools.shared.contracts.youtube_downloader_settings import (
    INPUT_MODE_DIRECT,
    INPUT_MODE_FILE,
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
            {"input_mode", "url_file", "output_dir", "max_height", "cpu_cores", "remove_downloaded"},
        )

    # {
    #   責務: [test_to_preset_does_not_store_direct_urls: 直接入力のURL本文が保存されないことを検証する]
    #   処理: [直接入力を含む設定をto_presetへ通し、direct_urlsキーもURL本文も含まれないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_does_not_store_direct_urls(self):
        preset = YouTubeDownloaderSettings(
            input_mode=INPUT_MODE_DIRECT,
            direct_urls="https://www.youtube.com/watch?v=abc12345678",
        ).to_preset()
        self.assertNotIn("direct_urls", preset)
        self.assertNotIn("https://www.youtube.com/watch?v=abc12345678", preset.values())

    # {
    #   責務: [test_from_preset_restores_input_mode: 保存した入力方式が復元されることを検証する]
    #   処理: [input_modeがdirectのプリセットからfrom_presetし、入力方式がdirectになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_restores_input_mode(self):
        restored = YouTubeDownloaderSettings.from_preset(
            {"input_mode": INPUT_MODE_DIRECT}, YouTubeDownloaderSettings()
        )
        self.assertEqual(restored.input_mode, INPUT_MODE_DIRECT)

    # {
    #   責務: [test_legacy_preset_keeps_current_input_mode: 入力方式を持たない旧プリセットの互換性を検証する]
    #   処理: [input_modeが無い旧形式のプリセットからfrom_presetし、現在の入力方式が維持されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_legacy_preset_keeps_current_input_mode(self):
        current = YouTubeDownloaderSettings(input_mode=INPUT_MODE_FILE, url_file="u.txt")
        restored = YouTubeDownloaderSettings.from_preset({"url_file": "old.txt"}, current)
        self.assertEqual(restored.input_mode, INPUT_MODE_FILE)
        self.assertEqual(restored.url_file, "old.txt")

    # {
    #   責務: [test_from_preset_ignores_unknown_input_mode: 未知の入力方式を保存値から採用しないことを検証する]
    #   処理: [未知のinput_modeを持つプリセットからfrom_presetし、現在の入力方式が維持されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_ignores_unknown_input_mode(self):
        current = YouTubeDownloaderSettings(input_mode=INPUT_MODE_DIRECT)
        restored = YouTubeDownloaderSettings.from_preset({"input_mode": "unknown"}, current)
        self.assertEqual(restored.input_mode, INPUT_MODE_DIRECT)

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
