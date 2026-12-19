from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.quality import quality_gate


# {
# 責務: [ QualityGateTests: incremental quality gateの主要ruleを検証する ]
# フィールド: []
# 処理: [ 1: comment ruleを検証する, 2: 例外ruleを検証する, 3: 1000行監査を検証する ]
# }
class QualityGateTests(unittest.TestCase):
    # {
    # 責務: [ test_accepts_json_like_comment_for_new_function: 必須comment付き新規functionを受理する ]
    # 処理: [ 1: sourceを作る, 2: scanする, 3: QUA200がないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_accepts_json_like_comment_for_new_function(self) -> None:
        source = """# {
# 責務: [ work: 値を返す ]
# 処理: [ 1: 値を返す ]
# 引数: []
# 戻り値: [ value: 値 ]
# }
def work():
    return 1
"""
        findings = quality_gate.scan_source("sample.py", source, ((1, 8),))
        self.assertFalse(any(item.rule == "QUA200" for item in findings))

    # {
    # 責務: [ test_rejects_new_bare_except: 新規bare exceptをerrorにする ]
    # 処理: [ 1: bare except sourceを作る, 2: scanする, 3: QUA210を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_rejects_new_bare_except(self) -> None:
        source = """# {
# 責務: [ work: 例外を処理する ]
# 処理: [ 1: 処理を実行する ]
# 引数: []
# 戻り値: []
# }
def work():
    try:
        return 1
    except:
        return 0
"""
        findings = quality_gate.scan_source("sample.py", source, ((1, 11),))
        self.assertTrue(any(item.rule == "QUA210" and item.severity == "E" for item in findings))

    # {
    # 責務: [ test_over_1000_lines_is_audit_not_error: 1000行超を禁止ではなく監査通知にする ]
    # 処理: [ 1: 1001行sourceを作る, 2: scanする, 3: QUA100の重大度を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_over_1000_lines_is_audit_not_error(self) -> None:
        source = "\n".join(["value = 1"] * 1001)
        findings = quality_gate.scan_source("large.py", source, ())
        audit = [item for item in findings if item.rule == "QUA100"]
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0].severity, "A")

    # {
    # 責務: [ _run_tool_source: 外部処理呼出しを含むfixture sourceを返す ]
    # 処理: [ 1: 指定の呼出し行を埋め込む, 2: sourceを返す ]
    # 引数: [ call: 呼出し行 ]
    # 戻り値: [ source: fixture source ]
    # }
    def _run_tool_source(self, call: str) -> str:
        return f"""# {{
# 責務: [ run_tool: 外部処理を呼ぶ ]
# 処理: [ 1: 外部処理を呼ぶ ]
# 引数: []
# 戻り値: []
# }}
def run_tool():
    {call}
"""

    # {
    # 責務: [ test_rejects_external_call_added_to_ui_layer: UI層の新規追加行の外部処理呼出しをerrorにする ]
    # 処理: [ 1: scripts/tabs/fake_tab.pyのsourceを作る, 2: 追加行範囲でscanする, 3: QUA300のErrorを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_rejects_external_call_added_to_ui_layer(self) -> None:
        source = self._run_tool_source('subprocess.run(["echo", "ok"], check=False)')
        findings = quality_gate.scan_source("scripts/tabs/fake_tab.py", source, ((1, 8),))
        hits = [item for item in findings if item.rule == "QUA300"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].severity, "E")

    # {
    # 責務: [ test_detects_each_listed_external_call: 列挙した外部処理呼出しをすべて検出する ]
    # 処理: [ 1: 呼出しごとにsourceを作る, 2: UI層の追加行でscanする, 3: 各呼出しのQUA300を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_detects_each_listed_external_call(self) -> None:
        calls = [
            'requests.get("https://example.invalid")',
            'urllib.request.urlopen("https://example.invalid")',
            'httpx.post("https://example.invalid")',
            'os.remove("data.txt")',
            'shutil.rmtree("cache")',
            'os.system("echo ok")',
        ]
        for call in calls:
            with self.subTest(call=call):
                source = self._run_tool_source(call)
                findings = quality_gate.scan_source("scripts/tabs/fake_tab.py", source, ((1, 8),))
                self.assertTrue(any(item.rule == "QUA300" for item in findings))

    # {
    # 責務: [ test_allows_external_call_outside_ui_layer_or_added_lines: UI層外と追加行外の同一呼出しを除外する ]
    # 処理: [ 1: processing層のsourceでscanする, 2: UI層でも追加行外としてscanする, 3: QUA300がないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_allows_external_call_outside_ui_layer_or_added_lines(self) -> None:
        source = self._run_tool_source('subprocess.run(["echo", "ok"], check=False)')
        processing = quality_gate.scan_source(
            "scripts/processing/fake_processing.py", source, ((1, 8),)
        )
        outside_range = quality_gate.scan_source("scripts/tabs/fake_tab.py", source, ())
        self.assertFalse(any(item.rule == "QUA300" for item in processing))
        self.assertFalse(any(item.rule == "QUA300" for item in outside_range))

    # {
    # 責務: [ test_ignores_non_network_httpx_call_in_ui_layer: 通信しないhttpx呼出しをQUA300の対象外にする ]
    # 処理: [ 1: httpx.URLを含むsourceを作る, 2: UI層の追加行でscanする, 3: QUA300がないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_ignores_non_network_httpx_call_in_ui_layer(self) -> None:
        source = self._run_tool_source('httpx.URL("https://example.invalid")')
        findings = quality_gate.scan_source("scripts/tabs/fake_tab.py", source, ((1, 8),))
        self.assertFalse(any(item.rule == "QUA300" for item in findings))

    # {
    # 責務: [ test_detects_external_call_in_ui_layer_with_mixed_path_spelling: 表記ゆれのUI層パスでもQUA300を検出する ]
    # 処理: [ 1: 区切りと大文字小文字を変えたパスでscanする, 2: 追加行の外部処理呼出しを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_detects_external_call_in_ui_layer_with_mixed_path_spelling(self) -> None:
        source = self._run_tool_source('subprocess.run(["echo", "ok"], check=False)')
        findings = quality_gate.scan_source("Scripts\\tabs\\fake_tab.py", source, ((1, 8),))
        self.assertTrue(any(item.rule == "QUA300" for item in findings))

    # {
    # 責務: [ test_hunk_re_matches_git_hunk_header: gitのhunkヘッダを正規表現が解析できることを確認する ]
    # 処理: [ 1: 増減ありのhunkヘッダを解析する, 2: 行数省略のhunkヘッダを解析する, 3: 開始行と行数を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_hunk_re_matches_git_hunk_header(self) -> None:
        match = quality_gate.HUNK_RE.match("@@ -1,2 +5,3 @@ def work():")
        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual(match.group(1), "5")
        self.assertEqual(match.group(2), "3")

        match = quality_gate.HUNK_RE.match("@@ -0,0 +1 @@")
        self.assertIsNotNone(match)
        assert match is not None
        self.assertEqual(match.group(1), "1")
        self.assertIsNone(match.group(2))

    # {
    # 責務: [ test_added_line_ranges_reads_real_git_diff: 実gitの差分から追加行rangeを取得できることを確認する ]
    # 処理: [ 1: 一時gitリポジトリを作る, 2: 3行のfileをcommitする, 3: 1行置換と末尾追加をする, 4: 追加行rangeを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_added_line_ranges_reads_real_git_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "sample.py"

            # {
            # 責務: [ git: 一時リポジトリでgitコマンドを実行する ]
            # 処理: [ 1: 一時ディレクトリをcwdにしてgitを実行する, 2: 失敗時は例外にする ]
            # 引数: [ args: gitへ渡す引数 ]
            # 戻り値: []
            # }
            def git(*args: str) -> None:
                subprocess.run(
                    ["git", *args],
                    cwd=root,
                    check=True,
                    capture_output=True,
                    text=True,
                )

            git("init", "-q")
            git("config", "user.name", "quality-gate-test")
            git("config", "user.email", "quality-gate-test@example.invalid")
            target.write_text("a\nb\nc\n", encoding="utf-8")
            git("add", "sample.py")
            git("commit", "-q", "-m", "base")

            # 2行目を置換し、末尾へ4行目を追加する
            target.write_text("a\nB\nc\nd\n", encoding="utf-8")
            ranges = quality_gate._added_line_ranges(
                root,
                "sample.py",
                "HEAD",
                is_new=False,
                line_count=4,
            )
            self.assertEqual(ranges, ((2, 2), (4, 4)))


if __name__ == "__main__":
    unittest.main()
