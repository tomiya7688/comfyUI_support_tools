from pathlib import Path
import sys
import tempfile
import unittest

MODULE_DIR = Path(__file__).parents[3] / "tools" / "context"
sys.path.insert(0, str(MODULE_DIR))

import repo_map  # noqa: E402


# {
# 責務: [ RepoMapTests: リポジトリマップの生成で、シンボルと import の収集、不正な Python ファイルの扱いを検証する ]
# フィールド: [ ]
# }
class RepoMapTests(unittest.TestCase):
    # {
    # 責務: [ test_collects_symbols_and_imports: シンボルと import がマップに収集されることを確認する ]
    # 処理: [ 1: シンボルと import を含むファイルを用意する, 2: マップを生成する, 3: シンボルと import が収集されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_collects_symbols_and_imports(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "sample.py"
            source.write_text(
                "import os\nfrom pathlib import Path\n\n"
                "class Demo:\n    pass\n\n"
                "def run():\n    return Path('.')\n",
                encoding="utf-8",
            )
            data = repo_map.build_repo_map(root)
            self.assertEqual(data["file_count"], 1)
            entry = data["files"][0]
            self.assertEqual(entry["path"], "sample.py")
            self.assertIn("os", entry["imports"])
            self.assertIn("pathlib", entry["imports"])
            self.assertEqual(
                [(item["name"], item["kind"]) for item in entry["symbols"]],
                [("Demo", "class"), ("run", "function")],
            )

    # {
    # 責務: [ test_skips_invalid_python: 不正な Python ファイルがマップ生成の中で読み飛ばされることを確認する ]
    # 処理: [ 1: 不正な Python ファイルを用意する, 2: マップを生成する, 3: 読み飛ばされて処理が続くことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_skips_invalid_python(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "broken.py").write_text("def broken(:\n", encoding="utf-8")
            data = repo_map.build_repo_map(root)
            self.assertEqual(data["file_count"], 0)


if __name__ == "__main__":
    unittest.main()
