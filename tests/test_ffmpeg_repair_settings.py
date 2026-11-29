from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.ffmpeg_repair_settings import FfmpegRepairSettings
from scripts.backend.ffmpeg_repair_commands import (
    build_genpts_command,
    build_reencode_command,
    build_remux_command,
)


# {
#   責務: [FfmpegRepairSettingsTests: ffmpeg修復タブの設定契約とコマンド組み立てを検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class FfmpegRepairSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_preset_keys_are_unchanged: 保存キーが従来のsave_presetと同じことを検証する]
    #   処理: [to_presetの結果キーを従来の4キーと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preset_keys_are_unchanged(self):
        settings = FfmpegRepairSettings(
            input_file="i", output_file="o", mode="remux", cpu_cores="2"
        )
        self.assertEqual(
            settings.to_preset(),
            {"input_file": "i", "output_file": "o", "mode": "remux", "cpu_cores": "2"},
        )

    # {
    #   責務: [test_empty_preset_keeps_current_values: 空のプリセットでは現在値が残ることを検証する]
    #   処理: [空dictからfrom_presetし、全フィールドが現在値のままになることを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_preset_keeps_current_values(self):
        current = FfmpegRepairSettings(
            input_file="i", output_file="o", mode="genpts", cpu_cores="4"
        )
        self.assertEqual(FfmpegRepairSettings.from_preset({}, current), current)

    # {
    #   責務: [test_remux_command_matches_original_arguments: remuxのffmpeg引数が従来と同じことを検証する]
    #   処理: [build_remux_commandの結果を従来のlambda内のlistと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_remux_command_matches_original_arguments(self):
        self.assertEqual(
            build_remux_command("in.mp4", "out.mp4"),
            [
                "ffmpeg",
                "-y",
                "-err_detect",
                "ignore_err",
                "-i",
                "in.mp4",
                "-map",
                "0",
                "-c",
                "copy",
                "-fflags",
                "+genpts",
                "out.mp4",
            ],
        )

    # {
    #   責務: [test_genpts_command_matches_original_arguments: genptsのffmpeg引数が従来と同じことを検証する]
    #   処理: [build_genpts_commandの結果を従来のlambda内のlistと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_genpts_command_matches_original_arguments(self):
        self.assertEqual(
            build_genpts_command("in.mp4", "out.mp4"),
            [
                "ffmpeg",
                "-y",
                "-err_detect",
                "ignore_err",
                "-i",
                "in.mp4",
                "-map",
                "0",
                "-c",
                "copy",
                "-fflags",
                "+genpts+discardcorrupt",
                "out.mp4",
            ],
        )

    # {
    #   責務: [test_reencode_command_matches_original_arguments: 再エンコードのffmpeg引数が従来と同じことを検証する]
    #   処理: [build_reencode_commandの結果を従来のlambda内のlistと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_reencode_command_matches_original_arguments(self):
        self.assertEqual(
            build_reencode_command("in.mp4", "out.mp4"),
            [
                "ffmpeg",
                "-y",
                "-err_detect",
                "ignore_err",
                "-i",
                "in.mp4",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "23",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "out.mp4",
            ],
        )
