from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from comfyui_support_tools.shared.prompt_syntax_format import (
    SIMPLE_MODE,
    SYNTAX_MODE,
    compose_entries,
    normalize_entries,
    split_prompt_entries,
)
from scripts.backend.tag_prompt_writer import save_prompt_text, validate_output_paths


# {
#   責務: [PromptSyntaxSplitTests: 構文保持モードと単純モードの分割を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class PromptSyntaxSplitTests(unittest.TestCase):
    # {
    #   責務: [test_syntax_mode_keeps_weight_wildcard_and_lora: 構文の中の区切りで分割しないことを検証する]
    #   処理: [重み・wildcard・LoRAを含む入力を構文保持で分割し、要素が壊れないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_syntax_mode_keeps_weight_wildcard_and_lora(self):
        text = "(red hair, blue eyes:1.2), {sunny|cloudy}, <lora:my style:0.8>, smile"
        result = split_prompt_entries(text, SYNTAX_MODE)
        self.assertEqual(
            result.entries,
            ("(red hair, blue eyes:1.2)", "{sunny|cloudy}", "<lora:my style:0.8>", "smile"),
        )
        self.assertEqual(result.warnings, ())

    # {
    #   責務: [test_simple_mode_splits_every_comma: 単純モードが従来どおり区切ることを検証する]
    #   処理: [重みを含む入力を単純モードで分割し、括弧の中でも区切られることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_simple_mode_splits_every_comma(self):
        result = split_prompt_entries("(red, blue:1.2), smile", SIMPLE_MODE)
        self.assertEqual(result.entries, ("(red", "blue:1.2)", "smile"))

    # {
    #   責務: [test_escape_protects_comma: エスケープしたカンマで分割しないことを検証する]
    #   処理: [エスケープ付きの入力を構文保持で分割し、1要素のままであることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_escape_protects_comma(self):
        result = split_prompt_entries(r"tag\, with comma, other", SYNTAX_MODE)
        self.assertEqual(result.entries, (r"tag\, with comma", "other"))

    # {
    #   責務: [test_unbalanced_brackets_produce_warnings: 未閉じ・対応しない記号が警告になることを検証する]
    #   処理: [閉じ忘れと対応しない閉じ記号を含む入力を分割し、警告が出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unbalanced_brackets_produce_warnings(self):
        result = split_prompt_entries("(red, blue", SYNTAX_MODE)
        self.assertEqual(len(result.entries), 1)
        self.assertTrue(any("閉じられていない記号" in warning for warning in result.warnings))
        other = split_prompt_entries("red] blue", SYNTAX_MODE)
        self.assertTrue(any("対応しない閉じ記号" in warning for warning in other.warnings))

    # {
    #   責務: [test_unknown_mode_raises: 未知の入力方式で例外になることを検証する]
    #   処理: [未知の方式を渡してValueErrorを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unknown_mode_raises(self):
        with self.assertRaises(ValueError):
            split_prompt_entries("a, b", "unknown")


# {
#   責務: [PromptComposeTests: 重複除去と組み立てを検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class PromptComposeTests(unittest.TestCase):
    # {
    #   責務: [test_normalize_keeps_syntax_entries: 構文要素を壊さず重複だけ除くことを検証する]
    #   処理: [大文字小文字とアンダースコア違いの要素を渡し、初出だけが残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_normalize_keeps_syntax_entries(self):
        entries = ["Red_Hair", "red hair", "(sunny:1.2)", "(sunny:1.2)"]
        self.assertEqual(normalize_entries(entries), ["Red_Hair", "(sunny:1.2)"])

    # {
    #   責務: [test_compose_entries_orders_prefix_and_suffix: 先頭・要素・末尾の順に並ぶことを検証する]
    #   処理: [先頭と末尾を指定して組み立て、カンマ区切りの結果を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_compose_entries_orders_prefix_and_suffix(self):
        self.assertEqual(
            compose_entries(" best quality ", ["a", "b"], " detailed "),
            "best quality, a, b, detailed",
        )


# {
#   責務: [PromptWriterTests: 出力パス検証と原子的保存を検証する]
#   フィールド: [なし: 各testで一時フォルダを作る]
# }
class PromptWriterTests(unittest.TestCase):
    # {
    #   責務: [test_rejects_same_input_and_output: 入力と出力が同じなら拒否することを検証する]
    #   処理: [同じパスを入力と出力に渡し、エラーが返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_rejects_same_input_and_output(self):
        with tempfile.TemporaryDirectory() as work_dir:
            path = str(Path(work_dir) / "prompt.txt")
            self.assertEqual(
                validate_output_paths(path, path), ["入力ファイルと出力ファイルが同じです"]
            )

    # {
    #   責務: [test_save_writes_trailing_newline_and_overwrites: 保存が末尾改行をそろえて上書きすることを検証する]
    #   処理: [既存ファイルへ保存し、内容が改行1つ付きへ置き換わることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_save_writes_trailing_newline_and_overwrites(self):
        with tempfile.TemporaryDirectory() as work_dir:
            target = Path(work_dir) / "prompt.txt"
            target.write_text("old content\n", encoding="utf-8")
            saved = save_prompt_text(target, "a, b\n\n")
            self.assertEqual(saved, target)
            self.assertEqual(target.read_text(encoding="utf-8"), "a, b\n")


if __name__ == "__main__":
    unittest.main()
