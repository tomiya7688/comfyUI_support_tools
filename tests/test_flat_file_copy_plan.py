from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from comfyui_support_tools.shared.flat_file_copy_plan import (
    SKIP_IDENTICAL,
    SKIP_SYMLINK,
    build_plan,
    validate_directories,
)
from scripts.backend.flat_file_copy_executor import execute_plan, write_manifest


# {
#   責務: [FlatCopyDirectoryValidationTests: 同一・入れ子パスの検証を確認する]
#   フィールド: [なし: 各testで一時フォルダを作る]
# }
class FlatCopyDirectoryValidationTests(unittest.TestCase):
    # {
    #   責務: [test_rejects_same_nested_and_missing: 同一・入れ子・不在を拒否することを検証する]
    #   処理: [一時フォルダで同じパス・出力が入力配下・入力が出力配下・不在の各指定を検証する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_rejects_same_nested_and_missing(self):
        with tempfile.TemporaryDirectory() as work_dir:
            root = Path(work_dir)
            source = root / "in"
            source.mkdir()
            self.assertEqual(
                validate_directories(str(source), str(source), "copy"),
                ["入力フォルダと出力フォルダが同じです"],
            )
            self.assertEqual(
                validate_directories(str(source), str(source / "out"), "copy"),
                ["出力フォルダを入力フォルダの中には置けません"],
            )
            self.assertEqual(
                validate_directories(str(source / "child"), str(source), "copy"),
                [
                    "入力フォルダが存在しません: " + str((source / "child").resolve()),
                    "入力フォルダを出力フォルダの中には置けません",
                ],
            )

    # {
    #   責務: [test_rejects_empty_and_unknown_operation: 空欄と不明な操作を拒否することを検証する]
    #   処理: [空文字と不明な操作種別を渡し、エラーが返ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_rejects_empty_and_unknown_operation(self):
        errors = validate_directories("", "", "sync")
        self.assertIn("操作は copy または move を指定してください", errors)
        self.assertIn("入力フォルダを指定してください", errors)
        self.assertIn("出力フォルダを指定してください", errors)


# {
#   責務: [FlatCopyPlanTests: 転送予定の確定と衝突時の決定的な命名を確認する]
#   フィールド: [なし: 各testで一時フォルダを作る]
# }
class FlatCopyPlanTests(unittest.TestCase):
    # {
    #   責務: [test_plan_is_deterministic_and_renames_conflicts: 順序と衝突時の改名が決定的であることを検証する]
    #   処理: [同名ファイルを2か所に置き、出力に既存ファイルも用意して予定を作り、改名と順序を確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_plan_is_deterministic_and_renames_conflicts(self):
        with tempfile.TemporaryDirectory() as work_dir:
            root = Path(work_dir)
            source = root / "in"
            (source / "sub").mkdir(parents=True)
            (source / "sub" / "a.txt").write_text("sub", encoding="utf-8")
            (source / "a.txt").write_text("root", encoding="utf-8")
            output = root / "out"
            output.mkdir()
            (output / "a.txt").write_text("existing", encoding="utf-8")
            plan = build_plan(source, output, "copy")
            names = [entry.target.name for entry in plan.planned]
            self.assertEqual(names, ["a_1.txt", "a_2.txt"])
            self.assertEqual(plan.renamed, 2)

    # {
    #   責務: [test_symlink_is_skipped: シンボリックリンクを対象外にすることを検証する]
    #   処理: [リンクを用意して予定を作り、対象外の理由がsymlinkであることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_symlink_is_skipped(self):
        with tempfile.TemporaryDirectory() as work_dir:
            root = Path(work_dir)
            source = root / "in"
            source.mkdir()
            target = root / "real.txt"
            target.write_text("real", encoding="utf-8")
            link = source / "link.txt"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlink is not available")
            output = root / "out"
            plan = build_plan(source, output, "copy")
            reasons = {entry.source.name: entry.skip_reason for entry in plan.entries}
            self.assertEqual(reasons["link.txt"], SKIP_SYMLINK)
            self.assertNotIn("real.txt", reasons)

    # {
    #   責務: [test_identical_existing_output_is_skipped: 同じ内容が既に出力にあれば増やさないことを検証する]
    #   処理: [入力と同じ内容のファイルを出力に置いて予定を作り、対象外の理由がidenticalであることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_identical_existing_output_is_skipped(self):
        with tempfile.TemporaryDirectory() as work_dir:
            root = Path(work_dir)
            source = root / "in"
            source.mkdir()
            (source / "a.txt").write_text("same", encoding="utf-8")
            output = root / "out"
            output.mkdir()
            (output / "a.txt").write_text("same", encoding="utf-8")
            plan = build_plan(source, output, "copy")
            self.assertEqual(plan.planned, ())
            self.assertEqual(plan.entries[0].skip_reason, SKIP_IDENTICAL)


# {
#   責務: [FlatCopyExecutionTests: 予定の実行・プレビュー・manifest記録を確認する]
#   フィールド: [なし: 各testで一時フォルダを作る]
# }
class FlatCopyExecutionTests(unittest.TestCase):
    # {
    #   責務: [test_dry_run_changes_nothing: プレビューがファイルを変更しないことを検証する]
    #   処理: [予定を作ってdry_runで実行し、出力フォルダが作られないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dry_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as work_dir:
            root = Path(work_dir)
            source = root / "in"
            source.mkdir()
            (source / "a.txt").write_text("a", encoding="utf-8")
            output = root / "out"
            plan = build_plan(source, output, "copy")
            result = execute_plan(plan, "copy", dry_run=True)
            self.assertEqual(result["planned"], 1)
            self.assertFalse(output.exists())
            self.assertTrue((source / "a.txt").exists())

    # {
    #   責務: [test_move_and_manifest: 移動の実行とmanifest記録を検証する]
    #   処理: [予定を移動で実行し、出力へ移動したこととmanifestが書かれたことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_move_and_manifest(self):
        with tempfile.TemporaryDirectory() as work_dir:
            root = Path(work_dir)
            source = root / "in"
            source.mkdir()
            (source / "a.txt").write_text("a", encoding="utf-8")
            output = root / "out"
            plan = build_plan(source, output, "move")
            result = execute_plan(plan, "move", dry_run=False)
            self.assertEqual(result["moved"], 1)
            self.assertEqual(result["failures"], [])
            self.assertTrue((output / "a.txt").exists())
            self.assertFalse((source / "a.txt").exists())
            manifest = write_manifest(result, output)
            self.assertTrue(manifest.exists())
            self.assertIn("recorded_at", manifest.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
