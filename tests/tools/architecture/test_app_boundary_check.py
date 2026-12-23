import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

MODULE_DIR = Path(__file__).parents[3] / "tools" / "architecture"
sys.path.insert(0, str(MODULE_DIR))

import app_boundary_check  # noqa: E402


# {
# 責務: [ AppBoundaryCheckTests: アプリ境界の検査で、外部への依存や起動方法の違反を検出し、許可された形を通すことを検証する ]
# フィールド: [ ]
# }
class AppBoundaryCheckTests(unittest.TestCase):
    # {
    # 責務: [ test_detects_external_import: 境界の外からの import が検出されることを確認する ]
    # 処理: [ 1: 外部 import を含むソースを用意する, 2: 検査を実行する, 3: 違反として検出されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_detects_external_import(self):
        violations = app_boundary_check.scan_source("scripts/example.py", "import nuno.worker\n")
        self.assertEqual([item.rule for item in violations], ["ARCH001"])

    # {
    # 責務: [ test_detects_sys_executable_script_launch: sys.executable によるスクリプト起動が検出されることを確認する ]
    # 処理: [ 1: 該当の起動を含むソースを用意する, 2: 検査を実行する, 3: 違反として検出されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_detects_sys_executable_script_launch(self):
        source = "import subprocess, sys\nsubprocess.Popen([sys.executable, 'other.py'])\n"
        rules = [
            item.rule for item in app_boundary_check.scan_source("scripts/tabs/example.py", source)
        ]
        self.assertIn("ARCH002", rules)
        self.assertIn("ARCH004", rules)

    # {
    # 責務: [ test_detects_path_python: PATH 上の python を直接呼ぶ起動が検出されることを確認する ]
    # 処理: [ 1: PATH の python 呼び出しを含むソースを用意する, 2: 検査を実行する, 3: 違反として検出されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_detects_path_python(self):
        source = (
            "import shutil, subprocess\nshutil.which('python')\nsubprocess.run(['py', 'tool.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/example.py", source)]
        self.assertEqual(rules.count("ARCH003"), 2)

    # {
    # 責務: [ test_allows_packaged_exe_and_http_client: 同梱の実行ファイルと HTTP クライアントの利用は許可されることを確認する ]
    # 処理: [ 1: 許可される呼び出しを含むソースを用意する, 2: 検査を実行する, 3: 違反にならないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_allows_packaged_exe_and_http_client(self):
        source = "import subprocess\nimport requests\nsubprocess.Popen(['OtherService.exe', '--port', '8188'])\nrequests.get('http://127.0.0.1:8188/health')\n"
        self.assertEqual(app_boundary_check.scan_source("scripts/example.py", source), [])


