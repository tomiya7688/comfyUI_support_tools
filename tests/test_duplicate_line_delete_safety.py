from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.backend.duplicate_line_file import clean_file
from scripts.backend.duplicate_line_remover import dedupe_text


# {
#   責務: [DedupeTextTests: 改行差を無視した重複判定と書式保持を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class DedupeTextTests(unittest.TestCase):
    # {
    #   責務: [test_ignores_trailing_newline_difference: 末尾改行の有無が違う行を重複として扱うことを検証する]
    #   処理: [末尾改行の無い重複行を含む本文を処理し、1行にまとまることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_ignores_trailing_newline_difference(self):
        result = dedupe_text("tag\ntag")
        self.assertEqual(result.text, "tag")
        self.assertEqual(result.total_lines, 2)
        self.assertEqual(result.removed_lines, 1)

    # {
    #   責務: [test_preserves_crlf_and_order: CRLFと初出順が保たれることを検証する]
    #   処理: [CRLFの本文を処理し、改行形式と並び順が変わらないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preserves_crlf_and_order(self):
        result = dedupe_text("a\r\nb\r\na\r\n")
        self.assertEqual(result.text, "a\r\nb\r\n")
        self.assertEqual(result.newline, "\r\n")
        self.assertEqual(result.removed_lines, 1)

    # {
    #   責務: [test_preserves_missing_trailing_newline: 末尾改行が無い書式を保つことを検証する]
    #   処理: [末尾改行の無い本文を処理し、末尾改行が付かないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preserves_missing_trailing_newline(self):
        result = dedupe_text("a\nb\na")
        self.assertEqual(result.text, "a\nb")
        self.assertFalse(result.has_trailing_newline)

    # {
    #   責務: [test_preserves_bom: BOMが保たれることを検証する]
    #   処理: [BOM付きの本文を処理し、結果の先頭にBOMが残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preserves_bom(self):
        result = dedupe_text("\ufeffa\na\n")
        self.assertEqual(result.text, "\ufeffa\n")
        self.assertTrue(result.has_bom)

    # {
    #   責務: [test_empty_text_keeps_empty: 空の本文が空のままであることを検証する]
    #   処理: [空文字を処理し、本文も件数も空であることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_text_keeps_empty(self):
        result = dedupe_text("")
        self.assertEqual(result.text, "")
        self.assertEqual(result.total_lines, 0)
        self.assertEqual(result.kept_lines, 0)

    # {
    #   責務: [test_ignore_options_are_opt_in: 大小文字と空白の同一視が明示指定時だけ働くことを検証する]
    #   処理: [既定では別行として残り、指定時だけ1行にまとまることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_ignore_options_are_opt_in(self):
        self.assertEqual(dedupe_text("Tag\n tag \n").kept_lines, 2)
        self.assertEqual(
            dedupe_text("Tag\n tag \n", ignore_case=True, ignore_spaces=True).text, "Tag\n"
        )


# {
#   責務: [CleanFileTests: ファイル経由の除去と書き込み制御を検証する]
#   フィールド: [なし: 各testで一時フォルダを作る]
# }
class CleanFileTests(unittest.TestCase):
    # {
    #   責務: [test_dry_run_does_not_write: プレビューがファイルを変更しないことを検証する]
    #   処理: [重複を含むファイルをdry_runで処理し、内容が変わらないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dry_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as work_dir:
            target = Path(work_dir) / "tags.txt"
            target.write_bytes("a\na\n".encode("utf-8"))
            result = clean_file(target, dry_run=True)
            self.assertEqual(result.removed_lines, 1)
            self.assertEqual(target.read_bytes().decode("utf-8"), "a\na\n")

    # {
    #   責務: [test_run_writes_and_keeps_bom_and_crlf: 実行で原子的に更新されBOMとCRLFが保たれることを検証する]
    #   処理: [BOM付きCRLFのファイルを実行モードで処理し、内容を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_run_writes_and_keeps_bom_and_crlf(self):
        with tempfile.TemporaryDirectory() as work_dir:
            target = Path(work_dir) / "tags.txt"
            target.write_bytes("\ufeffa\r\na\r\nb\r\n".encode("utf-8"))
            clean_file(target, dry_run=False)
            self.assertEqual(target.read_bytes().decode("utf-8"), "\ufeffa\r\nb\r\n")

    # {
    #   責務: [test_missing_file_raises_without_side_effect: 対象が無い場合は例外になり何も作らないことを検証する]
    #   処理: [存在しないパスを処理し、例外とファイル未作成を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_missing_file_raises_without_side_effect(self):
        with tempfile.TemporaryDirectory() as work_dir:
            target = Path(work_dir) / "missing.txt"
            with self.assertRaises(OSError):
                clean_file(target, dry_run=False)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
