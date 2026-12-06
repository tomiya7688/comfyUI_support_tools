from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.movie_to_text_settings import MovieToTextSettings


# {
#   責務: [MovieToTextSettingsTests: 動画からテキストへの設定のプリセットキー互換と既定値を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class MovieToTextSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_keys_are_unchanged: 保存キーと順序が従来のsave_presetと同じことを検証する]
    #   処理: [to_presetの結果のキー列を従来の並びと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_keys_are_unchanged(self):
        keys = list(MovieToTextSettings().to_preset().keys())
        self.assertEqual(
            keys,
            [
                "input_file",
                "output_file",
                "api_url",
                "model",
                "frame_count",
                "threshold",
                "minimum_coverage",
                "output_mode",
            ],
        )

    # {
    #   責務: [test_empty_preset_keeps_current: 空のプリセットで現在値が残ることを検証する]
    #   処理: [from_presetに空dictを渡し、output_mode以外がcurrentと同じか比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_preset_keeps_current(self):
        current = MovieToTextSettings(
            input_file="a.mp4", frame_count=7, threshold=0.5, output_mode="wildcard_frames"
        )
        restored = MovieToTextSettings.from_preset({}, current)
        self.assertEqual(restored.input_file, "a.mp4")
        self.assertEqual(restored.frame_count, 7)
        self.assertEqual(restored.threshold, 0.5)

    # {
    #   責務: [test_missing_output_mode_defaults_to_common: output_modeが無い時は従来どおりcommonになることを検証する]
    #   処理: [wildcard_framesのcurrentに空のプリセットを適用し、結果がcommonになるか比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_missing_output_mode_defaults_to_common(self):
        current = MovieToTextSettings(output_mode="wildcard_frames")
        self.assertEqual(MovieToTextSettings.from_preset({}, current).output_mode, "common")
