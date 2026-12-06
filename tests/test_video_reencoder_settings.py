from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.video_reencoder_settings import VideoReencoderSettings


# {
#   責務: [VideoReencoderSettingsTests: 動画再エンコードタブの設定値の既定値を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class VideoReencoderSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_defaults_match_screen_defaults: 既定値が画面の初期値と一致することを検証する]
    #   処理: [引数なしで作った設定値の主要フィールドを画面の初期値と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_defaults_match_screen_defaults(self):
        settings = VideoReencoderSettings()
        self.assertTrue(settings.recursive)
        self.assertFalse(settings.scene_split)
        self.assertEqual(settings.scene_threshold, "0.40")
        self.assertEqual(settings.codec, "h264")
        self.assertEqual(settings.encode_preset, "medium")
        self.assertEqual(settings.crf, "23")
        self.assertEqual(settings.audio_kbps, "128")
