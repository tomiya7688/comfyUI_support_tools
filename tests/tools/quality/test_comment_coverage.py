from __future__ import annotations

import ast
import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.quality import comment_coverage, quality_gate

REPO_ROOT = Path(__file__).resolve().parents[3]

# 規約を満たすcomment（関数用）
VALID_FUNCTION = """# {
# 責務: [ work: 値を返す ]
# 処理: [ 1: 値を作る ]
# 引数: [ value: 入力 ]
# 戻り値: [ result: 結果 ]
# }
def work(value):
    return value
"""


# {
# 責務: [ CommentCoverageTests: JSON-like comment coverage checkerの判定と集計を検証する ]
# フィールド: []
# 処理: [ 1: 判定の偽陽性・偽陰性を確認する, 2: 集計を確認する, 3: 対象範囲を確認する ]
# }
class CommentCoverageTests(unittest.TestCase):
    # {
    # 責務: [ test_valid_function_is_applied: 規約どおりのcomment付き関数を適用済みと判定する ]
    # 処理: [ 1: sourceを解析する, 2: 宣言の適用結果を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_valid_function_is_applied(self) -> None:
        result = comment_coverage.scan_source("a.py", VALID_FUNCTION)
        self.assertIsNone(result.error)
        self.assertEqual(len(result.declarations), 1)
        self.assertTrue(result.declarations[0].applied)

    # {
    # 責務: [ test_missing_comment_is_unapplied: commentが無い関数を未適用と判定する ]
    # 処理: [ 1: sourceを解析する, 2: 不足項目に区切り記号が含まれることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_missing_comment_is_unapplied(self) -> None:
        result = comment_coverage.scan_source("a.py", "def work():\n    return 1\n")
        item = result.declarations[0]
        self.assertFalse(item.applied)
        self.assertIn("# {", item.missing)

    # {
    # 責務: [ test_empty_arguments_and_return_are_applied: 引数・戻り値が空でも空配列で明示すれば適用済みと判定する ]
    # 処理: [ 1: 空配列のcommentを解析する, 2: 適用済みを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_empty_arguments_and_return_are_applied(self) -> None:
        source = """# {
# 責務: [ now: 固定値を返す ]
# 処理: [ 1: 固定値を返す ]
# 引数: []
# 戻り値: []
# }
def now():
    return 1
"""
        self.assertTrue(comment_coverage.scan_source("a.py", source).declarations[0].applied)

    # {
    # 責務: [ test_missing_argument_key_is_unapplied: 引数項目が無い関数を未適用と判定する ]
    # 処理: [ 1: 引数項目を省いたcommentを解析する, 2: 不足項目に引数が含まれることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_missing_argument_key_is_unapplied(self) -> None:
        source = """# {
# 責務: [ work: 値を返す ]
# 処理: [ 1: 値を返す ]
# 戻り値: [ result: 結果 ]
# }
def work(value):
    return value
"""
        item = comment_coverage.scan_source("a.py", source).declarations[0]
        self.assertEqual(item.missing, ("引数:",))

    # {
    # 責務: [ test_class_requires_fields_and_responsibility: classは責務とフィールドで適用済みと判定する ]
    # 処理: [ 1: フィールド付きclassを解析する, 2: フィールド無しclassを解析する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_class_requires_fields_and_responsibility(self) -> None:
        valid = """# {
# 責務: [ Box: 値を保持する ]
# フィールド: [ value: 値 ]
# }
class Box:
    pass
"""
        invalid = """# {
# 責務: [ Box: 値を保持する ]
# }
class Box:
    pass
"""
        self.assertTrue(comment_coverage.scan_source("a.py", valid).declarations[0].applied)
        self.assertEqual(
            comment_coverage.scan_source("a.py", invalid).declarations[0].missing,
            ("フィールド:",),
        )

    # {
    # 責務: [ test_kinds_and_async_and_nested_are_counted: class・method・async・入れ子functionを種別付きで数える ]
    # 処理: [ 1: 種別の混在sourceを解析する, 2: 件数と種別を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_kinds_and_async_and_nested_are_counted(self) -> None:
        source = """class A:
    def m(self):
        def inner():
            return 1
        return inner

    async def n(self):
        return 1


async def top():
    return 1
"""
        result = comment_coverage.scan_source("a.py", source)
        kinds = [(item.name, item.kind) for item in result.declarations]
        self.assertEqual(
            kinds,
            [
                ("A", "class"),
                ("m", "method"),
                ("inner", "function"),
                ("n", "method"),
                ("top", "function"),
            ],
        )

    # {
    # 責務: [ test_comment_above_decorator_is_applied: decoratorより上のcommentを適用済みと判定する ]
    # 処理: [ 1: decorator付きmethodを解析する, 2: 適用済みを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_comment_above_decorator_is_applied(self) -> None:
        source = """class A:
    # {
    # 責務: [ value: 値を返す ]
    # 処理: [ 1: 値を返す ]
    # 引数: []
    # 戻り値: [ result: 結果 ]
    # }
    @staticmethod
    def value():
        return 1
"""
        item = comment_coverage.scan_source("a.py", source).declarations[1]
        self.assertTrue(item.applied)
        self.assertEqual(item.kind, "method")

    # {
    # 責務: [ test_comment_between_decorator_and_def_is_unapplied: decoratorと宣言の間のcommentを未適用と判定する ]
    # 処理: [ 1: 間にcommentを置いたsourceを解析する, 2: 未適用を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_comment_between_decorator_and_def_is_unapplied(self) -> None:
        source = """class A:
    @staticmethod
    # {
    # 責務: [ value: 値を返す ]
    # 処理: [ 1: 値を返す ]
    # 引数: []
    # 戻り値: []
    # }
    def value():
        return 1
"""
        self.assertFalse(comment_coverage.scan_source("a.py", source).declarations[1].applied)

    # {
    # 責務: [ test_syntax_error_is_indeterminate: 構文エラーfileを判定不能として数える ]
    # 処理: [ 1: 壊れたsourceを解析する, 2: 宣言が0件で判定不能理由があることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_syntax_error_is_indeterminate(self) -> None:
        result = comment_coverage.scan_source("bad.py", "def broken(:\n")
        self.assertIsNotNone(result.error)
        self.assertEqual(result.declarations, ())
        summary = comment_coverage.summarize([result])
        self.assertEqual(summary.indeterminate, 1)
        self.assertEqual(summary.declarations, 0)

    # {
    # 責務: [ test_agrees_with_quality_gate_rule: 適用判定がQUA200の判定と一致することを確認する ]
    # 処理: [ 1: 代表sourceを解析する, 2: QUA200判定と適用判定を比べる ]
    # 引数: []
    # 戻り値: []
    # }
    def test_agrees_with_quality_gate_rule(self) -> None:
        sources = [
            VALID_FUNCTION,
            "def work():\n    return 1\n",
            "# {\n# 責務: [ w: x ]\n# 処理: [ 1: x ]\n# 引数: []\n# 戻り値: []\n# }\ndef w():\n    pass\n",
            "# {\n# 責務: [ w: x ]\n# 処理: [ 1: x ]\n# 引数: []\n# }\ndef w():\n    pass\n",
        ]
        for source in sources:
            lines = source.splitlines()
            node = next(
                item for item in ast.parse(source).body if isinstance(item, ast.FunctionDef)
            )
            expected = quality_gate._has_json_like_comment(lines, node)
            actual = comment_coverage.scan_source("a.py", source).declarations[0].applied
            self.assertEqual(actual, expected, source)

    # {
    # 責務: [ test_summary_counts_by_directory: 全体と先頭directory別の件数を集計する ]
    # 処理: [ 1: 2 directoryのresultを作る, 2: 合計と内訳を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_summary_counts_by_directory(self) -> None:
        results = [
            comment_coverage.scan_source("src/a.py", VALID_FUNCTION),
            comment_coverage.scan_source("src/b.py", "def work():\n    pass\n"),
            comment_coverage.scan_source("tests/c.py", VALID_FUNCTION),
            comment_coverage.scan_source("tests/d.py", "def broken(:\n"),
        ]
        summary = comment_coverage.summarize(results)
        self.assertEqual(summary.files, 4)
        self.assertEqual(summary.declarations, 3)
        self.assertEqual(summary.applied, 2)
        self.assertEqual(summary.unapplied, 1)
        self.assertEqual(summary.indeterminate, 1)
        self.assertEqual(summary.by_directory, {"src": (2, 1), "tests": (1, 1)})

    # {
    # 責務: [ test_scope_excludes_external_and_generated: 除外接頭辞と絞り込みの判定を検証する ]
    # 処理: [ 1: 対象・除外pathを判定する, 2: 絞り込みを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_scope_excludes_external_and_generated(self) -> None:
        in_scope = comment_coverage._in_scope
        self.assertTrue(in_scope("src/a.py", ()))
        self.assertFalse(in_scope("external/lib.py", ()))
        self.assertFalse(in_scope("licenses/x.py", ()))
        self.assertFalse(in_scope("doc/generated/g.py", ()))
        self.assertFalse(in_scope("vendor/v.py", ()))
        self.assertFalse(in_scope("src/a.txt", ()))
        self.assertTrue(in_scope("src/a.py", ("src/",)))
        self.assertFalse(in_scope("tests/a.py", ("src/",)))

    # {
    # 責務: [ test_tracked_files_are_in_repository_scope: 実リポジトリの対象一覧が除外規則を満たすことを確認する ]
    # 処理: [ 1: 対象一覧を取得する, 2: 除外接頭辞が含まれないことを確認する, 3: 自身のfileが含まれることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_tracked_files_are_in_repository_scope(self) -> None:
        files = comment_coverage.tracked_python_files(REPO_ROOT)
        self.assertIn("tools/quality/quality_gate.py", files)
        self.assertFalse(any(path.startswith(comment_coverage.EXCLUDED_PREFIXES) for path in files))

    # {
    # 責務: [ test_fail_on_unapplied_sets_exit_code: 強制指定時に未適用があれば終了codeを1にする ]
    # 処理: [ 1: 未適用fileを持つ一時git repoを作る, 2: 強制なしとありで終了codeを比べる ]
    # 引数: []
    # 戻り値: []
    # }
    def test_fail_on_unapplied_sets_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "m.py").write_text("def work():\n    pass\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "m.py"], cwd=root, check=True)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(comment_coverage.main(["--root", str(root)]), 0)
                self.assertEqual(
                    comment_coverage.main(["--root", str(root), "--fail-on-unapplied"]), 1
                )
