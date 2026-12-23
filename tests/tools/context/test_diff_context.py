from pathlib import Path
import sys
import unittest
from unittest.mock import patch

MODULE_DIR = Path(__file__).parents[3] / "tools" / "context"
sys.path.insert(0, str(MODULE_DIR))

import diff_context  # noqa: E402


# {
# 責務: [ DiffContextTests: 差分コンテキストの収集で、ファイル、シンボル、上限付きのパッチ、Git 失敗時の扱いを検証する ]
# フィールド: [ ]
# }
class DiffContextTests(unittest.TestCase):
    # {
    # 責務: [ test_collects_files_symbols_and_bounded_patch: 変更ファイル、シンボル、上限付きのパッチが収集されることを確認する ]
    # 処理: [ 1: 変更のある Git リポジトリを用意する, 2: 差分コンテキストを収集する, 3: ファイル、シンボル、パッチの上限を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    @patch("diff_context._run_git")
    def test_collects_files_symbols_and_bounded_patch(self, run_git):
        run_git.side_effect = [
            "a.py\nb.txt\n",
            "diff --git a/a.py b/a.py\n@@ -1,0 +2,2 @@ def hello():\n+def hello():\n+    return 1\n",
        ]
        result = diff_context.collect_diff_context("main", 2)
        self.assertEqual(result.changed_files, ["a.py", "b.txt"])
        self.assertEqual(result.changed_symbols, ["hello"])
        self.assertEqual(len(result.patch_lines), 2)

    # {
    # 責務: [ test_git_failure_returns_empty_context: Git が失敗した時は空のコンテキストが返ることを確認する ]
    # 処理: [ 1: Git が失敗する状態を用意する, 2: 収集を実行する, 3: 空のコンテキストが返ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    @patch("diff_context._run_git", side_effect=OSError("git missing"))
    def test_git_failure_returns_empty_context(self, _run_git):
        self.assertEqual(
            diff_context.collect_diff_context(),
            diff_context.DiffContext([], [], []),
        )


if __name__ == "__main__":
    unittest.main()
