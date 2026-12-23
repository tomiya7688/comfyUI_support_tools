import sys
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[3] / "tools" / "architecture"
sys.path.insert(0, str(MODULE_DIR))

import extensibility_check  # noqa: E402
import extensibility_diff  # noqa: E402

# 1つのファイルへ2行追加する unified diff（hunk は新ファイルの2行目から始まり、追加行は4行目と5行目）
SINGLE_HUNK = """\
diff --git a/scripts/tabs/sample.py b/scripts/tabs/sample.py
index 1111111..2222222 100644
--- a/scripts/tabs/sample.py
+++ b/scripts/tabs/sample.py
@@ -2,3 +2,5 @@ a = 1
 b = 2
 c = 3
+d = 4
+e = 5
 f = 6
"""


# {
# 責務: [ _scan_and_diff: ソースを検査し、差分の追加行で評価した結果を返す ]
# 処理: [ 1: scan_sourceで検査する, 2: 差分の追加行を解析する, 3: 追加行で評価する ]
# 引数: [ path: 相対パス, source: 新ファイルの全文, diff_text: unified diff ]
# 戻り値: [ result: (差し戻し対象, 分割レビュー対象) の組 ]
# }
def _scan_and_diff(path: str, source: str, diff_text: str):
    found = extensibility_check.scan_source(path, source)
    added = extensibility_diff.parse_added_lines(diff_text)
    return extensibility_diff.evaluate_diff(found, added)


# {
# 責務: [ ParseAddedLinesTests: unified diff から追加行番号を抽出する処理を検査する ]
# フィールド: [ なし ]
# }
class ParseAddedLinesTests(unittest.TestCase):
    # {
    # 責務: [ test_single_hunk_numbers_new_lines: 1つのhunkで新ファイルの行番号を数える ]
    # 処理: [ 1: 追加行を解析する, 2: 文脈行と削除行を飛ばして行番号を比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_single_hunk_numbers_new_lines(self):
        added = extensibility_diff.parse_added_lines(SINGLE_HUNK)
        self.assertEqual(added, {"scripts/tabs/sample.py": {4, 5}})

    # {
    # 責務: [ test_deleted_lines_do_not_shift_numbers: 削除行が新ファイルの行番号を動かさないことを検査する ]
    # 処理: [ 1: 削除行を含む hunk を解析する, 2: 追加行の番号を比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_deleted_lines_do_not_shift_numbers(self):
        diff_text = (
            "--- a/scripts/x.py\n+++ b/scripts/x.py\n@@ -1,3 +1,2 @@\n-old1\n-old2\n keep\n+new\n"
        )
        added = extensibility_diff.parse_added_lines(diff_text)
        self.assertEqual(added, {"scripts/x.py": {2}})

    # {
    # 責務: [ test_content_resembling_header_is_not_a_header: 追加行が+++に見えても見出しにしないことを検査する ]
    # 処理: [ 1: 内容が+++で始まる追加行を含むhunkを解析する, 2: 対象パスが変わらないことを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_content_resembling_header_is_not_a_header(self):
        diff_text = (
            "--- a/scripts/a.py\n"
            "+++ b/scripts/a.py\n"
            "@@ -1,1 +1,2 @@\n"
            " base = 1\n"
            "++++ b/scripts/other.py\n"
        )
        added = extensibility_diff.parse_added_lines(diff_text)
        self.assertEqual(added, {"scripts/a.py": {2}})

    # {
    # 責務: [ test_deleted_file_is_not_listed: 削除されたファイルを対象に含めないことを検査する ]
    # 処理: [ 1: +++ /dev/null を含む diff を解析する, 2: 結果が空であることを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_deleted_file_is_not_listed(self):
        diff_text = "--- a/scripts/gone.py\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-a = 1\n-b = 2\n"
        self.assertEqual(extensibility_diff.parse_added_lines(diff_text), {})

    # {
    # 責務: [ test_quoted_non_ascii_path_is_unquoted: 非ASCIIを含む引用付きパスを元の名前へ戻すことを検査する ]
    # 処理: [ 1: git が8進エスケープで出力した +++ 行を解析する, 2: 対象パスが元の日本語名と一致することを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_quoted_non_ascii_path_is_unquoted(self):
        diff_text = (
            '--- "a/scripts/tabs/\\346\\227\\245\\346\\234\\254\\350\\252\\236.py"\n'
            '+++ "b/scripts/tabs/\\346\\227\\245\\346\\234\\254\\350\\252\\236.py"\n'
            "@@ -1,1 +1,2 @@\n"
            " import subprocess\n"
            "+subprocess.run(['ls'])\n"
        )
        added = extensibility_diff.parse_added_lines(diff_text)
        self.assertEqual(added, {"scripts/tabs/日本語.py": {2}})

    # {
    # 責務: [ test_quoted_path_escapes_are_decoded: 引用符と円記号のエスケープを元の文字へ戻すことを検査する ]
    # 処理: [ 1: 引用符と円記号をエスケープした +++ 行を解析する, 2: 復元されたパスを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_quoted_path_escapes_are_decoded(self):
        diff_text = '+++ "b/scripts/a\\"b\\\\c.py"\n@@ -0,0 +1,1 @@\n+x = 1\n'
        added = extensibility_diff.parse_added_lines(diff_text)
        self.assertEqual(added, {'scripts/a"b\\c.py': {1}})

    # {
    # 責務: [ test_unicode_line_separator_does_not_split_record: 文字列中のU+2028で差分の1レコードが分かれないことを検査する ]
    # 処理: [ 1: 追加行にU+2028を含む hunk を解析する, 2: 後続の追加行の行番号が崩れないことを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_unicode_line_separator_does_not_split_record(self):
        diff_text = (
            "--- a/scripts/x.py\n"
            "+++ b/scripts/x.py\n"
            "@@ -1,1 +1,3 @@\n"
            " base = 1\n"
            '+x = "a\u2028b"\n'
            "+y = 2\n"
        )
        added = extensibility_diff.parse_added_lines(diff_text)
        self.assertEqual(added, {"scripts/x.py": {2, 3}})


