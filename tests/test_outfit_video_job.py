from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.backend.outfit_video_job import (
    OutfitVideoJob,
    merge_wildcards,
    run_outfit_video_job,
    validate_job,
)


# {
#   責務: [OutfitVideoJobTests: GUIから渡された設定で複数の動画の服装をまとめて出力する処理を検証する]
#   フィールド: [なし: 各testで一時フォルダと偽物を作る]
# }
class OutfitVideoJobTests(unittest.TestCase):
    # {
    #   責務: [make_job: 一時フォルダの中に、検査が通る設定を作る]
    #   処理: [モデル用のフォルダを作り、動画2本と出力先を指定した設定を返す]
    #   引数: [root: 一時フォルダ]
    #   戻り値: [OutfitVideoJob: 設定]
    # }
    def make_job(self, root: Path) -> OutfitVideoJob:
        wd = root / "wd"
        segformer = root / "segformer"
        wd.mkdir()
        segformer.mkdir()
        return OutfitVideoJob(
            videos=("a.mp4", "b.mp4"),
            output=root / "out" / "wildcard.txt",
            workdir=root / "frames",
            wd_dir=wd,
            segformer_dir=segformer,
            fashionclip_dir="fashion-clip",
        )

    # {
    #   責務: [test_validate_rejects_missing_inputs: 動画なし・フォルダなし・範囲外の数値を拒否することを検証する]
    #   処理: [一時フォルダの設定を壊し、それぞれValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_validate_rejects_missing_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = self.make_job(Path(tmp))
            with self.assertRaises(ValueError):
                validate_job(OutfitVideoJob(**{**job.__dict__, "videos": ()}))
            with self.assertRaises(ValueError):
                validate_job(OutfitVideoJob(**{**job.__dict__, "wd_dir": Path(tmp) / "missing"}))
            with self.assertRaises(ValueError):
                validate_job(OutfitVideoJob(**{**job.__dict__, "fps": 0.0}))
            with self.assertRaises(ValueError):
                validate_job(OutfitVideoJob(**{**job.__dict__, "threshold": 1.0}))

    # {
    #   責務: [test_merge_dedupes_across_inputs: 複数の動画の結果を順序無視で重複なしにまとめることを検証する]
    #   処理: [同じ服装の順違いを含む2つのテキストを渡し、1行だけ残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_merge_dedupes_across_inputs(self):
        self.assertEqual(
            merge_wildcards(["white, skirt\n", "skirt, white\nshirt\n"]), "white, skirt\nshirt\n"
        )

    # {
    #   責務: [test_job_writes_merged_output: 動画ごとの結果を1つの出力ファイルにまとめて書くことを検証する]
    #   処理: [偽のffprobe・ffmpeg・タグ付けで2本の動画を処理し、出力に重複なしの服装が書かれることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_job_writes_merged_output(self):
        # {
        #   責務: [fake_run: ffprobeには長さ、ffmpegには画像ファイルを作る偽のコマンド実行]
        #   処理: [ffprobeなら4秒を返し、ffmpegは出力先に画像を書く]
        #   引数: [command: 実行するコマンドの引数列]
        #   戻り値: [str: 標準出力の代わり]
        # }
        def fake_run(command):
            if command[0] == "ffprobe":
                return "4.0\n"
            Path(command[-1]).write_bytes(b"png")
            return ""

        # {
        #   責務: [fake_tag: 画像に対する偽のタグ行を返す]
        #   処理: [識別タグと服装を含む固定のタグ行を返す]
        #   引数: [path: 画像のパス]
        #   戻り値: [str: タグ行]
        # }
        def fake_tag(path: Path) -> str:
            return "long hair, white, skirt"

        messages: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            job = self.make_job(Path(tmp))
            count = run_outfit_video_job(job, tag_image=fake_tag, run=fake_run, log=messages.append)
            written = job.output.read_text(encoding="utf-8")
        self.assertEqual(count, 1)
        self.assertEqual(written, "white, skirt\n")
        self.assertEqual(len(messages), 3)


if __name__ == "__main__":
    unittest.main()
