import sys
import tempfile
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[3] / "tools" / "architecture"
sys.path.insert(0, str(MODULE_DIR))

import app_boundary_check  # noqa: E402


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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_subscript_of_tainted_command_keeps_taint: 危険な一覧の要素（command[0]）を別の名前へ取り出しても、危険として追うことを検証する]
    #   処理: [venv_python を含む一覧から添字で要素を取り出して起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_subscript_of_tainted_command_keeps_taint(self):
        source = (
            "import subprocess\n"
            "command = [str(venv_python(root)), 'other.py']\n"
            "exe = command[0]\n"
            "subprocess.Popen([exe])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_break_skips_loop_else_assignment: break で else が実行されない場合、else の安全な代入で危険が消えないことを検証する]
    #   処理: [venv_python を入れ、break のある繰り返しの else で安全な値へ入れ替えてから起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_break_skips_loop_else_assignment(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "for _ in range(2):\n"
            "    break\n"
            "else:\n"
            "    python = packaged_executable('Touka')\n"
            "subprocess.Popen([str(python)])\n"
        )
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
        self.assertEqual(rules, ["ARCH005"])

    # {
    #   責務: [test_inline_conditional_test_is_not_launch_value: 起動の引数の条件式で、判定に使ったインタープリタは起動される値として数えないことを検証する]
    #   処理: [venv_python を条件に使い、選ばれうる2つが安全な実行ファイルの条件式を起動の引数に直接書くソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_inline_conditional_test_is_not_launch_value(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "subprocess.Popen([packaged_executable('A') if python else packaged_executable('B')])\n"
        )
        self.assertEqual(app_boundary_check.scan_source("scripts/backend/example.py", source), [])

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
        rules = [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]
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

    # {
    #   責務: [test_baseline_blocks_new_violation_and_requires_reduction: baseline で既存の違反を記録し、新しい違反を止めることを検証する]
    #   処理: [一時フォルダに違反のあるファイルと baseline を作り、同じ件数なら通り、増えたら止まることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_baseline_blocks_new_violation_and_requires_reduction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts" / "tabs").mkdir(parents=True)
            target = root / "scripts" / "tabs" / "legacy.py"
            target.write_text("import sys\nx = sys.executable\n", encoding="utf-8")
            baseline = root / "baseline.json"
            baseline.write_text(
                '{"allow":[{"path":"scripts/tabs/legacy.py","rule":"ARCH002","max_count":1,"reason":"legacy"}]}',
                encoding="utf-8",
            )
            _, errors = app_boundary_check.scan_repository(root, baseline)
            self.assertEqual(errors, [])

            target.write_text(
                "import sys\nx = sys.executable\ny = sys.executable\n", encoding="utf-8"
            )
            _, errors = app_boundary_check.scan_repository(root, baseline)
            self.assertTrue(any("baseline allows 1" in error for error in errors))

            target.write_text("x = 1\n", encoding="utf-8")
            _, errors = app_boundary_check.scan_repository(root, baseline)
            self.assertTrue(any("baseline can be reduced" in error for error in errors))


