import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[3] / "tools" / "architecture"
sys.path.insert(0, str(MODULE_DIR))

import extensibility_check  # noqa: E402


# {
# 責務: [ _rules: 1つのソースを検査して規則IDの一覧を返す ]
# 処理: [ 1: scan_sourceで検査する, 2: 規則IDだけを並べる ]
# 引数: [ source: Pythonソース, path: 相対パス（既定は scripts/example.py） ]
# 戻り値: [ rules: 検出した規則IDの一覧 ]
# }
def _rules(source: str, path: str = "scripts/example.py") -> list[str]:
    return [item.rule for item in extensibility_check.scan_source(path, source)]


# {
# 責務: [ CentralListTests: モジュール直下の固定リスト検出を検査する ]
# フィールド: [ なし ]
# }
class CentralListTests(unittest.TestCase):
    # {
    # 責務: [ test_detects_module_level_dict_with_many_strings: 文字列の多いdictを検出する ]
    # 処理: [ 1: 6件のdictを含むソースを検査する, 2: XQG101 の検出を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_detects_module_level_dict_with_many_strings(self):
        entries = ", ".join(f'"k{index}": "v{index}"' for index in range(6))
        self.assertEqual(_rules(f"PARAMS = {{{entries}}}\n"), ["XQG101"])

    # {
    # 責務: [ test_ignores_small_module_level_list: 少数の固定リストを違反にしないことを確認する ]
    # 処理: [ 1: 2件のlistを検査する, 2: 違反が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ignores_small_module_level_list(self):
        self.assertEqual(_rules('NAMES = ["a", "b"]\n'), [])

    # {
    # 責務: [ test_detects_frozenset_wrapper: frozenset で包んだ固定リストを検出する ]
    # 処理: [ 1: frozenset({...}) を含むソースを検査する, 2: XQG101 の検出を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_detects_frozenset_wrapper(self):
        items = ", ".join(f'"item{index}"' for index in range(6))
        self.assertEqual(_rules(f"IDS = frozenset({{{items}}})\n"), ["XQG101"])

    # {
    # 責務: [ test_ignores_dunder_all: __all__ の名前一覧を違反にしないことを確認する ]
    # 処理: [ 1: 8件の __all__ を検査する, 2: 違反が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ignores_dunder_all(self):
        items = ", ".join(f'"name{index}"' for index in range(8))
        self.assertEqual(_rules(f"__all__ = [{items}]\n"), [])


# {
# 責務: [ CentralBranchTests: 文字列の if/elif 分岐の検出を検査する ]
# フィールド: [ なし ]
# }
class CentralBranchTests(unittest.TestCase):
    # {
    # 責務: [ test_detects_string_elif_chain: 文字列の elif 連鎖を検出する ]
    # 処理: [ 1: 3分岐の関数を検査する, 2: XQG102 の検出を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_detects_string_elif_chain(self):
        source = (
            "def pick(kind):\n"
            "    if kind == 'a':\n"
            "        return 1\n"
            "    elif kind == 'b':\n"
            "        return 2\n"
            "    elif kind == 'c':\n"
            "        return 3\n"
            "    return 0\n"
        )
        self.assertEqual(_rules(source), ["XQG102"])

    # {
    # 責務: [ test_ignores_short_chain: 短い分岐を違反にしないことを確認する ]
    # 処理: [ 1: 1分岐の関数を検査する, 2: 違反が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ignores_short_chain(self):
        source = "def pick(kind):\n    if kind == 'a':\n        return 1\n    return 0\n"
        self.assertEqual(_rules(source), [])

    # {
    # 責務: [ test_ignores_non_string_comparisons: 数値の分岐を違反にしないことを確認する ]
    # 処理: [ 1: 数値比較の3分岐を検査する, 2: 違反が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ignores_non_string_comparisons(self):
        source = (
            "def pick(count):\n"
            "    if count == 1:\n"
            "        return 1\n"
            "    elif count == 2:\n"
            "        return 2\n"
            "    elif count == 3:\n"
            "        return 3\n"
        )
        self.assertEqual(_rules(source), [])

    # {
    # 責務: [ test_nested_chain_in_multi_statement_else_is_inspected: else に文が複数ある時も内側の文字列分岐を検出することを確認する ]
    # 処理: [ 1: else の先頭に呼出しを置き、その後ろに3分岐の文字列 elif 連鎖を置いた関数を検査する, 2: XQG102 が1件検出されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_nested_chain_in_multi_statement_else_is_inspected(self):
        source = (
            "def pick(kind, ok):\n"
            "    if ok:\n"
            "        return 0\n"
            "    else:\n"
            "        log()\n"
            "        if kind == 'a':\n"
            "            return 1\n"
            "        elif kind == 'b':\n"
            "            return 2\n"
            "        elif kind == 'c':\n"
            "            return 3\n"
        )
        self.assertEqual(_rules(source), ["XQG102"])