# {
# 責務: [ EvaluateDiffTests: 追加行に基づく差し戻しと監査の判定を検査する ]
# フィールド: [ なし ]
# }
class EvaluateDiffTests(unittest.TestCase):
    # {
    # 責務: [ test_ui_external_call_on_added_line_blocks: UI層で追加した外部処理呼出しを差し戻すことを検査する ]
    # 処理: [ 1: 追加行に subprocess 呼出しを含む差分を評価する, 2: 差し戻し規則が XQG201 であることを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_ui_external_call_on_added_line_blocks(self):
        source = "import subprocess\nx = 1\nsubprocess.run(['ls'])\n"
        diff_text = (
            "--- a/scripts/tabs/t.py\n"
            "+++ b/scripts/tabs/t.py\n"
            "@@ -1,1 +1,3 @@\n"
            " import subprocess\n"
            "+x = 1\n"
            "+subprocess.run(['ls'])\n"
        )
        blocking, audit = _scan_and_diff("scripts/tabs/t.py", source, diff_text)
        self.assertEqual([item.rule for item in blocking], ["XQG201"])
        self.assertEqual(audit, [])

    # {
    # 責務: [ test_quoted_non_ascii_path_blocks_added_call: 引用付きの非ASCIIパスでも追加行の外部呼出しを差し戻すことを検査する ]
    # 処理: [ 1: 日本語名のUI層ファイルへ subprocess 呼出しを追加する差分を評価する, 2: 差し戻し規則が XQG201 であることを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_quoted_non_ascii_path_blocks_added_call(self):
        source = "import subprocess\nname = 1\nsubprocess.run(['ls'])\n"
        diff_text = (
            '--- "a/scripts/tabs/\\346\\227\\245\\346\\234\\254\\350\\252\\236.py"\n'
            '+++ "b/scripts/tabs/\\346\\227\\245\\346\\234\\254\\350\\252\\236.py"\n'
            "@@ -1,1 +1,3 @@\n"
            " import subprocess\n"
            "+name = 1\n"
            "+subprocess.run(['ls'])\n"
        )
        blocking, _ = _scan_and_diff("scripts/tabs/日本語.py", source, diff_text)
        self.assertEqual([item.rule for item in blocking], ["XQG201"])

    # {
    # 責務: [ test_existing_violation_on_unchanged_line_does_not_block: 既存違反の行を変えなければ差し戻さないことを検査する ]
    # 処理: [ 1: 既存の subprocess 呼出し行を含むが追加行ではない差分を評価する, 2: 差し戻しが空であることを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_existing_violation_on_unchanged_line_does_not_block(self):
        source = "import subprocess\nsubprocess.run(['ls'])\nnew = 2\n"
        diff_text = (
            "--- a/scripts/tabs/t.py\n"
            "+++ b/scripts/tabs/t.py\n"
            "@@ -1,2 +1,3 @@\n"
            " import subprocess\n"
            " subprocess.run(['ls'])\n"
            "+new = 2\n"
        )
        blocking, _ = _scan_and_diff("scripts/tabs/t.py", source, diff_text)
        self.assertEqual(blocking, [])

    # {
    # 責務: [ test_syntax_error_blocks_when_file_touched: 構文エラーのファイルへ触れたら差し戻すことを検査する ]
    # 処理: [ 1: 構文エラーの新ファイルを差分で評価する, 2: XQG000 が差し戻しに入ることを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_syntax_error_blocks_when_file_touched(self):
        source = "def broken(:\n"
        diff_text = "--- a/scripts/bad.py\n+++ b/scripts/bad.py\n@@ -0,0 +1,1 @@\n+def broken(:\n"
        blocking, _ = _scan_and_diff("scripts/bad.py", source, diff_text)
        self.assertEqual([item.rule for item in blocking], ["XQG000"])

    # {
    # 責務: [ test_large_file_touched_requires_audit: 1000行超のファイルへ触れると分割レビューを要求することを検査する ]
    # 処理: [ 1: 1001行のファイルの1行を追加する差分を評価する, 2: 監査対象が XQG301 であることを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_large_file_touched_requires_audit(self):
        source = "x = 1\n" * 1001
        diff_text = "--- a/scripts/big.py\n+++ b/scripts/big.py\n@@ -1,0 +1,1 @@\n+x = 1\n"
        blocking, audit = _scan_and_diff("scripts/big.py", source, diff_text)
        self.assertEqual(blocking, [])
        self.assertEqual([item.rule for item in audit], ["XQG301"])

    # {
    # 責務: [ test_large_file_untouched_is_not_audited: 触れていない大きいファイルを監査対象にしないことを検査する ]
    # 処理: [ 1: 1001行のファイルを別ファイルの差分で評価する, 2: 監査対象が空であることを比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_large_file_untouched_is_not_audited(self):
        source = "x = 1\n" * 1001
        diff_text = "--- a/scripts/other.py\n+++ b/scripts/other.py\n@@ -0,0 +1,1 @@\n+y = 2\n"
        _, audit = _scan_and_diff("scripts/big.py", source, diff_text)
        self.assertEqual(audit, [])