# {
#   責務: [AppBoundaryReviewFindingTests: レビューで見つかった抜け穴と誤検出（論理式・安全な名前替えの包み・兄弟の繰り返し）を検証する]
#   フィールド: [なし: 各testで入力のソースを作る]
# }
class AppBoundaryReviewFindingTests(unittest.TestCase):
    # {
    #   責務: [_rules: ソースを解析し、見つかった規則の一覧を返す]
    #   処理: [scan_source を呼び、違反の規則名を順に集める]
    #   引数: [source: 解析するソース]
    #   戻り値: [list[str]: 違反の規則名の一覧]
    # }
    def _rules(self, source: str) -> list[str]:
        return [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]

    # {
    #   責務: [test_boolean_fallback_keeps_interpreter_taint: or の右辺に危険なパスを渡しても、起動の検出が落ちないことを検証する]
    #   処理: [venv_python の結果を or で選び、その変数を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_boolean_fallback_keeps_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "exe = python or packaged_executable('Touka')\n"
            "subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_wrapped_safe_replacement_is_not_tainted: str で包んだ安全な名前替えを、危険として誤検出しないことを検証する]
    #   処理: [venv_python の with_name('Touka.exe') を str で包んで起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_wrapped_safe_replacement_is_not_tainted(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "exe = str(python.with_name('Touka.exe'))\n"
            "subprocess.Popen([exe])\n"
            "subprocess.Popen([str(python.with_name('Touka.exe'))])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_sibling_loop_exit_state_reaches_next_nested_loop: 先に終わった繰り返しの出口の状態を、次の繰り返しの中の起動が見ることを検証する]
    #   処理: [外側の繰り返しで、内側の繰り返しが危険な値を入れ替え、その後の内側の繰り返しで起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_sibling_loop_exit_state_reaches_next_nested_loop(self):
        source = (
            "import subprocess\n"
            "a = packaged_executable('Touka')\n"
            "b = packaged_executable('Touka')\n"
            "for _ in range(2):\n"
            "    a = packaged_executable('Touka')\n"
            "    b = packaged_executable('Touka')\n"
            "    for _ in range(2):\n"
            "        a = b\n"
            "        b = venv_python(root)\n"
            "    for _ in range(2):\n"
            "        subprocess.Popen([str(a)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_boolean_probe_of_interpreter_is_not_a_launch_value: 真偽値を返す判定（bool）に venv のパスを渡しても、起動の値として誤検出しないことを検証する]
    #   処理: [安全な実行ファイルの引数に、venv_python の bool を文字列にして加えた起動を解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_boolean_probe_of_interpreter_is_not_a_launch_value(self):
        source = (
            "import subprocess\n"
            "command = [packaged_executable('Touka'), str(bool(venv_python(root)))]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_wrapped_unknown_call_keeps_interpreter_taint: 知らない関数で包んだ venv のパスは、起動の値として検出し続けることを検証する]
    #   処理: [make_cmd(venv_python(root)) を str で包んで起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_wrapped_unknown_call_keeps_interpreter_taint(self):
        source = "import subprocess\nsubprocess.Popen([str(make_cmd(venv_python(root)))])\n"
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_element_write_of_interpreter_taints_container: 添字への代入で venv のパスを入れた容器の起動を検出することを検証する]
    #   処理: [安全な実行ファイルの容器の要素に venv_python を文字列にして入れ、その容器を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_element_write_of_interpreter_taints_container(self):
        source = (
            "import subprocess\n"
            "command = [packaged_executable('Touka')]\n"
            "command[0] = str(venv_python(root))\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_interpreter_set_in_middle_of_three_loops_reaches_innermost_launch: 3重の繰り返しで、真ん中の繰り返しで入った venv のパスが最も内側の起動に届くことを検証する]
    #   処理: [真ん中の繰り返しで venv_python を入れてから最も内側の繰り返しで起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_interpreter_set_in_middle_of_three_loops_reaches_innermost_launch(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "for _ in range(2):\n"
            "    for _ in range(2):\n"
            "        python = venv_python(root)\n"
            "        for _ in range(2):\n"
            "            subprocess.Popen([str(python)])\n"
            "        python = packaged_executable('Touka')\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_nested_loop_in_else_suite_transfers_interpreter: else の節の中の繰り返しで入れ替えた venv のパスが、else の後の起動に届くことを検証する]
    #   処理: [else の節の中で a = b; b = venv_python を繰り返し、その後で a を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_nested_loop_in_else_suite_transfers_interpreter(self):
        source = (
            "import subprocess\n"
            "a = packaged_executable('Touka')\n"
            "b = packaged_executable('Touka')\n"
            "for _ in range(2):\n"
            "    pass\n"
            "else:\n"
            "    for _ in range(2):\n"
            "        a = b\n"
            "        b = venv_python(root)\n"
            "subprocess.Popen([str(a)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_finally_exception_path_does_not_restore_taint: finally の例外の経路で戻った危険を、通常の続きの起動の判定に使わないことを検証する]
    #   処理: [危険な値を安全な値に入れ替えた try の後で起動し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_finally_exception_path_does_not_restore_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "try:\n"
            "    python = packaged_executable('Touka')\n"
            "finally:\n"
            "    cleanup()\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_assignment_expression_in_if_condition_reaches_body: if の条件の中の代入式で入れた venv のパスが、本体の起動に届くことを検証する]
    #   処理: [if の条件で venv_python を代入式に入れ、本体で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_assignment_expression_in_if_condition_reaches_body(self):
        source = (
            "import subprocess\n"
            "if (python := venv_python(root)):\n"
            "    subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_match_capture_keeps_subject_interpreter_taint: match の主語の venv のパスを、捕まえた名前から起動できることを検証する]
    #   処理: [主語が venv_python の match で、捕まえた名前を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_match_capture_keeps_subject_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "match python:\n"
            "    case exe:\n"
            "        subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])


if __name__ == "__main__":
    unittest.main()
