from __future__ import annotations

import unittest

from scripts.backend.outfit_video_frames import (
    collect_outfit_wildcard,
    frame_extract_command,
    sample_frame_times,
)


# {
#   責務: [OutfitVideoFramesTests: 動画からの服装抽出で使うフレーム時刻・コマンド・結果統合を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class OutfitVideoFramesTests(unittest.TestCase):
    # {
    #   責務: [test_sample_times_are_centered_and_ascending: 抽出時刻が区間の中央で昇順になることを検証する]
    #   処理: [10秒を4枚に分け、1.25・3.75・6.25・8.75秒になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_sample_times_are_centered_and_ascending(self):
        self.assertEqual(sample_frame_times(10.0, 4), (1.25, 3.75, 6.25, 8.75))

    # {
    #   責務: [test_sample_times_reject_invalid_input: 長さ0以下や枚数0で拒否することを検証する]
    #   処理: [不正な長さと枚数で、それぞれValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_sample_times_reject_invalid_input(self):
        with self.assertRaises(ValueError):
            sample_frame_times(0.0, 3)
        with self.assertRaises(ValueError):
            sample_frame_times(5.0, 0)

    # {
    #   責務: [test_extract_command_seeks_then_writes_one_frame: ffmpegコマンドが時刻指定と1枚出力になることを検証する]
    #   処理: [時刻2.5秒のコマンドを組み、-ssと-frames:v 1が含まれることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_extract_command_seeks_then_writes_one_frame(self):
        command = frame_extract_command("ffmpeg", "in.mp4", 2.5, "out.png")
        self.assertEqual(command[command.index("-ss") + 1], "2.500")
        self.assertEqual(command[command.index("-frames:v") + 1], "1")
        self.assertEqual(command[-1], "out.png")

    # {
    #   責務: [test_extract_command_rejects_negative_time: 負の時刻を拒否することを検証する]
    #   処理: [時刻-1秒でValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_extract_command_rejects_negative_time(self):
        with self.assertRaises(ValueError):
            frame_extract_command("ffmpeg", "in.mp4", -1.0, "out.png")

    # {
    #   責務: [test_collect_merges_outfits_across_frames: フレームをまたいで同じ服装を1つにまとめることを検証する]
    #   処理: [2フレーム分のタグ結果を渡し、服装の一覧が重複なしになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_collect_merges_outfits_across_frames(self):
        frames = ["1girl, white, skirt\n", "1girl, skirt, white\n1girl, shirt\n"]
        self.assertEqual(collect_outfit_wildcard(frames), "white, skirt\nshirt\n")

    # {
    #   責務: [test_collect_empty_frames_returns_empty: フレームが無い時に空を返すことを検証する]
    #   処理: [空のlistを渡し、空文字になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_collect_empty_frames_returns_empty(self):
        self.assertEqual(collect_outfit_wildcard([]), "")


if __name__ == "__main__":
    unittest.main()