# {
# 責務: [ UiExternalTests: UI層の外部処理の検出を検査する ]
# フィールド: [ なし ]
# }
class UiExternalTests(unittest.TestCase):
    # {
    # 責務: [ test_detects_subprocess_in_tab: tabsのsubprocess呼出しを検出する ]
    # 処理: [ 1: scripts/tabs の subprocess.run を検査する, 2: XQG201 の検出を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_detects_subprocess_in_tab(self):
        source = "import subprocess\nsubprocess.run(['ls'])\n"
        self.assertEqual(_rules(source, "scripts/tabs/example.py"), ["XQG201"])

    # {
    # 責務: [ test_detects_httpx_request_in_tab: tabsのhttpx通信を検出する ]
    # 処理: [ 1: scripts/tabs の httpx.get を検査する, 2: XQG201 の検出を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_detects_httpx_request_in_tab(self):
        source = "import httpx\nhttpx.get('http://example.invalid')\n"
        self.assertEqual(_rules(source, "scripts/tabs/example.py"), ["XQG201"])

    # {
    # 責務: [ test_ignores_external_call_outside_tabs: UI層以外の外部処理を対象外にする ]
    # 処理: [ 1: scripts/backend の subprocess.run を検査する, 2: 違反が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ignores_external_call_outside_tabs(self):
        source = "import subprocess\nsubprocess.run(['ls'])\n"
        self.assertEqual(_rules(source, "scripts/backend/example.py"), [])

    # {
    # 責務: [ test_ignores_non_http_httpx_helper_in_tab: 通信しない httpx の呼出しを違反にしない ]
    # 処理: [ 1: httpx.URL の生成を検査する, 2: 違反が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_ignores_non_http_httpx_helper_in_tab(self):
        source = "import httpx\nurl = httpx.URL('http://example.invalid')\n"
        self.assertEqual(_rules(source, "scripts/tabs/example.py"), [])


# {
# 責務: [ SizeTests: 行数による責務監査トリガーの検出を検査する ]
# フィールド: [ なし ]
# }
class SizeTests(unittest.TestCase):
    # {
    # 責務: [ test_detects_file_over_audit_lines: 1000行超のファイルを検出する ]
    # 処理: [ 1: 1001行のソースを検査する, 2: XQG301 の検出を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_detects_file_over_audit_lines(self):
        source = "\n".join(f"VALUE_{index} = {index}" for index in range(1001)) + "\n"
        self.assertEqual(_rules(source), ["XQG301"])

    # {
    # 責務: [ test_detects_class_over_audit_lines: 500行超のクラスを検出する ]
    # 処理: [ 1: 501行のクラスを検査する, 2: XQG302 の検出を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_detects_class_over_audit_lines(self):
        body = "\n".join(f"    value_{index} = {index}" for index in range(501))
        source = f"class Big:\n{body}\n"
        self.assertEqual(_rules(source), ["XQG302"])

    # {
    # 責務: [ test_size_audit_is_not_a_baseline_failure: 空の baseline で1001行のファイルが失敗にならず監査結果に出ることを確認する ]
    # 処理: [ 1: 1001行のファイルを一時リポジトリに置く, 2: 空の baseline で検査する, 3: 失敗が無く監査結果にXQG301があることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_size_audit_is_not_a_baseline_failure(self):
        source = "\n".join(f"VALUE_{index} = {index}" for index in range(1001)) + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts" / "big.py").write_text(source, encoding="utf-8")
            baseline_path = root / "empty_baseline.json"
            baseline_path.write_text(json.dumps({"allow": []}), encoding="utf-8")
            found, errors = extensibility_check.scan_repository(root, baseline_path)
        self.assertEqual(errors, [])
        self.assertEqual([item.rule for item in found], ["XQG301"])

    # {
    # 責務: [ test_clean_small_file_has_no_findings: 小さな正常なファイルで違反が出ないことを確認する ]
    # 処理: [ 1: 小さな関数を検査する, 2: 違反が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_clean_small_file_has_no_findings(self):
        source = "def add(left, right):\n    return left + right\n"
        self.assertEqual(_rules(source), [])


# {
# 責務: [ SyntaxErrorTests: 構文エラーの報告を検査する ]
# フィールド: [ なし ]
# }
class SyntaxErrorTests(unittest.TestCase):
    # {
    # 責務: [ test_reports_syntax_error_as_finding: 構文エラーを XQG000 として報告する ]
    # 処理: [ 1: 構文エラーのソースを検査する, 2: XQG000 の検出を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_reports_syntax_error_as_finding(self):
        self.assertEqual(_rules("def broken(:\n"), ["XQG000"])


