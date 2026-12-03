from pathlib import Path
import sys
import tempfile
import unittest

MODULE_DIR = Path(__file__).parents[3] / "tools" / "architecture"
sys.path.insert(0, str(MODULE_DIR))

import app_boundary_check  # noqa: E402


class AppBoundaryCheckTests(unittest.TestCase):
    def test_detects_external_import(self):
        violations = app_boundary_check.scan_source("scripts/example.py", "import nuno.worker\n")
        self.assertEqual([item.rule for item in violations], ["ARCH001"])

    def test_detects_sys_executable_script_launch(self):
        source = "import subprocess, sys\nsubprocess.Popen([sys.executable, 'other.py'])\n"
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/tabs/example.py", source)]
        self.assertIn("ARCH002", rules)
        self.assertIn("ARCH004", rules)

    def test_detects_path_python(self):
        source = "import shutil, subprocess\nshutil.which('python')\nsubprocess.run(['py', 'tool.py'])\n"
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/example.py", source)]
        self.assertEqual(rules.count("ARCH003"), 2)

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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_nested_source_in_container_is_detected: 容器の中に venv_python を入れて代入し、起動しても検出することを検証する]
    #   処理: [cmd にリストで venv_python を入れて Popen(cmd) するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_nested_source_in_container_is_detected(self):
        source = (
            "import subprocess\n"
            "cmd = [str(venv_python(root)), 'other.py']\n"
            "subprocess.Popen(cmd)\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_same_line_assignment_then_launch_is_detected: 同じ行で「代入; 起動」と書いた場合も検出することを検証する]
    #   処理: [venv_python の代入と起動を1行に書いたソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_same_line_assignment_then_launch_is_detected(self):
        source = "import subprocess\npython = venv_python(root); subprocess.Popen([str(python), 'other.py'])\n"
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_literal_interpreter_path_in_launch_is_detected: 別アプリの venv の Python を、文字列で直接書いて起動した場合も検出することを検証する]
    #   処理: ['/opt/other/venv/bin/python' を起動の引数に直接書いたソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_literal_interpreter_path_in_launch_is_detected(self):
        source = "import subprocess\nsubprocess.Popen(['/opt/other/venv/bin/python', 'other.py'])\n"
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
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
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

