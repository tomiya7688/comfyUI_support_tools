from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from comfyui_support_tools.shared.youtube_download_input import parse_direct_urls
from scripts.backend.youtube_download_command import (
    discard_job_url_list,
    prepare_job_url_list,
)

WATCH_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
SHORT_URL = "https://youtu.be/dQw4w9WgXcQ"
SHORTS_URL = "https://www.youtube.com/shorts/dQw4w9WgXcQ"


# {
#   責務: [DirectUrlParseTests: 直接入力URLの解析と検証を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class DirectUrlParseTests(unittest.TestCase):
    # {
    #   責務: [test_parse_accepts_supported_url_forms: 通常動画・短縮URL・Shortsを受け付けることを検証する]
    #   処理: [3種のURLを改行で並べて解析し、順序どおり採用されエラーが無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_accepts_supported_url_forms(self):
        result = parse_direct_urls(f"{WATCH_URL}\n{SHORT_URL}\n{SHORTS_URL}\n")
        self.assertEqual(result.urls, (WATCH_URL, SHORT_URL, SHORTS_URL))
        self.assertEqual(result.errors, ())
        self.assertTrue(result.ok)

    # {
    #   責務: [test_parse_ignores_blank_and_comment_lines: 空行とコメント行を無視することを検証する]
    #   処理: [空行と#始まりの行を混ぜて解析し、URLだけが採用されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_ignores_blank_and_comment_lines(self):
        result = parse_direct_urls(f"\n# メモ\n  {WATCH_URL}  \n\n")
        self.assertEqual(result.urls, (WATCH_URL,))
        self.assertEqual(result.errors, ())

    # {
    #   責務: [test_parse_empty_input_is_not_runnable: 空入力が実行不可として扱われることを検証する]
    #   処理: [空文字とコメントだけの入力を解析し、URLが無くエラーも無い状態を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_empty_input_is_not_runnable(self):
        for text in ("", "   \n\n", "# メモだけ\n"):
            result = parse_direct_urls(text)
            self.assertEqual(result.urls, ())
            self.assertEqual(result.errors, ())
            self.assertFalse(result.ok)

    # {
    #   責務: [test_parse_reports_line_number_for_invalid_url: 不正URLが行番号付きで報告されることを検証する]
    #   処理: [有効なURLの後に不正なURLを置いて解析し、2行目として報告されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_reports_line_number_for_invalid_url(self):
        result = parse_direct_urls(f"{WATCH_URL}\nhttps://example.com/watch?v=abc\n")
        self.assertEqual(result.urls, (WATCH_URL,))
        self.assertEqual(len(result.errors), 1)
        self.assertIn("2行目", result.errors[0])
        self.assertIn("YouTubeのURLではありません", result.errors[0])
        self.assertFalse(result.ok)

    # {
    #   責務: [test_parse_rejects_non_http_and_missing_video_id: スキーム違いと動画ID欠落を拒否することを検証する]
    #   処理: [スキームなし・watchのv欠落・ShortsのID欠落を解析し、それぞれエラーになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parse_rejects_non_http_and_missing_video_id(self):
        cases = (
            "www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://www.youtube.com/watch?list=PL123",
            "https://www.youtube.com/shorts",
        )
        for text in cases:
            result = parse_direct_urls(text)
            self.assertEqual(result.urls, ())
            self.assertEqual(len(result.errors), 1)
            self.assertFalse(result.ok)


# {
#   責務: [JobUrlListTests: 直接入力から作る一時URLリストの作成と削除を検証する]
#   フィールド: [なし: 各testで一時フォルダを作る]
# }
class JobUrlListTests(unittest.TestCase):
    # {
    #   責務: [test_prepare_job_url_list_writes_one_url_per_line: 一時URLリストが1行1件で書かれることを検証する]
    #   処理: [一時フォルダへURL列を書き出し、内容が改行区切りで一致することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_prepare_job_url_list_writes_one_url_per_line(self):
        with tempfile.TemporaryDirectory() as work_dir:
            path = prepare_job_url_list([WATCH_URL, SHORT_URL], Path(work_dir))
            self.assertEqual(path.parent, Path(work_dir))
            self.assertEqual(path.read_text(encoding="utf-8"), f"{WATCH_URL}\n{SHORT_URL}\n")

    # {
    #   責務: [test_discard_job_url_list_removes_file: 一時URLリストを削除できることを検証する]
    #   処理: [一時URLリストを作ってから削除し、ファイルが残らないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_discard_job_url_list_removes_file(self):
        with tempfile.TemporaryDirectory() as work_dir:
            path = prepare_job_url_list([WATCH_URL], Path(work_dir))
            discard_job_url_list(path)
            self.assertFalse(path.exists())

    # {
    #   責務: [test_discard_job_url_list_ignores_missing_file: 既に無い一時URLリストの削除で失敗しないことを検証する]
    #   処理: [存在しないパスを削除して例外が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_discard_job_url_list_ignores_missing_file(self):
        with tempfile.TemporaryDirectory() as work_dir:
            discard_job_url_list(Path(work_dir) / "missing.txt")


if __name__ == "__main__":
    unittest.main()