# {
# 責務: [ BuildDiffReportTests: 差分評価の報告構造を検査する ]
# フィールド: [ なし ]
# }
class BuildDiffReportTests(unittest.TestCase):
    # {
    # 責務: [ test_report_fails_only_on_blocking: 差し戻しがある時だけ失敗になることを検査する ]
    # 処理: [ 1: 差し戻しなしで報告を作る, 2: 差し戻しありで報告を作る, 3: ok と件数を比べる ]
    # 引数: [ なし ]
    # 戻り値: [ なし ]
    # }
    def test_report_fails_only_on_blocking(self):
        audit_item = extensibility_check.Finding("scripts/big.py", 1, "XQG301", "ファイル 1001 行")
        passed = extensibility_diff.build_diff_report([], [audit_item])
        self.assertTrue(passed["ok"])
        self.assertEqual(passed["audit_count"], 1)
        block_item = extensibility_check.Finding(
            "scripts/tabs/t.py", 3, "XQG201", "UI層で subprocess.run を直接呼出し"
        )
        failed = extensibility_diff.build_diff_report([block_item], [])
        self.assertFalse(failed["ok"])
        self.assertEqual(failed["blocking_count"], 1)
        self.assertEqual(failed["counts_by_rule"], {"XQG201": 1})
        self.assertEqual(failed["blocking"][0]["path"], "scripts/tabs/t.py")


if __name__ == "__main__":
    unittest.main()
