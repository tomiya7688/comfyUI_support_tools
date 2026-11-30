from __future__ import annotations

import sys
import unittest

from scripts.backend.outfit_video_frames import dense_frame_count
from scripts.backend.outfit_video_runner import CommandError, run_command


# {
#   責務: [OutfitVideoRunnerTests: 外部コマンドの実行と、抽出枚数の既定値を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class OutfitVideoRunnerTests(unittest.TestCase):
    # {
    #   責務: [test_run_command_returns_stdout: 成功したコマンドの標準出力を返すことを検証する]
    #   処理: [このPythonで文字列を出力させ、その文字列が返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_run_command_returns_stdout(self):
        output = run_command([sys.executable, "-c", "print('hello')"])
        self.assertEqual(output.strip(), "hello")

    # {
    #   責務: [test_run_command_raises_on_failure: 0以外で終了したら例外にすることを検証する]
    #   処理: [終了コード3で終わるコマンドを実行し、CommandErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_run_command_raises_on_failure(self):
        with self.assertRaises(CommandError):
            run_command([sys.executable, "-c", "import sys; sys.exit(3)"])

    # {
    #   責務: [test_run_command_raises_when_missing: 存在しない実行ファイルを例外にすることを検証する]
    #   処理: [存在しない名前のコマンドを実行し、CommandErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_run_command_raises_when_missing(self):
        with self.assertRaises(CommandError):
            run_command(["no-such-command-for-outfit-test"])

    # {
    #   責務: [test_dense_count_follows_fps_and_cap: 長さとfpsから枚数を決め、上限で止めることを検証する]
    #   処理: [10秒を1fpsで10枚、100秒を上限60枚、0.5秒を1枚にすることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dense_count_follows_fps_and_cap(self):
        self.assertEqual(dense_frame_count(10.0, fps=1.0), 10)
        self.assertEqual(dense_frame_count(100.0, fps=1.0, maximum=60), 60)
        self.assertEqual(dense_frame_count(0.5, fps=1.0), 1)

    # {
    #   責務: [test_dense_count_rejects_invalid_input: 不正な長さ・fps・上限を拒否することを検証する]
    #   処理: [長さ0、fps0、上限0をそれぞれ渡し、ValueErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dense_count_rejects_invalid_input(self):
        with self.assertRaises(ValueError):
            dense_frame_count(0.0)
        with self.assertRaises(ValueError):
            dense_frame_count(10.0, fps=0.0)
        with self.assertRaises(ValueError):
            dense_frame_count(10.0, maximum=0)

    # {
    #   責務: [test_run_command_reports_failure_on_undecodable_output: デコードできない出力があっても、終了コードの失敗をCommandErrorにすることを検証する]
    #   処理: [UTF-8でないバイトを標準エラーに出して終了コード2で終わるコマンドを実行し、CommandErrorになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_run_command_reports_failure_on_undecodable_output(self):
        script = "import sys; sys.stderr.buffer.write(b'\\xff'); sys.exit(2)"
        with self.assertRaises(CommandError):
            run_command([sys.executable, "-c", script])


if __name__ == "__main__":
    unittest.main()