# {
#   責務: [AppBoundaryTaintTests: venv や実行環境の Python のパスを追う規則（ARCH005）の検証をまとめる]
#   フィールド: [なし: 各testで入力のソースを作る]
# }
class AppBoundaryTaintTests(unittest.TestCase):
    # {
    #   責務: [test_detects_venv_python_used_as_executable: venv_python の結果を実行ファイルにする起動をARCH005にすることを検証する]
    #   処理: [venv_python の結果を変数に入れて subprocess.Popen に渡し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_detects_venv_python_used_as_executable(self):
        # Issue #446 の NG 例1: venv_python の結果を実行ファイルにする
        source = (
            "import subprocess\n"
            "from pathlib import Path\n"
            "python = venv_python(path)\n"
            "script = path / 'launch.py'\n"
            "subprocess.Popen([str(python), str(script)])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_detects_python_exe_path_variable: Scripts/python.exe のパスを組み立てて実行する起動をARCH005にすることを検証する]
    #   処理: [Path で Scripts/python.exe を作って subprocess.run に渡し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_detects_python_exe_path_variable(self):
        # Issue #446 の NG 例2: Scripts/python.exe を組み立てて実行する
        source = (
            "import subprocess\n"
            "python = Path(root) / 'Scripts/python.exe'\n"
            "subprocess.run([str(python), 'tool.py'])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_detects_venv_python_through_helper_call: #129 の現行パターン（組み立て関数へ渡して起動）を1件として検出することを検証する]
    #   処理: [venv_python の結果を組み立て関数へ渡し、その戻り値を起動するパターンで、ARCH005が1件だけ出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_detects_venv_python_through_helper_call(self):
        # #129 の現行パターン: venv の Python を起動用の組み立て関数へ渡す
        source = (
            "import subprocess\n"
            "python_path = venv_python(RUNTIME_DIR / 'venv')\n"
            "launch_py = RUNTIME_DIR / 'launch.py'\n"
            "cmd = build_launch_command(str(python_path), str(launch_py), flags)\n"
            "subprocess.Popen(cmd)\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_allows_packaged_executable_helper_and_plain_messages: パッケージ済みの実行ファイルと、メッセージ文字列を誤検出しないことを検証する]
    #   処理: [実行ファイルを起動する行と、python.exe を含むメッセージを書いたソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_allows_packaged_executable_helper_and_plain_messages(self):
        # OK 例: パッケージ済みの実行ファイル、メッセージ文字列
        source = (
            "import subprocess\n"
            "exe = packaged_executable('Touka')\n"
            "subprocess.Popen([str(exe), '--port', '8188'])\n"
            "message = 'python.exe が見つかりません'\n"
            "log(message)\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_detects_inline_python_path_argument: 起動の引数に Python のパスを直接書いた場合も検出することを検証する]
    #   処理: [venv_python(...) を起動の引数に直接入れたソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_detects_inline_python_path_argument(self):
        source = "import subprocess\nsubprocess.Popen([str(venv_python(root)), 'other.py'])\n"
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_scope_does_not_leak_between_functions: 別の関数の同名変数（安全な実行ファイル）を誤検出しないことを検証する]
    #   処理: [一方の関数で venv_python、もう一方で packaged_executable を同名の変数に入れ、安全な方の起動だけが対象外になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_scope_does_not_leak_between_functions(self):
        source = (
            "import subprocess\n"
            "def first(root):\n"
            "    python = venv_python(root)\n"
            "    return python\n"
            "def second():\n"
            "    python = packaged_executable('Touka')\n"
            "    subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_alias_of_venv_python_is_detected: 変数に入れた危険なパスを、容器（リスト）経由で起動しても検出することを検証する]
    #   処理: [venv_python の結果から作ったリストを変数に入れ、それを起動に渡すソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_alias_of_venv_python_is_detected(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "cmd = [str(python), 'other.py']\n"
            "subprocess.Popen(cmd)\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_nested_source_in_container_is_detected: 容器の中に venv_python を入れて代入し、起動しても検出することを検証する]
    #   処理: [cmd にリストで venv_python を入れて Popen(cmd) するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_nested_source_in_container_is_detected(self):
        source = (
            "import subprocess\ncmd = [str(venv_python(root)), 'other.py']\nsubprocess.Popen(cmd)\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_conditional_safe_reassignment_keeps_taint: 条件分岐の中で安全な値へ入れ替えても、危険が残ることを検証する]
    #   処理: [venv_python の後に if の中で packaged_executable を代入して起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_conditional_safe_reassignment_keeps_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "if use_packaged:\n"
            "    python = packaged_executable('Touka')\n"
            "subprocess.Popen([str(python), 'other.py'])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_path_built_from_components_is_detected: 'bin' / 'python' のように部品に分けて組み立てたパスを検出することを検証する]
    #   処理: [Path(root) / 'bin' / 'python' を変数に入れて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_path_built_from_components_is_detected(self):
        source = (
            "import subprocess\n"
            "python = Path(root) / 'bin' / 'python'\n"
            "subprocess.Popen([str(python), 'other.py'])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_fstring_path_is_detected: f-string で組み立てた venv の Python のパスを検出することを検証する]
    #   処理: [f"{root}/bin/python" を変数に入れて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_fstring_path_is_detected(self):
        source = (
            "import subprocess\n"
            "python = f'{root}/bin/python'\n"
            "subprocess.Popen([python, 'other.py'])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_same_line_assignment_then_launch_is_detected: 同じ行で「代入; 起動」と書いた場合も検出することを検証する]
    #   処理: [venv_python の代入と起動を1行に書いたソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_same_line_assignment_then_launch_is_detected(self):
        source = "import subprocess\npython = venv_python(root); subprocess.Popen([str(python), 'other.py'])\n"
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_conditional_expression_keeps_taint: 条件式で venv の Python を選んで起動する場合も検出することを検証する]
    #   処理: [条件式の一方の枝に venv_python を入れて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_conditional_expression_keeps_taint(self):
        source = (
            "import subprocess\n"
            "executable = pythonw if pythonw.is_file() else venv_python(root)\n"
            "command = [str(executable), 'run.py']\n"
            "subprocess.Popen(command)\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_formatted_message_is_not_a_python_path: python.exe を文中に含むメッセージを、Python のパスとして誤検出しないことを検証する]
    #   処理: [python.exe と書いた整形済みのメッセージを、パッケージ済みの実行ファイルに渡すソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_formatted_message_is_not_a_python_path(self):
        source = (
            "import subprocess\n"
            "message = f'python.exe was not found in {root}'\n"
            "subprocess.run([packaged_executable('Touka'), '--message', message])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_python_exe_component_is_detected: パスの部品として python.exe を組み立てた場合を検出することを検証する]
    #   処理: [Path(root) / 'python.exe' を変数に入れて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_python_exe_component_is_detected(self):
        source = (
            "import subprocess\n"
            "python = Path(root) / 'python.exe'\n"
            "subprocess.run([str(python), 'tool.py'])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_windows_separator_path_is_detected: Windows の区切り（\）で書いた Scripts\python.exe を検出することを検証する]
    #   処理: [Path(root) / r'Scripts\python.exe' を変数に入れて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_windows_separator_path_is_detected(self):
        source = (
            "import subprocess\n"
            "python = Path(root) / r'Scripts\\python.exe'\n"
            "subprocess.Popen([str(python), 'other.py'])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_literal_interpreter_path_in_launch_is_detected: 別アプリの venv の Python を、文字列で直接書いて起動した場合も検出することを検証する]
    #   処理: ['/opt/other/venv/bin/python' を起動の引数に直接書いたソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_literal_interpreter_path_in_launch_is_detected(self):
        source = "import subprocess\nsubprocess.Popen(['/opt/other/venv/bin/python', 'other.py'])\n"
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_similar_names_are_not_python_paths: python-helper や python.exe.config のような別の名前を、Python のパスとして誤検出しないことを検証する]
    #   処理: [bin/python-helper と python.exe.config を起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_similar_names_are_not_python_paths(self):
        source = (
            "import subprocess\n"
            "helper = Path(root) / 'bin' / 'python-helper'\n"
            "config = Path(root) / 'python.exe.config'\n"
            "subprocess.Popen([str(helper)])\n"
            "subprocess.Popen([str(config)])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_windowed_and_versioned_interpreters_are_detected: pythonw.exe や bin/python3 のような名前の Python も検出することを検証する]
    #   処理: [Scripts/pythonw.exe と bin/python3 を起動するソースを解析し、ARCH005が2件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_windowed_and_versioned_interpreters_are_detected(self):
        source = (
            "import subprocess\n"
            "windowed = Path(root) / 'Scripts' / 'pythonw.exe'\n"
            "versioned = Path(root) / 'bin' / 'python3'\n"
            "subprocess.Popen([str(windowed), 'other.py'])\n"
            "subprocess.Popen([str(versioned), 'other.py'])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005", "ARCH005"])

    # {
    #   責務: [test_predicate_result_is_not_a_python_path: パスを調べた真偽値（is_file()）を、パスとして誤検出しないことを検証する]
    #   処理: [Scripts/python.exe の存在を調べた結果を、パッケージ済みの実行ファイルに文字列で渡すソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_predicate_result_is_not_a_python_path(self):
        source = (
            "import subprocess\n"
            "available = (Path(root) / 'Scripts/python.exe').is_file()\n"
            "subprocess.run([packaged_executable('Touka'), '--available', str(available)])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_path_normalization_keeps_taint: 危険なパスを resolve() などで正規化した後も、危険として追うことを検証する]
    #   処理: [venv_python の結果を resolve() して変数に入れ、起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_path_normalization_keeps_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "executable = python.resolve()\n"
            "subprocess.Popen([str(executable), 'other.py'])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])


# {
#   責務: [AppBoundaryGateTests: 境界チェックの入口 main() を一時ツリーで実行し、#129 の現行パターンで gate が失敗し、修正後のパターンで通ることを検証する]
#   フィールド: []
# }
class AppBoundaryGateTests(unittest.TestCase):
    # #129 の現行パターン（venv の Python と launch スクリプトを build_launch_command で組み立てて Popen する）
    CURRENT_PATTERN = (
        "import subprocess\n"
        "from ..runtime_python import venv_python\n"
        "\n"
        "class EmbeddedStart:\n"
        "    def start(self):\n"
        "        python_path = venv_python(RUNTIME_DIR / 'venv')\n"
        "        launch_py = RUNTIME_DIR / self.launch_spec.launch_script_name\n"
        "        cmd = build_launch_command(str(python_path), str(launch_py), flags)\n"
        "        with self._lifecycle_lock:\n"
        "            proc = subprocess.Popen(cmd, cwd=str(RUNTIME_DIR))\n"
    )
    # #129 修正後の想定パターン（パッケージ済みの実行ファイルを起動する）
    PACKAGED_PATTERN = (
        "import subprocess\n"
        "from ..subapp_runtime import packaged_executable\n"
        "\n"
        "class EmbeddedStart:\n"
        "    def start(self):\n"
        "        exe = packaged_executable('Touka')\n"
        "        with self._lifecycle_lock:\n"
        "            proc = subprocess.Popen([str(exe), '--port', '8188'])\n"
    )

    # {
    #   責務: [_run_gate: 一時ツリーに起動ファイルを置き、空の baseline で main() を実行して終了コードと出力を返す]
    #   処理: [1: 一時ディレクトリに scripts/backend/embedded_start_webui.py と空の baseline を書く, 2: main() を標準出力を捕捉して実行する, 3: 終了コードと出力を返す]
    #   引数: [source: 起動ファイルの本文]
    #   戻り値: [tuple[int, str]: main() の終了コードと標準出力]
    # }
    def _run_gate(self, source):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "scripts" / "backend" / "embedded_start_webui.py"
            target.parent.mkdir(parents=True)
            target.write_text(source, encoding="utf-8")
            baseline = root / "empty_baseline.json"
            baseline.write_text('{"allow": []}\n', encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = app_boundary_check.main(["--root", str(root), "--baseline", str(baseline)])
            return code, output.getvalue()

    # {
    #   責務: [test_gate_fails_on_current_embedded_start_pattern: #129 の現行パターンを空の baseline で検出し、gate が失敗することを検証する]
    #   処理: [現行パターンのファイルで _run_gate を実行し、終了コードが 1、出力に該当ファイルの ARCH005 があることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_gate_fails_on_current_embedded_start_pattern(self):
        code, output = self._run_gate(self.CURRENT_PATTERN)
        self.assertEqual(code, 1)
        self.assertIn("[ARCH005] scripts/backend/embedded_start_webui.py:", output)
        self.assertIn("FAIL: scripts/backend/embedded_start_webui.py ARCH005", output)

    # {
    #   責務: [test_gate_passes_on_packaged_executable_pattern: パッケージ済みの実行ファイル起動では、空の baseline でも gate が通ることを検証する]
    #   処理: [修正後パターンのファイルで _run_gate を実行し、終了コードが 0 で PASS が出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_gate_passes_on_packaged_executable_pattern(self):
        code, output = self._run_gate(self.PACKAGED_PATTERN)
        self.assertEqual(code, 0)
        self.assertIn("PASS: app boundary check", output)

    # {
    #   責務: [test_sys_path_into_other_venv_is_detected: sys.path・site への別環境の venv・site-packages の追加が ARCH006 になることを検証する]
    #   処理: [insert・append・addsitedir の3パターンを scan_source で調べ、ARCH006 が出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_sys_path_into_other_venv_is_detected(self):
        sources = [
            'import sys\nsys.path.insert(0, "C:/apps/other/venv/Lib/site-packages")\n',
            'import sys\nfrom pathlib import Path\nsys.path.append(str(Path("nuno/_touka/.venv/Lib/site-packages")))\n',
            'import site\nsite.addsitedir("apps/other/venv/Lib/site-packages")\n',
        ]
        for source in sources:
            with self.subTest(source=source):
                rules = [
                    item.rule
                    for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
                ]
                self.assertIn("ARCH006", rules)

    # {
    #   責務: [test_own_root_sys_path_is_allowed: 自アプリの場所だけを sys.path に追加する呼び出しが ARCH006 にならないことを検証する]
    #   処理: [__file__ 由来と src 配下の追加を scan_source で調べ、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_own_root_sys_path_is_allowed(self):
        source = (
            "import sys\nfrom pathlib import Path\n"
            "sys.path.insert(0, str(Path(__file__).resolve().parent))\n"
            'sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))\n'
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/example.py", source), [])

    # {
    #   責務: [test_shell_command_with_path_python_is_detected: os.system・shell=True で PATH の Python を起動すると ARCH003 になることを検証する]
    #   処理: [os.system・os.popen・subprocess.run(shell=True) の3パターンを scan_source で調べ、ARCH003 が出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_shell_command_with_path_python_is_detected(self):
        sources = [
            'import os\nos.system("python other_app/run.py")\n',
            'import os\nos.popen("py -3 other_app/run.py")\n',
            'import subprocess\nsubprocess.run("python other_app/run.py", shell=True)\n',
        ]
        for source in sources:
            with self.subTest(source=source):
                rules = [
                    item.rule
                    for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
                ]
                self.assertIn("ARCH003", rules)

    # {
    #   責務: [test_shell_command_with_runtime_python_path_is_detected: os.system で venv の Python の実行ファイルを指すと ARCH005 になることを検証する]
    #   処理: [os.system の先頭語が venv の python.exe の時の違反を scan_source で調べる]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_shell_command_with_runtime_python_path_is_detected(self):
        source = 'import os\nos.system("C:/apps/other/venv/Scripts/python.exe other_app/run.py")\n'
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_shell_command_without_python_is_allowed: Python を起動しないシェル文字列が違反にならないことを検証する]
    #   処理: [同梱の実行ファイルを起動する os.system の文字列を scan_source で調べ、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_shell_command_without_python_is_allowed(self):
        source = 'import os\nos.system("tools/bundled_tool.exe --version")\n'
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_python_after_cd_or_env_prefix_is_detected: cd の後ろや env の後ろの Python の起動を見逃さないことを検証する]
    #   処理: [cd && python、env python、env の後ろに cd がある形の shell=True と os.system を scan_source で調べ、ARCH003 が出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_python_after_cd_or_env_prefix_is_detected(self):
        sources = [
            'import subprocess\nsubprocess.run("cd other_app && python x.py", shell=True)\n',
            'import subprocess\nsubprocess.run("env python x.py", shell=True)\n',
            'import os\nos.system("cd /d other_app && py -3 x.py")\n',
            'import os\nos.system("cd other_app; env FOO=1 python x.py")\n',
        ]
        for source in sources:
            with self.subTest(source=source):
                rules = [
                    item.rule
                    for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
                ]
                self.assertIn("ARCH003", rules)

    # {
    #   責務: [test_runtime_python_after_separator_is_detected: 区切りの後ろの venv の Python 起動が ARCH005 になることを検証する]
    #   処理: [cd の後ろで venv の python.exe を指す os.system と、|| の後ろで指す subprocess.run(shell=True) を scan_source で調べる]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_runtime_python_after_separator_is_detected(self):
        sources = [
            'import os\nos.system("cd other_app && C:/apps/other/venv/Scripts/python.exe run.py")\n',
            'import subprocess\nsubprocess.run("echo ok || C:/apps/other/venv/Scripts/python.exe run.py", shell=True)\n',
        ]
        for source in sources:
            with self.subTest(source=source):
                rules = [
                    item.rule
                    for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
                ]
                self.assertIn("ARCH005", rules)

    # {
    #   責務: [test_non_python_after_separator_is_allowed: 区切りや前置きの後ろが Python でないシェル文字列を違反にしないことを検証する]
    #   処理: [cd と env の後ろが同梱の実行ファイルで、Python を含まない文字列を scan_source で調べ、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_non_python_after_separator_is_allowed(self):
        sources = [
            'import os\nos.system("cd tools && tools/bundled_tool.exe --version")\n',
            'import os\nos.system("env FOO=1 tools/bundled_tool.exe; echo done")\n',
        ]
        for source in sources:
            with self.subTest(source=source):
                self.assertEqual(
                    app_boundary_check.scan_source("scripts/backend/example.py", source), []
                )


if __name__ == "__main__":
    unittest.main()