# {
# 責務: [ BaselineTests: baseline による許容と失敗の判定を検査する ]
# フィールド: [ なし ]
# }
class BaselineTests(unittest.TestCase):
    # {
    # 責務: [ _write_repo: テスト用の小さなrepositoryを一時ディレクトリへ作る ]
    # 処理: [ 1: 与えたファイルを書く, 2: baselineがあれば書く ]
    # 引数: [ root: 一時ディレクトリ, files: 相対パスと本文, baseline: baseline辞書（無ければNone） ]
    # 戻り値: [ root: 作成したrepositoryのルート ]
    # }
    def _write_repo(self, root: Path, files: dict[str, str], baseline: dict | None) -> Path:
        for rel, text in files.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        baseline_path = root / "tools/architecture/extensibility_baseline.json"
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        if baseline is not None:
            baseline_path.write_text(json.dumps(baseline, ensure_ascii=False), encoding="utf-8")
        return root

    # {
    # 責務: [ _central_source: 固定リストの違反を1件含むソースを作る ]
    # 処理: [ 1: 6件のdictを組み立てる, 2: 代入文として返す ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ source: Pythonソース ]
    # }
    def _central_source(self) -> str:
        entries = ", ".join(f'"k{index}": "v{index}"' for index in range(6))
        return f"PARAMS = {{{entries}}}\n"

    # {
    # 責務: [ test_new_violation_without_baseline_fails: baseline が無い違反を失敗にする ]
    # 処理: [ 1: 違反を含むrepositoryを検査する, 2: 失敗と許容数0を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_new_violation_without_baseline_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._write_repo(
                Path(tmp), {"scripts/a.py": self._central_source()}, baseline=None
            )
            found, errors = extensibility_check.scan_repository(root)
            self.assertEqual([item.rule for item in found], ["XQG101"])
            self.assertEqual(len(errors), 1)
            self.assertIn("baseline allows 0", errors[0])

    # {
    # 責務: [ test_baselined_violation_passes_with_reason: 理由付きの許容は合格にする ]
    # 処理: [ 1: 許容付きbaselineで検査する, 2: 失敗が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_baselined_violation_passes_with_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = {
                "allow": [
                    {
                        "path": "scripts/a.py",
                        "rule": "XQG101",
                        "max_count": 1,
                        "reason": "既存の固定リスト。registry化は既存Issueで扱う",
                    }
                ]
            }
            root = self._write_repo(
                Path(tmp), {"scripts/a.py": self._central_source()}, baseline=baseline
            )
            _, errors = extensibility_check.scan_repository(root)
            self.assertEqual(errors, [])

    # {
    # 責務: [ test_baseline_without_reason_fails: 理由の無い許容を失敗にする ]
    # 処理: [ 1: 空白の理由で検査する, 2: 理由必須の失敗を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_baseline_without_reason_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = {
                "allow": [{"path": "scripts/a.py", "rule": "XQG101", "max_count": 1, "reason": " "}]
            }
            root = self._write_repo(
                Path(tmp), {"scripts/a.py": self._central_source()}, baseline=baseline
            )
            _, errors = extensibility_check.scan_repository(root)
            self.assertEqual(errors, ["scripts/a.py XQG101: baseline reason is required"])

    # {
    # 責務: [ test_reduced_violation_requires_baseline_update: 減った違反に baseline 更新を求める ]
    # 処理: [ 1: 許容2件・実際1件で検査する, 2: 減少の失敗を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_reduced_violation_requires_baseline_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            baseline = {
                "allow": [
                    {"path": "scripts/a.py", "rule": "XQG101", "max_count": 2, "reason": "既存"}
                ]
            }
            root = self._write_repo(
                Path(tmp), {"scripts/a.py": self._central_source()}, baseline=baseline
            )
            _, errors = extensibility_check.scan_repository(root)
            self.assertEqual(errors, ["scripts/a.py XQG101: baseline can be reduced from 2 to 1"])


# {
# 責務: [ ReportTests: 報告構造と main の出力を検査する ]
# フィールド: [ なし ]
# }
class ReportTests(unittest.TestCase):
    # {
    # 責務: [ test_build_report_has_counts_and_ok_flag: 合格時の報告構造を確認する ]
    # 処理: [ 1: 違反1件で報告を作る, 2: ok・件数・行番号を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_build_report_has_counts_and_ok_flag(self):
        found = [extensibility_check.Finding("scripts/a.py", 3, "XQG101", "fixture")]
        report = extensibility_check.build_report(found, [])
        self.assertTrue(report["ok"])
        self.assertEqual(report["counts_by_rule"], {"XQG101": 1})
        self.assertEqual(report["findings"][0]["line"], 3)

    # {
    # 責務: [ test_build_report_fails_with_errors: 失敗一覧がある時に ok を偽にする ]
    # 処理: [ 1: 失敗一覧付きで報告を作る, 2: ok が偽であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_build_report_fails_with_errors(self):
        report = extensibility_check.build_report([], ["scripts/a.py XQG101: x"])
        self.assertFalse(report["ok"])

    # {
    # 責務: [ test_main_json_mode_on_clean_repository: JSON出力の合格を確認する ]
    # 処理: [ 1: 違反の無い一時repositoryで main を --json 実行する, 2: 終了コードとok を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_main_json_mode_on_clean_repository(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts/a.py").write_text("x = 1\n", encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = extensibility_check.main(["--root", str(root), "--json"])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(output.getvalue())["ok"])


if __name__ == "__main__":
    unittest.main()