# {
#   責務: [AppBoundaryFlowTests: 代入の流れ（繰り返し・条件式・容器・組の代入）を通した ARCH005 の検証をまとめる]
#   フィールド: [なし: 各testで入力のソースを作る]
# }
class AppBoundaryFlowTests(unittest.TestCase):
    # {
    #   責務: [test_loop_carried_venv_assignment_is_detected: 繰り返しの中で、前の周回で入った venv のパスによる起動を検出することを検証する]
    #   処理: [安全な値で始め、繰り返しの中で起動してから venv_python を代入するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loop_carried_venv_assignment_is_detected(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "for _ in range(2):\n"
            "    subprocess.Popen([str(python)])\n"
            "    python = venv_python(root)\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_formatted_command_keeps_taint: 危険なパスを埋め込んだ文字列（f-string）のコマンドによる起動を検出することを検証する]
    #   処理: [venv_python の結果を f-string でコマンドに埋め込み、その変数を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_formatted_command_keeps_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = f'{python} other.py'\n"
            "subprocess.run(command, shell=True)\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_loop_safe_reassignment_before_launch_clears_taint: 繰り返しの中で、起動の前に安全な値へ入れ替える場合は誤検出しないことを検証する]
    #   処理: [繰り返しの本体で、起動の前に packaged_executable を代入し、後で venv_python を代入するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loop_safe_reassignment_before_launch_clears_taint(self):
        source = (
            "import subprocess\n"
            "for _ in range(2):\n"
            "    executable = packaged_executable('Touka')\n"
            "    subprocess.Popen([str(executable)])\n"
            "    executable = venv_python(root)\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_class_body_launch_is_detected: クラスの本体で直接起動する場合も検出することを検証する]
    #   処理: [クラスの本体で venv_python のパスを起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_class_body_launch_is_detected(self):
        source = (
            "import subprocess\n"
            "class Launcher:\n"
            "    child = subprocess.Popen([str(venv_python(root)), 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_condition_only_does_not_taint_choice: 条件式の判定にだけ venv のパスを使い、選ぶのが安全な実行ファイルなら誤検出しないことを検証する]
    #   処理: [venv_python の結果を条件に使い、両枝が packaged_executable の条件式を起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_condition_only_does_not_taint_choice(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "executable = packaged_executable('A') if python.is_file() else packaged_executable('B')\n"
            "subprocess.Popen([str(executable)])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_tuple_unpacking_is_tracked: 組の代入（a, b = x, y）で venv のパスを追うことを検証する]
    #   処理: [venv_python の結果を組の代入で受けて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_tuple_unpacking_is_tracked(self):
        source = (
            "import subprocess\n"
            "python, script = venv_python(root), 'other.py'\n"
            "subprocess.Popen([str(python), script])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_subscript_mutation_keeps_taint: 要素の書き換え（cmd[1] = ...）で、危険な値が消えないことを検証する]
    #   処理: [venv_python を含むリストを作り、その添字に別の値を書いてから起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_subscript_mutation_keeps_taint(self):
        source = (
            "import subprocess\n"
            "cmd = [str(venv_python(root)), 'other.py']\n"
            "cmd[1] = 'replacement.py'\n"
            "subprocess.Popen(cmd)\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_nested_function_in_loop_is_not_loop_state: 繰り返しの中の関数の中の代入を、繰り返しの状態として誤検出しないことを検証する]
    #   処理: [繰り返しの中の関数に venv_python の代入があり、外側は安全な値で起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_nested_function_in_loop_is_not_loop_state(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "for _ in range(2):\n"
            "    def helper():\n"
            "        python = venv_python(root)\n"
            "    subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_inline_predicate_receiver_is_not_a_launch_value: 引数の中で、パスの真偽値（is_file()）を文字列にして渡す場合は誤検出しないことを検証する]
    #   処理: [Scripts/python.exe の存在を調べた結果を str で包み、パッケージ済みの実行ファイルに渡すソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_inline_predicate_receiver_is_not_a_launch_value(self):
        source = (
            "import subprocess\n"
            "subprocess.run([packaged_executable('Touka'), '--available', str((Path(root) / 'Scripts/python.exe').is_file())])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_loop_taint_needs_several_passes: 危険な値が周回を重ねて起動の変数へ届く場合も検出することを検証する]
    #   処理: [a を起動し、a に b を入れ、b に venv_python を入れる繰り返しを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loop_taint_needs_several_passes(self):
        source = (
            "import subprocess\n"
            "a = packaged_executable('A')\n"
            "b = packaged_executable('B')\n"
            "for _ in range(3):\n"
            "    subprocess.Popen([str(a)])\n"
            "    a = str(b)\n"
            "    b = venv_python(root)\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_simultaneous_assignment_uses_incoming_state: 同時の代入（a, b = x, y）で、右辺は文の前の状態で評価することを検証する]
    #   処理: [venv_python と安全な値を入れ替える同時の代入の後、安全になった名前で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_simultaneous_assignment_uses_incoming_state(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "exe = packaged_executable('Touka')\n"
            "python, exe = str(exe), str(python)\n"
            "subprocess.Popen([exe, 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_container_predicate_receiver_is_not_tainted: 容器の中で、パスの真偽値（is_file()）を文字列にした場合は誤検出しないことを検証する]
    #   処理: [パッケージ済みの実行ファイルと、is_file() の結果を入れた容器を作って起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_container_predicate_receiver_is_not_tainted(self):
        source = (
            "import subprocess\n"
            "command = [packaged_executable('Touka'), str((Path(root) / 'Scripts/python.exe').is_file())]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_direct_alias_keeps_taint: 危険な名前をそのまま別の名前へ代入した場合も、危険として追うことを検証する]
    #   処理: [venv_python の結果を別の名前へ代入し、その名前を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_direct_alias_keeps_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "executable = python\n"
            "subprocess.Popen([str(executable), 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_command_list_alias_keeps_taint: 危険なコマンドの一覧を別の名前へ代入しても、危険として追うことを検証する]
    #   処理: [venv_python を含む一覧を別の名前へ代入し、その名前で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_command_list_alias_keeps_taint(self):
        source = (
            "import subprocess\n"
            "command = [str(venv_python(root)), 'other.py']\n"
            "args = command\n"
            "subprocess.Popen(args)\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_launch_after_loop_sees_loop_exit_state: 繰り返しを抜けた後の起動が、周回で入った危険な値を見ることを検証する]
    #   処理: [安全な値で始め、繰り返しの中で別の名前へ代入してから venv_python を入れ、繰り返しの後で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_launch_after_loop_sees_loop_exit_state(self):
        source = (
            "import subprocess\n"
            "a = packaged_executable('A')\n"
            "b = packaged_executable('B')\n"
            "for _ in range(2):\n"
            "    a = b\n"
            "    b = venv_python(root)\n"
            "subprocess.Popen([str(a), 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_filename_replacement_does_not_keep_taint: 危険なパスのファイル名を別の名前に入れ替えた実行ファイルを誤検出しないことを検証する]
    #   処理: [venv_python の結果から with_name で別の名前の実行ファイルを作って起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_filename_replacement_does_not_keep_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "executable = python.with_name('Touka.exe')\n"
            "subprocess.Popen([str(executable)])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_suffix_replacement_keeps_python_interpreter: 拡張子を .exe に入れ替えても Python の実行ファイルのままなら危険を引き継ぐことを検証する]
    #   処理: [venv_python の結果の拡張子を .exe にして起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_suffix_replacement_keeps_python_interpreter(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "executable = python.with_suffix('.exe')\n"
            "subprocess.Popen([str(executable)])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_loop_else_is_not_loop_body: 繰り返しの else の節の代入を、繰り返しの本体の周回として扱わないことを検証する]
    #   処理: [安全な値で繰り返し起動し、else で venv_python を代入するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loop_else_is_not_loop_body(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "for _ in range(2):\n"
            "    subprocess.Popen([str(python)])\n"
            "else:\n"
            "    python = venv_python(root)\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_consecutive_loops_carry_taint: 続けて書かれた繰り返しで、前の繰り返しの結果を引き継ぐことを検証する]
    #   処理: [a と b を繰り返しで入れ替えてから、別の繰り返しで c に代入し、c を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_consecutive_loops_carry_taint(self):
        source = (
            "import subprocess\n"
            "a = packaged_executable('A')\n"
            "b = packaged_executable('B')\n"
            "for _ in range(2):\n"
            "    a = b\n"
            "    b = venv_python(root)\n"
            "for _ in range(2):\n"
            "    c = a\n"
            "subprocess.Popen([str(c), 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_launch_in_else_suite_uses_interpreter_assigned_in_else: 繰り返しの else の節で venv の Python を代入して起動する場合も検出することを検証する]
    #   処理: [安全な値で始め、else の節で venv_python を代入してから起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_launch_in_else_suite_uses_interpreter_assigned_in_else(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "for _ in range(2):\n"
            "    pass\n"
            "else:\n"
            "    python = venv_python(root)\n"
            "    subprocess.Popen([str(python)])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_else_alias_keeps_loop_exit_taint: else の節で、繰り返しの中で入った危険な値を別の名前へ代入した場合も追うことを検証する]
    #   処理: [繰り返しの中で venv_python を入れ、else で別の名前へ代入してから、繰り返しの後で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_else_alias_keeps_loop_exit_taint(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "exe = packaged_executable('Other')\n"
            "for _ in range(2):\n"
            "    python = venv_python(root)\n"
            "else:\n"
            "    exe = python\n"
            "subprocess.Popen([exe, 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_string_concatenated_filename_is_detected: 文字列の連結で作った実行ファイル名（'python' + '.exe'）を検出することを検証する]
    #   処理: [Path(root) / ('python' + '.exe') を変数に入れて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_string_concatenated_filename_is_detected(self):
        source = (
            "import subprocess\n"
            "exe = Path(root) / ('python' + '.exe')\n"
            "subprocess.Popen([str(exe)])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_for_target_takes_interpreter_from_iterable: for の対象が venv の Python を受け取って起動する場合も検出することを検証する]
    #   処理: [venv_python を入れた一覧を for で回し、対象の名前で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_for_target_takes_interpreter_from_iterable(self):
        source = (
            "import subprocess\n"
            "for python in [venv_python(root)]:\n"
            "    subprocess.Popen([str(python), 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_nested_loop_exit_is_computed_before_outer_body: 内側の繰り返しで周回をまたいで入った危険な値を、外側の本体の起動が見ることを検証する]
    #   処理: [内側の繰り返しで a と b を入れ替えてから、外側の繰り返しの中で a を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_nested_loop_exit_is_computed_before_outer_body(self):
        source = (
            "import subprocess\n"
            "a = packaged_executable('A')\n"
            "b = packaged_executable('B')\n"
            "for _ in range(2):\n"
            "    for _ in range(2):\n"
            "        a = b\n"
            "        b = venv_python(root)\n"
            "    subprocess.Popen([str(a)])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_loop_else_nested_block_keeps_source_order: 繰り返しの else の中の入れ子の節でも、書かれた順に代入を反映することを検証する]
    #   処理: [else の中の if の節で venv_python を代入してから別の名前へ代入し、繰り返しの後で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loop_else_nested_block_keeps_source_order(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('A')\n"
            "exe = packaged_executable('B')\n"
            "for _ in range(2):\n"
            "    pass\n"
            "else:\n"
            "    if True:\n"
            "        python = venv_python(root)\n"
            "        exe = python\n"
            "subprocess.Popen([exe, 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

# {
#   責務: [AppBoundaryLoopTests: 繰り返し（else の節・内側の繰り返し）を通した ARCH005 の検証をまとめる]
#   フィールド: [なし: 各testで入力のソースを作る]
# }
class AppBoundaryLoopTests(unittest.TestCase):
    # {
    #   責務: [test_else_conditional_reassignment_keeps_taint: else の節の中で条件付きに安全な値へ入れ替えても、危険が残ることを検証する]
    #   処理: [venv_python を代入し、繰り返しの else で if の中だけ安全な値へ入れ替えてから起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_else_conditional_reassignment_keeps_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "for _ in range(2):\n"
            "    pass\n"
            "else:\n"
            "    if flag:\n"
            "        python = packaged_executable('Touka')\n"
            "    subprocess.Popen([str(python)])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_inner_loop_launch_sees_its_own_assignment: 内側の繰り返しの中で、起動の前に入った venv のパスを、外側の繰り返しの中の起動が見ることを検証する]
    #   処理: [外側の繰り返しの中の内側の繰り返しで venv_python を代入してから起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_inner_loop_launch_sees_its_own_assignment(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "for _ in range(2):\n"
            "    for _ in range(2):\n"
            "        python = venv_python(root)\n"
            "        subprocess.Popen([str(python), 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_inner_safe_reassignment_clears_outer_taint: 内側の繰り返しで起動の前に安全な値へ入れ替えた場合、外側の状態で危険が戻らないことを検証する]
    #   処理: [venv_python を入れてから、二重の繰り返しの内側で packaged_executable に入れ替えて起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_inner_safe_reassignment_clears_outer_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "for _ in range(2):\n"
            "    for _ in range(2):\n"
            "        python = packaged_executable('Touka')\n"
            "        subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_parent_directory_is_not_interpreter: venv の Python の親ディレクトリに別の実行ファイル名を付けた場合は誤検出しないことを検証する]
    #   処理: [python.parent に Touka.exe を付けて起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parent_directory_is_not_interpreter(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "exe = python.parent / 'Touka.exe'\n"
            "subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    # {
    #   責務: [test_augmented_assignment_builds_launch_command: 拡張代入（+=）で venv のパスを含めた起動の一覧を検出することを検証する]
    #   処理: [空の一覧に += で venv_python を含む一覧を足してから起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_augmented_assignment_builds_launch_command(self):
        source = (
            "import subprocess\n"
            "cmd = []\n"
            "cmd += [str(venv_python(root)), 'other.py']\n"
            "subprocess.Popen(cmd)\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_outer_taint_reaches_inner_loop_alias: 外側の繰り返しに入る前の危険な値を、内側の繰り返しの中の別名が引き継ぐことを検証する]
    #   処理: [venv_python を入れてから二重の繰り返しの内側で別名へ代入し、繰り返しの後で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_outer_taint_reaches_inner_loop_alias(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "for _ in range(2):\n"
            "    for _ in range(2):\n"
            "        exe = python\n"
            "subprocess.Popen([str(exe), 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_nested_unpacking_keeps_interpreter: ネストした組の代入（a, (b, c) = ...）の中の危険な値を追うことを検証する]
    #   処理: [入れ子の組の代入で venv_python を受け取ってから起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_nested_unpacking_keeps_interpreter(self):
        source = (
            "import subprocess\n"
            "python, (exe, other) = None, (venv_python(root), None)\n"
            "subprocess.Popen([str(exe), 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_inner_loop_exit_follows_outer_iteration: 外側の周回で入った危険な値が、次の周回の内側の繰り返しの出口に届くことを検証する]
    #   処理: [外側の繰り返しの中で、内側の繰り返しの後に起動し、最後に venv_python を代入するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_inner_loop_exit_follows_outer_iteration(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "exe = packaged_executable('Other')\n"
            "for _ in range(2):\n"
            "    for _ in range(2):\n"
            "        exe = python\n"
            "    subprocess.Popen([str(exe), 'other.py'])\n"
            "    python = venv_python(root)\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_annotated_assignment_is_tracked: 型注釈付きの代入でも危険なパスとして追うことを検証する]
    #   処理: [python: Path = venv_python(root) の後に起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_annotated_assignment_is_tracked(self):
        source = (
            "import subprocess\n"
            "python: Path = venv_python(root)\n"
            "subprocess.Popen([str(python), 'other.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_reassignment_to_safe_value_clears_taint: 危険なパスを安全な値へ入れ替えた後の起動を誤検出しないことを検証する]
    #   処理: [venv_python の後に packaged_executable で同じ名前を入れ替えてから起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_reassignment_to_safe_value_clears_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "python = packaged_executable('Touka')\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

    def test_baseline_blocks_new_violation_and_requires_reduction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts" / "tabs").mkdir(parents=True)
            target = root / "scripts" / "tabs" / "legacy.py"
            target.write_text("import sys\nx = sys.executable\n", encoding="utf-8")
            baseline = root / "baseline.json"
            baseline.write_text('{"allow":[{"path":"scripts/tabs/legacy.py","rule":"ARCH002","max_count":1,"reason":"legacy"}]}', encoding="utf-8")
            _, errors = app_boundary_check.scan_repository(root, baseline)
            self.assertEqual(errors, [])

            target.write_text("import sys\nx = sys.executable\ny = sys.executable\n", encoding="utf-8")
            _, errors = app_boundary_check.scan_repository(root, baseline)
            self.assertTrue(any("baseline allows 1" in error for error in errors))

            target.write_text("x = 1\n", encoding="utf-8")
            _, errors = app_boundary_check.scan_repository(root, baseline)
            self.assertTrue(any("baseline can be reduced" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
