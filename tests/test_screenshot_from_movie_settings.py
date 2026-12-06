from __future__ import annotations

import random
import unittest

from comfyui_support_tools.shared.contracts.screenshot_from_movie_settings import (
    ScreenshotFromMovieSettings,
)
from scripts.backend.screenshot_frame_times import pick_frame_times


# {
#   責務: [ScreenshotFromMovieSettingsTests: 動画からスクリーンショットタブの設定契約と時刻抽出を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class ScreenshotFromMovieSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_preset_keys_are_unchanged: 保存キーが従来のsave_presetと同じことを検証する]
    #   処理: [to_presetの結果キーを従来の7キーと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preset_keys_are_unchanged(self):
        keys = set(ScreenshotFromMovieSettings().to_preset())
        self.assertEqual(
            keys,
            {
                "input_dir",
                "output_dir",
                "frames",
                "image_format",
                "max_workers",
                "cpu_cores",
                "low_priority",
            },
        )

    # {
    #   責務: [test_empty_preset_keeps_current_values: 空のプリセットでは現在値が残ることを検証する]
    #   処理: [空dictからfrom_presetし、現在値がそのまま残ることを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_preset_keeps_current_values(self):
        current = ScreenshotFromMovieSettings(input_dir="in", frames="7", low_priority=False)
        self.assertEqual(ScreenshotFromMovieSettings.from_preset({}, current), current)

    # {
    #   責務: [test_numbers_are_loaded_as_text_and_flag_as_bool: 数値は文字列、低優先度は真偽値へ変換されることを検証する]
    #   処理: [数値型と真偽値に近い値を含むプリセットを読み、型を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_numbers_are_loaded_as_text_and_flag_as_bool(self):
        restored = ScreenshotFromMovieSettings.from_preset(
            {"frames": 50, "max_workers": 3, "cpu_cores": 2, "low_priority": 0},
            ScreenshotFromMovieSettings(),
        )
        self.assertEqual(restored.frames, "50")
        self.assertEqual(restored.max_workers, "3")
        self.assertEqual(restored.cpu_cores, "2")
        self.assertIs(restored.low_priority, False)

    # {
    #   責務: [test_pick_frame_times_returns_sorted_samples_in_range: 抽出時刻が件数・昇順・範囲を満たすことを検証する]
    #   処理: [乱数の種を固定して抽出し、件数、昇順、0以上動画長以下を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_pick_frame_times_returns_sorted_samples_in_range(self):
        random.seed(1234)
        times = pick_frame_times(10.0, 5)
        self.assertEqual(len(times), 5)
        self.assertEqual(times, sorted(times))
        self.assertTrue(all(0.0 <= t <= 10.0 for t in times))

    # {
    #   責務: [test_pick_frame_times_is_reproducible_with_seed: 同じ種なら同じ時刻になることを検証する]
    #   処理: [同じ種で2回抽出し、結果が一致することを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_pick_frame_times_is_reproducible_with_seed(self):
        random.seed(99)
        first = pick_frame_times(30.0, 3)
        random.seed(99)
        second = pick_frame_times(30.0, 3)
        self.assertEqual(first, second)
