from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.tabs.touka_enhancer import find_input_video


# {
#   責務: [ToukaVideoSourceTests: 東華の入力から動画を探す処理を検証する]
#   フィールド: [なし: 各testで一時フォルダを作る]
# }
class ToukaVideoSourceTests(unittest.TestCase):
    # {
    #   責務: [test_file_input_is_returned_as_is: 入力がファイルならそのパスを返すことを検証する]
    #   処理: [一時フォルダ内の空ファイルを渡し、同じパスが返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_file_input_is_returned_as_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.mp4"
            path.write_bytes(b"")
            self.assertEqual(find_input_video(path), path)

    # {
    #   責務: [test_folder_input_finds_video_and_none_when_missing: フォルダから動画を探し、無ければNoneになることを検証する]
    #   処理: [動画と画像を置いたフォルダでは動画を返し、画像だけのフォルダではNoneになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_folder_input_finds_video_and_none_when_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sub").mkdir()
            (root / "sub" / "clip.webm").write_bytes(b"")
            (root / "still.png").write_bytes(b"")
            self.assertEqual(find_input_video(root), root / "sub" / "clip.webm")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "still.png").write_bytes(b"")
            self.assertIsNone(find_input_video(Path(tmp)))


if __name__ == "__main__":
    unittest.main()
