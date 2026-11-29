from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.backend.outfit_video_pipeline import (
    parse_duration,
    probe_duration_command,
    run_outfit_video_pipeline,
)


# {
#   責務: [OutfitVideoPipelineTests: 動画から服装ワイルドカードを作る流れを、偽のコマンド実行とタグ付けで検証する]
#   フィールド: [なし: 各testで偽物を作る]
# }
class OutfitVideoPipelineTests(unittest.TestCase):
    # {
    #   責務: [test_parse_duration_reads_seconds: ffprobeの出力を秒にできることを検証する]
    #   処理: [前後に空白と改行のある数値を渡し、数値になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_duration_reads_seconds(self):
        self.assertEqual(parse_duration(" 12.5\n"), 12.5)

    # {
    #   責務: [test_parse_duration_rejects_zero_and_text: 0以下と数値でない出力を拒否することを検証する]
    #   処理: [0と文字列でValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_duration_rejects_zero_and_text(self):
        with self.assertRaises(ValueError):
            parse_duration("0")
        with self.assertRaises(ValueError):
            parse_duration("N/A")

    # {
    #   責務: [test_probe_command_asks_only_duration: ffprobeが長さだけを出力する引数になることを検証する]
    #   処理: [コマンドを組み、format=durationと動画パスが含まれることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_probe_command_asks_only_duration(self):
        command = probe_duration_command("ffprobe", "in.mp4")
        self.assertIn("format=duration", command)
        self.assertEqual(command[-1], "in.mp4")

    # {
    #   責務: [test_pipeline_probes_extracts_and_tags_each_frame: 長さ確認・抽出・タグ付けの順に呼ばれ、結果がまとまることを検証する]
    #   処理: [偽のrunが長さ10秒を返し、抽出でファイルを作り、偽のタグ付けが画像ごとに服装を返すようにして、1行1服装の結果を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_pipeline_probes_extracts_and_tags_each_frame(self):
        calls: list[list[str]] = []

        # {
        #   責務: [fake_run: コマンドの代わりに記録し、ffprobeには長さ、ffmpegには画像ファイルを作る]
        #   処理: [呼び出しを記録し、ffprobeなら10秒を返し、それ以外は出力先に画像を書く]
        #   引数: [command: 実行するコマンドの引数列]
        #   戻り値: [str: 標準出力の代わりの文字列]
        # }
        def fake_run(command):
            calls.append(list(command))
            if command[0] == "ffprobe":
                return "10.0\n"
            Path(command[-1]).write_bytes(b"png")
            return ""

        tags_by_name = {
            "frame_000.png": "1girl, white, skirt",
            "frame_001.png": "1girl, skirt, white",
        }

        # {
        #   責務: [fake_tag: 画像ファイル名に対応する服装のタグ付け結果を返す]
        #   処理: [ファイル名でタグを引き、タグ付けの代わりに返す]
        #   引数: [path: 画像のパス]
        #   戻り値: [str: タグ付け結果テキスト]
        # }
        def fake_tag(path: Path) -> str:
            return tags_by_name[path.name]

        with tempfile.TemporaryDirectory() as tmp:
            result = run_outfit_video_pipeline(
                "in.mp4",
                2,
                ffmpeg="ffmpeg",
                ffprobe="ffprobe",
                workdir=Path(tmp) / "frames",
                run=fake_run,
                tag_image=fake_tag,
            )
        self.assertEqual(result, "white, skirt\n")
        self.assertEqual(calls[0][0], "ffprobe")
        self.assertEqual([c[0] for c in calls[1:]], ["ffmpeg", "ffmpeg"])


if __name__ == "__main__":
    unittest.main()
