import sys
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[3] / "tools" / "architecture"
sys.path.insert(0, str(MODULE_DIR))

import app_boundary_check  # noqa: E402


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

    # {
    #   責務: [test_break_through_finally_reaches_loop_exit: break が finally を通るとき、finally で入れた venv のパスがループの後の起動に届くことを検証する]
    #   処理: [try の中の break と、finally で venv_python を入れるソースを解析し、ループの後の起動で ARCH005 が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_break_through_finally_reaches_loop_exit(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "for _ in range(1):\n"
            "    try:\n"
            "        break\n"
            "    finally:\n"
            "        python = venv_python(root)\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_container_mutation_reaches_aliased_name: 別名（alias = command）を経由して容器に入れた venv のパスが、元の名前の起動に届くことを検証する]
    #   処理: [容器を別名に代入してから、別名の append で venv_python を入れ、元の名前で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_container_mutation_reaches_aliased_name(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "alias = command\n"
            "alias.append(str(venv_python(root)))\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_indexed_assignment_reaches_aliased_name: 別名を経由した添字代入で入れた venv のパスが、元の名前の起動に届くことを検証する]
    #   処理: [容器を別名に代入してから、別名の添字へ venv_python を代入し、元の名前で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_indexed_assignment_reaches_aliased_name(self):
        source = (
            "import subprocess\n"
            "command = ['placeholder']\n"
            "alias = command\n"
            "alias[0] = str(venv_python(root))\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_chained_and_annotated_assignment_aliases_are_collected: 連鎖代入と注釈付き代入で結ばれた別名を通じた容器の変更が、元の名前の起動に届くことを検証する]
    #   処理: [連鎖代入 command = alias = [] と注釈付き代入 other: list = command の2通りで別名を作り、別名の append で venv_python を入れて起動するソースを解析し、ARCH005が2件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_chained_and_annotated_assignment_aliases_are_collected(self):
        source = (
            "import subprocess\n"
            "command = alias = []\n"
            "alias.append(str(venv_python(root)))\n"
            "subprocess.Popen(command)\n"
            "first = []\n"
            "other: list = first\n"
            "other.append(str(venv_python(root)))\n"
            "subprocess.Popen(first)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005", "ARCH005"])

    # {
    #   責務: [test_loop_iterable_keeps_taint_when_body_rebinds_it: for の本体で反復対象の名前を書き換えても、作られた反復の危険は変わらないことを検証する]
    #   処理: [安全な反復対象から始め、本体で反復対象を venv_python の値に書き換えてから、反復の対象を起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loop_iterable_keeps_taint_when_body_rebinds_it(self):
        source = (
            "import subprocess\n"
            "commands = [packaged_executable('Touka')]\n"
            "for exe in commands:\n"
            "    commands = [venv_python(root)]\n"
            "    subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_optional_walrus_does_not_erase_interpreter_taint: and の右辺にある、実行されないかもしれない代入式が、venv のパスを消さないことを検証する]
    #   処理: [venv_python を入れた後、and の右辺で安全な代入式を書き、起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_optional_walrus_does_not_erase_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "if flag and (python := packaged_executable('Touka')):\n"
            "    pass\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_container_append_in_condition_reaches_launch: if の条件の中で容器に入れた venv のパスが、後の起動に届くことを検証する]
    #   処理: [容器を作り、if の条件で append に venv_python を入れてから起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_container_append_in_condition_reaches_launch(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "if command.append(str(venv_python(root))):\n"
            "    pass\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_empty_suffix_replacement_keeps_interpreter_taint: 拡張子を消す with_suffix('') が、実行ファイルの名前を変えないので危険を消さないことを検証する]
    #   処理: [bin/python の経路を with_suffix('') で入れ替えた値を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_suffix_replacement_keeps_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "python = Path(root) / 'bin' / 'python'\n"
            "exe = python.with_suffix('')\n"
            "subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_match_guard_assignment_reaches_case_body: match の guard の中の代入式で入れた venv のパスが、選ばれた case の本体の起動に届くことを検証する]
    #   処理: [guard で venv_python を代入式に入れ、本体で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_match_guard_assignment_reaches_case_body(self):
        source = (
            "import subprocess\n"
            "match value:\n"
            "    case _ if (python := venv_python(root)):\n"
            "        subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_dependent_walrus_in_condition_is_evaluated_in_order: 同じ条件の中で、先に書かれた代入式の値を後の代入式が使う場合も届くことを検証する]
    #   処理: [if の条件で、venv_python の代入式の後に、その名前を使う代入式を書き、後の名前で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dependent_walrus_in_condition_is_evaluated_in_order(self):
        source = (
            "import subprocess\n"
            "if (python := venv_python(root)) and (exe := python):\n"
            "    subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_launch_inside_condition_sees_earlier_walrus: 同じ条件の中で、先に書かれた代入式の後の起動が、その値を見ることを検証する]
    #   処理: [if の条件で venv_python の代入式を書き、その後の式で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_launch_inside_condition_sees_earlier_walrus(self):
        source = (
            "import subprocess\n"
            "if (python := venv_python(root)) and subprocess.Popen([str(python)]):\n"
            "    pass\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_comprehension_target_from_interpreter_reaches_launch: 内包表記の反復対象の危険が、要素の中の起動へ伝わることを検証する]
    #   処理: [venv_python を反復する内包表記の中で、対象を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_comprehension_target_from_interpreter_reaches_launch(self):
        source = (
            "import subprocess\n"
            "[subprocess.Popen([str(python)]) for python in [venv_python(root)]]\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_comprehension_target_from_safe_value_is_not_tainted: 安全な反復対象の内包表記が、誤って危険にならないことを検証する]
    #   処理: [文字列を反復する内包表記で起動し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_comprehension_target_from_safe_value_is_not_tainted(self):
        source = "import subprocess\n[subprocess.Popen([str(name)]) for name in ['echo', 'ls']]\n"
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_with_name_python3_keeps_interpreter_taint: with_name で python3 の名前に替えても、危険が残ることを検証する]
    #   処理: [venv_python の with_name('python3') の結果を起動し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_with_name_python3_keeps_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "python = Path(root) / 'bin' / 'python'\n"
            "exe = python.with_name('python3')\n"
            "subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_zero_iteration_comprehension_keeps_outer_taint: 1回も回らないかもしれない内包表記の中の安全な代入が、外の危険を消さないことを検証する]
    #   処理: [venv_python の結果を、空の反復の内包表記の中で安全な値に代入し、その後に起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_zero_iteration_comprehension_keeps_outer_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "[(python := packaged_executable('Touka')) for _ in []]\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_launch_inside_lambda_is_analyzed: ラムダの中の起動も、別の範囲として調べられることを検証する]
    #   処理: [venv_python を起動するラムダを作って呼び出すソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_launch_inside_lambda_is_analyzed(self):
        source = (
            "import subprocess\n"
            "launch = lambda: subprocess.Popen([str(venv_python(root)), 'other.py'])\n"
            "launch()\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_windows_executable_name_case_variants_are_recognized: Windows の実行ファイル名の大文字小文字の違いを区別せず、危険として数えることを検証する]
    #   処理: [Scripts/Python.exe と PYTHON.EXE を起動するソースを、それぞれ解析し、ARCH005が1件ずつ出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_windows_executable_name_case_variants_are_recognized(self):
        for spelling in ("Python.exe", "PYTHON.EXE"):
            with self.subTest(spelling=spelling):
                source = (
                    "import subprocess\n"
                    f"python = Path(root) / 'Scripts' / '{spelling}'\n"
                    "subprocess.Popen([str(python)])\n"
                )
                self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_default_argument_launch_is_scanned_at_definition: 関数の既定値の中の起動が、定義の時点で数えられることを検証する]
    #   処理: [venv_python を起動する既定値を持つ関数定義を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_default_argument_launch_is_scanned_at_definition(self):
        source = (
            "import subprocess\ndef f(proc=subprocess.Popen([str(venv_python(root))])):\n    pass\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_parent_directory_name_is_not_a_launch_target: .parent の中の実行ファイル名を、起動する実行ファイルとして数えないことを検証する]
    #   処理: [python.exe の親ディレクトリに Touka.exe を並べて起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_parent_directory_name_is_not_a_launch_target(self):
        source = (
            "import subprocess\n"
            "exe = (Path(root) / 'python.exe').parent / 'Touka.exe'\n"
            "subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_comprehension_result_uses_local_binding: 内包表記の対象が外の危険な変数と同名でも、結果の値の危険を内包表記の中の束縛で判定することを検証する]
    #   処理: [venv_python の変数と同名の対象で、安全な値だけを並べた内包表記の結果を起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_comprehension_result_uses_local_binding(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = [python for python in [packaged_executable('Touka')]]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_assignment_value_sees_walrus_in_conditional_test: 条件式の中の代入式で束縛された危険が、その後の代入の右辺に伝わることを検証する]
    #   処理: [条件式の中で venv_python を束縛し、その名前を値にした代入を起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_assignment_value_sees_walrus_in_conditional_test(self):
        source = (
            "import subprocess\n"
            "exe = python if (python := venv_python(root)) else packaged_executable('Touka')\n"
            "subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_negated_interpreter_is_not_a_launch_value: not で真偽値にした危険な名前を、起動される値として数えないことを検証する]
    #   処理: [venv_python を not で判定し、その結果の文字列を起動の引数に含めるソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_negated_interpreter_is_not_a_launch_value(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "subprocess.Popen([packaged_executable('Touka'), str(not python)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_tuple_element_uses_bindings_from_earlier_elements: タプルの代入で、前の要素の値が後の要素の代入式で上書きされる前の危険を保つことを検証する]
    #   処理: [venv_python を左の要素に入れ、右の要素で安全な値を束縛するタプル代入の後に起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_tuple_element_uses_bindings_from_earlier_elements(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "exe, ignored = python, (python := packaged_executable('Touka'))\n"
            "subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_nested_scope_bindings_are_not_outer_aliases: 内側の関数の中の代入を、外の範囲の別名として数えないことを検証する]
    #   処理: [内側の関数で同名の変数に外の変数を代入し、外で別の変数に危険を入れても、安全な起動が違反にならないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_nested_scope_bindings_are_not_outer_aliases(self):
        source = (
            "import subprocess\n"
            "command = [packaged_executable('Touka')]\n"
            "other = []\n"
            "def helper():\n"
            "    other = command\n"
            "other.append(str(venv_python(root)))\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_launch_argument_walrus_in_conditional_is_seen: 起動の引数の中の条件式の代入式で危険になった値を、その起動が見ることを検証する]
    #   処理: [安全な名前を用意し、起動の引数の中で条件式の代入式により venv_python を束縛して起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_launch_argument_walrus_in_conditional_is_seen(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "subprocess.Popen([str(python if (python := venv_python(root)) else packaged_executable('Touka'))])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_conditional_test_binding_reaches_true_branch_launch: 条件式の判定で束縛された危険が、真の枝の起動に伝わることを検証する]
    #   処理: [安全な名前を用意し、条件式の判定で venv_python を束縛して、真の枝で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_conditional_test_binding_reaches_true_branch_launch(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "proc = subprocess.Popen([str(python)]) if (python := venv_python(root)) else None\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_argument_value_is_taken_before_later_rebinding: 引数の値を、後の引数の再束縛より前の危険で判定することを検証する]
    #   処理: [venv_python を先の引数で使い、後の引数で別の値に束縛して起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_argument_value_is_taken_before_later_rebinding(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "subprocess.Popen([str(python), (python := 'other.py')])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_return_expression_binding_reaches_finally: return の式で束縛された危険が、try の finally の起動に伝わることを検証する]
    #   処理: [安全な名前から始め、try の中で return の式により venv_python を束縛し、finally で起動する関数を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_return_expression_binding_reaches_finally(self):
        source = (
            "import subprocess\n"
            "def f():\n"
            "    python = packaged_executable('Touka')\n"
            "    try:\n"
            "        return (python := venv_python(root))\n"
            "    finally:\n"
            "        subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_handler_return_binding_reaches_finally: except の中で戻る前に束縛した危険が、finally の起動に伝わることを検証する]
    #   処理: [安全な名前から始め、except の中で venv_python を束縛して戻り、finally で起動する関数を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_handler_return_binding_reaches_finally(self):
        source = (
            "import subprocess\n"
            "def f():\n"
            "    python = packaged_executable('Touka')\n"
            "    try:\n"
            "        raise ValueError()\n"
            "    except ValueError:\n"
            "        python = venv_python(root)\n"
            "        return\n"
            "    finally:\n"
            "        subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_inline_comprehension_argument_uses_local_binding: 起動の引数に直接書いた内包表記で、内包表記の中の対象の束縛を使って値の危険を判定することを検証する]
    #   処理: [venv_python の変数と同名の対象で、安全な値だけを並べた内包表記を起動の引数に直接渡すソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_inline_comprehension_argument_uses_local_binding(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "subprocess.Popen([python for python in [packaged_executable('Touka')]])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_else_suite_return_binding_reaches_finally: else 節の中で束縛して戻る危険が、finally の例外側へ伝わることを検証する]
    #   処理: [安全な名前から始め、else 節で venv_python を束縛して return し、finally で起動する関数を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_else_suite_return_binding_reaches_finally(self):
        source = (
            "import subprocess\n"
            "def f():\n"
            "    python = packaged_executable('Touka')\n"
            "    try:\n"
            "        pass\n"
            "    except ValueError:\n"
            "        pass\n"
            "    else:\n"
            "        python = venv_python(root)\n"
            "        return\n"
            "    finally:\n"
            "        subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_augmented_assignment_on_alias_reaches_original: 別名への += による容器の変更（リストの拡張）が、元の名前の起動に届くことを検証する]
    #   処理: [空の容器を別名に代入し、別名へ += で venv_python を入れてから、元の名前で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_augmented_assignment_on_alias_reaches_original(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "alias = command\n"
            "alias += [str(venv_python(root))]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_assert_message_does_not_clear_interpreter: assert の失敗メッセージの中の代入が、成功した時に続く状態を消さないことを検証する]
    #   処理: [venv_python で束縛してから、メッセージの中で別の値へ代入する assert を経て起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_assert_message_does_not_clear_interpreter(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "assert True, (python := packaged_executable('Touka'))\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_loop_body_mutation_of_iterable_reaches_later_iterations: for の本体で反復対象の容器に危険な値を入れたら、後の反復の対象も危険になることを検証する]
    #   処理: [安全な容器から始め、本体で同じ容器へ venv_python を append してから起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loop_body_mutation_of_iterable_reaches_later_iterations(self):
        source = (
            "import subprocess\n"
            "commands = [packaged_executable('Touka')]\n"
            "for exe in commands:\n"
            "    commands.append(venv_python(root))\n"
            "    subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_keyword_filename_replacement_drops_receiver_taint: キーワード引数で書いた安全なファイル名の入れ替えが、受け手の危険を引き継がないことを検証する]
    #   処理: [venv_python から with_name(name=...) と with_suffix(suffix=...) で安全な名前へ入れ替え、それぞれを起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_keyword_filename_replacement_drops_receiver_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "exe = python.with_name(name='Touka.exe')\n"
            "bat = python.with_suffix(suffix='.bat')\n"
            "subprocess.Popen([str(exe)])\n"
            "subprocess.Popen([str(bat)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_first_comparator_binding_is_unconditional: 比較式の最初の比較対象の中の代入が、省略されないものとして扱われ、安全な再束縛が危険を消すことを検証する]
    #   処理: [venv_python で束縛し、比較式の中で安全な値へ再束縛してから起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_first_comparator_binding_is_unconditional(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "check = 1 == (python := packaged_executable('Touka'))\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_unconsumed_generator_body_does_not_rebind_continuation: 作っただけで消費されないジェネレータ式の本体の代入が、後の流れの束縛を変えないことを検証する]
    #   処理: [安全な値の変数を、消費されないジェネレータ式の本体で venv_python へ再束縛してから起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unconsumed_generator_body_does_not_rebind_continuation(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "pending = ((python := venv_python(root)) for _ in [0])\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_as_posix_keeps_interpreter_taint: as_posix() で文字列にした venv のパスが、起動の引数に届くことを検証する]
    #   処理: [venv_python の値を as_posix() で文字列にし、別の引数と並べて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_as_posix_keeps_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = [python.as_posix(), 'other.py']\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_boolean_comparison_inside_str_is_not_a_path: str で包んだ比較の結果が、パスの部品として数えられないことを検証する]
    #   処理: [パスの部品を比較し、その結果を str で包んで起動の引数に渡すソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_boolean_comparison_inside_str_is_not_a_path(self):
        source = (
            "import subprocess\n"
            "subprocess.Popen([packaged_executable('Touka'), str((Path(root) / 'python.exe') == candidate)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_match_subject_sees_binding_in_its_own_expression: match の対象の式の中で束縛された危険が、捕まえた名前の危険に反映されることを検証する]
    #   処理: [安全な値から始め、match の対象の条件式の中で venv_python を束縛し、捕まえた名前で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_match_subject_sees_binding_in_its_own_expression(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "match python if (python := venv_python(root)) else packaged_executable('Touka'):\n"
            "    case exe:\n"
            "        subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_tuple_unpacking_creates_alias: タプルの代入で別名になった名前を通じた容器の変更が、元の名前の起動に届くことを検証する]
    #   処理: [空の容器を、タプルの代入で別名へ対応づけてから、別名の append で venv_python を入れて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_tuple_unpacking_creates_alias(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "alias, other = command, 0\n"
            "alias.append(str(venv_python(root)))\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_list_assignment_keeps_element_taint_at_evaluation: リストの代入で、先の要素が評価された時点の危険を後の再束縛で失わないことを検証する]
    #   処理: [venv_python で束縛し、リストの後の要素で同じ名前を安全な値へ再束縛してから、代入したリストを起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_list_assignment_keeps_element_taint_at_evaluation(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = [str(python), (python := 'other.py')]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_unpacked_list_keeps_element_taint_before_later_rebinding:組の代入で、リストの要素の危険を要素ごとの評価時点で判定することを検証する]
    #   処理: [venv_python を束縛し、組の代入の左辺の要素に入るリストの中で、後の要素が再束縛する場合の起動を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_unpacked_list_keeps_element_taint_before_later_rebinding(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command, other = [str(python), (python := 'other.py')], 0\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_comprehension_first_iterable_ignores_later_filter_rebinding:最初の反復対象が内包表記の条件の再束縛の影響を受けないことを検証する]
    #   処理: [安全な実行ファイルを束縛し、条件の中で venv_python を束縛する内包表記を作って起動し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_comprehension_first_iterable_ignores_later_filter_rebinding(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "command = [exe for exe in [python] if (python := venv_python(root))]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_attribute_container_mutation_keeps_interpreter_taint:属性の容器へ危険な値を追加した後の起動を検出することを検証する]
    #   処理: [self.command を作り、venv_python を append してから起動し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_attribute_container_mutation_keeps_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "class Runner:\n"
            "    def start(self, root):\n"
            "        self.command = []\n"
            "        self.command.append(str(venv_python(root)))\n"
            "        subprocess.Popen(self.command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_augmented_assignment_keeps_target_taint_before_rhs:増分代入で、右辺が対象を再束縛しても対象の危険を失わないことを検証する]
    #   処理: [venv_python を含むリストへ、再束縛する右辺で += し、起動の結果が ARCH005 になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_augmented_assignment_keeps_target_taint_before_rhs(self):
        source = (
            "import subprocess\n"
            "command = [str(venv_python(root))]\n"
            "command += (command := [])\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_dict_entries_are_evaluated_in_order:辞書の要素を書かれた順に評価し、後のキーの再束縛が前の起動の判定を変えないことを検証する]
    #   処理: [venv_python を束縛し、起動を含む値の後で危険を消すキーを置く辞書を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dict_entries_are_evaluated_in_order(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "result = {'proc': subprocess.Popen([str(python)]), (python := 'safe'): 0}\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_assignment_value_is_evaluated_before_target_expression:代入で右辺を対象の添字より先に評価し、対象の中の再束縛が右辺の起動を隠さないことを検証する]
    #   処理: [venv_python を束縛し、添字の中で束縛を消す代入の右辺に起動を置いた文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_assignment_value_is_evaluated_before_target_expression(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "results = {}\n"
            "results[(python := 'safe')] = subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_named_expression_keeps_list_element_taint:代入式の値が並びの要素ごとの危険で判定されることを検証する]
    #   処理: [venv_python を束縛し、後の要素が再束縛する並びを代入式で作って起動し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_named_expression_keeps_list_element_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "(command := [str(python), (python := 'other.py')])\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_binary_operand_keeps_left_taint_before_right_rebinding:二項演算の左辺の危険が、右辺の再束縛で失われないことを検証する]
    #   処理: [venv_python を束縛し、左辺に危険を置き右辺で再束縛する連結を起動の引数に渡し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_binary_operand_keeps_left_taint_before_right_rebinding(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "subprocess.Popen([str(python)] + (python := []))\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_exception_inside_expression_reaches_handler:式の途中で起きる例外の時点の危険が、except の中の起動に伝わることを検証する]
    #   処理: [途中で危険を束縛し、後で安全に戻す式を try の中に置き、except で起動して ARCH005 が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_exception_inside_expression_reaches_handler(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "try:\n"
            "    result = ((python := venv_python(root)), 1 / 0, (python := packaged_executable('Touka')))\n"
            "except ZeroDivisionError:\n"
            "    subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_binary_operand_rebinding_to_safe_value_is_not_tainted:二項演算の右辺が安全に再束縛する時、左辺の危険を右辺へ持ち込まないことを検証する]
    #   処理: [venv_python を束縛し、左辺に空の並び、右辺に安全な値へ再束縛する並びを置いて連結し、起動の結果が ARCH005 にならないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_binary_operand_rebinding_to_safe_value_is_not_tainted(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = [] + [(python := packaged_executable('Touka'))]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_comprehension_target_does_not_taint_outer_alias:内包表記の対象が外の同名の別名へ危険を伝えないことを検証する]
    #   処理: [外の容器を別名に入れ、内包表記の対象で同じ名前の容器へ危険を追加してから、外の別名を起動し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_comprehension_target_does_not_taint_outer_alias(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "alias = command\n"
            "[command.append(str(venv_python(root))) for command in [[]]]\n"
            "command.append(packaged_executable('Touka'))\n"
            "subprocess.Popen(alias)\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_path_suffix_attribute_is_not_interpreter_path:拡張子の属性を起動の引数に渡しても、実行ファイルの危険にならないことを検証する]
    #   処理: [venv_python と別の実行ファイルを束縛し、起動の引数に別の実行ファイルと python.suffix を渡し、ARCH005 が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_path_suffix_attribute_is_not_interpreter_path(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "exe = packaged_executable('Touka')\n"
            "subprocess.Popen([str(exe), '--suffix', python.suffix])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_dict_value_keeps_taint_at_evaluation:辞書の値の危険を、評価した時点で判定して起動の展開に伝えることを検証する]
    #   処理: [venv_python を含む値の後で危険を消す値を置く辞書を代入し、** で起動に渡して ARCH005 が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dict_value_keeps_taint_at_evaluation(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "kwargs = {'args': [str(python)], 'cwd': (python := root)}\n"
            "subprocess.Popen(**kwargs)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_named_expression_alias_shares_container_taint:代入式で作った別名への危険な追加が、元の容器の起動に伝わることを検証する]
    #   処理: [空の容器を代入式で別名に入れ、別名へ venv_python を追加してから元の容器で起動し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_named_expression_alias_shares_container_taint(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "(alias := command)\n"
            "alias.append(str(venv_python(root)))\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_formatted_string_keeps_field_taint_before_later_rebinding:f 文字列の前の欄の危険が、後の欄の再束縛で失われないことを検証する]
    #   処理: [venv_python を束縛し、前の欄に危険を置き後の欄で再束縛する f 文字列を shell の起動に渡し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_formatted_string_keeps_field_taint_before_later_rebinding(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = f'{python} {(python := \"other.py\")}'\n"
            "subprocess.Popen(command, shell=True)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_format_spec_expression_is_scanned_for_launches:f 文字列の書式指定の中の起動を、数えることを検証する]
    #   処理: [venv_python を束縛し、書式指定の中で起動を行う f 文字列を print に渡して解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_format_spec_expression_is_scanned_for_launches(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "print(f'{0:{subprocess.Popen([str(python)])}}')\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_except_type_expression_is_scanned_for_launches:except の型の式の中の起動を、例外を捕まえる時の起動として数えることを検証する]
    #   処理: [venv_python を束縛し、except の型の式の中で起動を行う try を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_except_type_expression_is_scanned_for_launches(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "try:\n"
            "    raise ValueError()\n"
            "except (subprocess.Popen([str(python)]), ValueError)[1]:\n"
            "    pass\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_suppressed_exception_state_reaches_code_after_with:contextlib.suppress が抑止した例外の時点の危険が、with の後の起動に伝わることを検証する]
    #   処理: [suppress の中で venv_python を束縛してから例外を投げ、with の後で起動して、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_suppressed_exception_state_reaches_code_after_with(self):
        source = (
            "import subprocess\n"
            "from contextlib import suppress\n"
            "with suppress(ValueError):\n"
            "    python = venv_python(root)\n"
            "    raise ValueError()\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_augmented_rhs_element_keeps_taint_before_later_rebinding:増分代入の右辺の並びの要素の危険が、後の要素の再束縛で失われないことを検証する]
    #   処理: [venv_python を束縛し、右辺の並びの前の要素に危険を置き後の要素で再束縛する増分代入の後に起動して、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_augmented_rhs_element_keeps_taint_before_later_rebinding(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = []\n"
            "command += [str(python), (python := 'other.py')]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_path_suffix_inside_str_is_not_interpreter_path:文字列化した拡張子の属性を、実行ファイルの名前として数えないことを検証する]
    #   処理: [実行ファイルと、パスの拡張子を str で包んで起動の引数に渡し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_path_suffix_inside_str_is_not_interpreter_path(self):
        source = (
            "import subprocess\n"
            "from pathlib import Path\n"
            "subprocess.Popen([packaged_executable('Touka'), '--suffix', str((Path(root) / 'python.exe').suffix)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_comprehension_result_element_keeps_evaluation_taint:内包表記の結果の要素の危険が、評価した時点で判定されることを検証する]
    #   処理: [venv_python を束縛し、結果の並びの後の要素で再束縛する内包表記を作って起動し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_comprehension_result_element_keeps_evaluation_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "commands = [[str(python), (python := 'other.py')] for _ in [0]]\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_for_iterable_element_keeps_taint_before_later_rebinding:for の反復の式の要素が、後の要素での再束縛の前の危険を保つことを検証する]
    #   処理: [venv_python を束縛し、反復の式の先頭の要素で危険を取り、後の要素で名前を付け替える for 文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_for_iterable_element_keeps_taint_before_later_rebinding(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "for exe in [str(python), (python := 'other.py')]:\n"
            "    subprocess.Popen([exe])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_eager_function_annotation_is_scanned_for_launches:遅延評価でない関数の注釈の中の起動を、定義の時点で数えることを検証する]
    #   処理: [venv_python を束縛し、引数の注釈の中で起動を行う関数定義を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_eager_function_annotation_is_scanned_for_launches(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "def f(x: subprocess.Popen([str(python)])):\n"
            "    pass\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_postponed_function_annotation_is_not_scanned:from __future__ import annotations の時は関数の注釈を定義の時点で評価しないことを検証する]
    #   処理: [遅延評価の宣言を置き、venv_python を束縛して注釈の中で起動を行う関数定義を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_postponed_function_annotation_is_not_scanned(self):
        source = (
            "from __future__ import annotations\n"
            "import subprocess\n"
            "python = venv_python(root)\n"
            "def f(x: subprocess.Popen([str(python)])) -> None:\n"
            "    pass\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_annotation_expression_is_scanned_for_launches:注釈付き代入の注釈の中の起動を数えることを検証する]
    #   処理: [venv_python を束縛し、注釈の中で起動を行う注釈付き代入を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_annotation_expression_is_scanned_for_launches(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "x: subprocess.Popen([str(python)]) = 0\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_except_target_replaces_shadowed_taint:except の as の名前が、同名の既存の危険を引き継がないことを検証する]
    #   処理: [危険な変数を用意し、同じ名前を as で受けた例外の値を起動の引数に渡し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_except_target_replaces_shadowed_taint(self):
        source = (
            "import subprocess\n"
            "command = [str(venv_python(root))]\n"
            "try:\n"
            "    raise ValueError('safe')\n"
            "except ValueError as command:\n"
            "    subprocess.Popen([packaged_executable('Touka'), str(command)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_comprehension_rebinding_reaches_next_iteration:内包表記の繰り返しの途中で束縛された危険が、次の回の起動に伝わることを検証する]
    #   処理: [安全な名前から始め、起動の後の要素で venv_python を束縛する内包表記を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_comprehension_rebinding_reaches_next_iteration(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "[(subprocess.Popen([str(python)]), (python := venv_python(root))) for _ in range(2)]\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_chained_comparison_keeps_skipped_taint: 比較の連鎖で評価されないかもしれない代入式が、危険を消さないことを検証する]
    #   処理: [venv_python を束縛し、連鎖した比較の後ろで安全な値に束縛して起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_chained_comparison_keeps_skipped_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "check = 2 < 1 < (python := packaged_executable('Touka'))\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_replaced_filename_is_not_a_path_constant: with_name で捨てられる元の実行ファイル名を、起動する名前として数えないことを検証する]
    #   処理: [python.exe を with_name で Touka.exe に替えた値を起動するソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_replaced_filename_is_not_a_path_constant(self):
        source = (
            "import subprocess\n"
            "exe = (Path(root) / 'python.exe').with_name('Touka.exe')\n"
            "subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_filter_before_next_generator_sees_walrus: 前の for 節の条件で束縛された危険が、後の for 節の反復対象に伝わることを検証する]
    #   処理: [安全な名前から始め、前の条件で venv_python を束縛し、後の for 節でその名前を反復して起動する内包表記を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_filter_before_next_generator_sees_walrus(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "[subprocess.Popen([str(exe)]) for _ in [0] if (python := venv_python(root)) for exe in [python]]\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_starred_element_keeps_taint_before_later_rebinding: *式の中身で取った危険が、後の要素での再束縛の後も残ることを検証する]
    #   処理: [venv_python を束縛し、*式の中のリストの先頭の要素で危険を取り、後の要素で名前を付け替えて起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_starred_element_keeps_taint_before_later_rebinding(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = [*[str(python), (python := 'other.py')]]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_postponed_annotation_is_not_scanned_as_call: 遅延評価される注釈の中の起動を、評価される起動として数えないことを検証する]
    #   処理: [from __future__ import annotations の下で、危険な名前を注釈の中の呼び出しに置く代入文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_postponed_annotation_is_not_scanned_as_call(self):
        source = (
            "from __future__ import annotations\n"
            "import subprocess\n"
            "python = venv_python(root)\n"
            "x: subprocess.Popen([str(python)]) = 0\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_function_local_annotation_is_not_scanned_as_call: 関数内の注釈（評価されない）の中の起動を数えないことを検証する]
    #   処理: [関数の中で、危険な名前を注釈の中の呼び出しに置く代入文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_function_local_annotation_is_not_scanned_as_call(self):
        source = (
            "import subprocess\n"
            "def build(root):\n"
            "    python = venv_python(root)\n"
            "    x: subprocess.Popen([str(python)]) = 0\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_module_annotation_is_still_scanned_as_call: 評価されるモジュールの注釈の中の起動は引き続き数えることを検証する]
    #   処理: [遅延評価なしのモジュールで、危険な名前を注釈の中の呼び出しに置く代入文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_module_annotation_is_still_scanned_as_call(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "x: subprocess.Popen([str(python)]) = 0\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_match_subject_taint_survives_rebinding_in_subject: 対象の式の中で付け替えた後も、評価の時点の危険を case の捕捉に渡すことを検証する]
    #   処理: [venv_python を束縛し、対象の式の中でリストの先頭の要素で危険を取った後に名前を付け替え、捕捉した名前で起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_match_subject_taint_survives_rebinding_in_subject(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "match [str(python), (python := 'other.py')]:\n"
            "    case command:\n"
            "        subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_for_target_subscript_expression_is_scanned: for の対象の添字の中の起動を、反復の代入の時点で数えることを検証する]
    #   処理: [venv_python を束縛し、for の対象の添字の中で起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_for_target_subscript_expression_is_scanned(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "commands = {}\n"
            "for commands[subprocess.Popen([str(python)])] in [0]:\n"
            "    pass\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_with_target_attribute_expression_is_scanned: with の対象の属性の基の式の中の起動を、束縛の時点で数えることを検証する]
    #   処理: [venv_python を束縛し、with の as の対象の添字の中で起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_with_target_expression_is_scanned(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "c = {}\n"
            "with open('x') as c[subprocess.Popen([str(python)])]:\n"
            "    pass\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_comprehension_target_expression_is_scanned: 内包表記の対象の添字の中の起動を数えることを検証する]
    #   処理: [venv_python を束縛し、内包表記の for の対象の添字の中で起動する式を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_comprehension_target_expression_is_scanned(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "commands = {}\n"
            "[0 for commands[subprocess.Popen([str(python)])] in [0]]\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_annotation_sees_assignment_rebinding: 値の代入で束縛した名前を、同じ文の注釈が見ることを検証する]
    #   処理: [安全な名前を、venv のパスで束縛し直す注釈付き代入の文を解析し、注釈の中の起動が ARCH005 として1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_annotation_sees_assignment_rebinding(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "python: subprocess.Popen([str(python)]) = venv_python(root)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_loop_element_mutation_taints_iterable: 反復の要素を変えた値が、反復の対象の容器に伝わることを検証する]
    #   処理: [空の入れ子の容器を反復し、要素に venv のパスを追加した後で、容器の先頭を起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loop_element_mutation_taints_iterable(self):
        source = (
            "import subprocess\n"
            "commands = [[]]\n"
            "for command in commands:\n"
            "    command.append(str(venv_python(root)))\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_loop_element_mutation_with_safe_value_is_clean: 反復の要素に安全な値を加えた時は、起動として数えないことを検証する]
    #   処理: [空の入れ子の容器を反復し、要素に安全な値を追加した後で、容器の先頭を起動する文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_loop_element_mutation_with_safe_value_is_clean(self):
        source = (
            "import subprocess\n"
            "commands = [[]]\n"
            "for command in commands:\n"
            "    command.append('safe.py')\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_annotation_mutation_reaches_next_statement: 注釈の中で変えた容器の中身が、後の文へ伝わることを検証する]
    #   処理: [空の容器を、注釈の中で venv のパスを追加する注釈付き代入の後に起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_annotation_mutation_reaches_next_statement(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "x: command.append(str(venv_python(root))) = 0\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_boolop_operand_rebinding_keeps_taint: and・or の被演算子で危険を取った後に名前を付け替えても、結果の値の危険を失わないことを検証する]
    #   処理: [venv_python を束縛し、or の左の被演算子の中で危険を取った後に名前を付け替え、結果の列で起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_boolop_operand_rebinding_keeps_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = [str(python), (python := 'other.py')] or []\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_boolop_with_safe_operands_is_clean: and・or の被演算子が安全な値だけなら、起動として数えないことを検証する]
    #   処理: [安全な列を or で合わせ、結果の列で起動する文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_boolop_with_safe_operands_is_clean(self):
        source = "import subprocess\ncommand = ['safe.py'] or []\nsubprocess.Popen(command)\n"
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_boolop_first_operand_rebinding_is_not_flagged: 最初の被演算子で安全な名前へ付け替えた後の起動を、古い危険で数えないことを検証する]
    #   処理: [venv_python を束縛し、or の最初の被演算子で安全な値へ付け替えてから、その名前で起動する文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_boolop_first_operand_rebinding_is_not_flagged(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "print((python := packaged_executable('Touka')) or [])\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_ifexp_branch_rebinding_keeps_taint: 条件式の枝で危険を取った後に名前を付け替えても、結果の値の危険を失わないことを検証する]
    #   処理: [venv_python を束縛し、if 式の枝の中で危険を取った後に名前を付け替え、結果の列で起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_ifexp_branch_rebinding_keeps_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = [str(python), (python := 'other.py')] if enabled else (python := [])\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_ifexp_with_safe_branches_is_clean: 条件式の枝が安全な値だけなら、起動として数えないことを検証する]
    #   処理: [安全な値を if 式の枝に置いた代入の後で、結果の列を起動する文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_ifexp_with_safe_branches_is_clean(self):
        source = (
            "import subprocess\n"
            "command = ['safe.py'] if enabled else []\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_container_literal_captures_mutable_name: 並びの値に入れた名前の容器を、後で変えた中身が容器へ伝わることを検証する]
    #   処理: [空の列を並びに入れてから、元の列へ venv のパスを追加し、並びの先頭を起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_container_literal_captures_mutable_name(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "commands = [command]\n"
            "command.append(str(venv_python(root)))\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_container_literal_with_safe_value_is_clean: 並びに入れた容器へ安全な値を加えた時は、起動として数えないことを検証する]
    #   処理: [空の列を並びに入れてから、元の列へ安全な値を追加し、並びの先頭を起動する文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_container_literal_with_safe_value_is_clean(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "commands = [command]\n"
            "command.append('safe.py')\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_module_attribute_annotation_is_scanned_as_call: モジュールの属性の注釈は評価されるので、その中の起動を数えることを検証する]
    #   処理: [venv のパスを束縛し、モジュールの属性の注釈の中で起動する文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Python 3.11.18 で、モジュールの属性の注釈が評価されることを確認済み]
    # }
    def test_module_attribute_annotation_is_scanned_as_call(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "c = object()\n"
            "c.x: subprocess.Popen([str(python)]) = 0\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_nested_predicate_in_launch_argument_is_not_a_path: 起動引数の中のファイル判定（str(os.path.isfile(python))）は、起動される値にならないことを検証する]
    #   処理: [venv のパスを束縛し、判定の結果を文字列にして起動の引数に入れる文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [判定の結果は真偽値なので、判定の対象のパスは起動される値にならない（Codex の P2 指摘への対応）]
    # }
    def test_nested_predicate_in_launch_argument_is_not_a_path(self):
        source = (
            "import os\n"
            "import subprocess\n"
            "python = venv_python(root)\n"
            "subprocess.Popen([packaged_executable('Touka'), '--available', str(os.path.isfile(python))])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_nested_predicate_variants_are_not_paths: ファイル判定の別の形（os.path.isdir・Path.exists）も起動引数の中で数えないことを検証する]
    #   処理: [venv のパスを束縛し、isdir と exists の判定結果を起動の引数に入れる文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [判定の名前は PATH_PREDICATE_CALLS の末尾の名前で照合する]
    # }
    def test_nested_predicate_variants_are_not_paths(self):
        source = (
            "import os\n"
            "import subprocess\n"
            "python = venv_python(root)\n"
            "subprocess.Popen([packaged_executable('Touka'), str(os.path.isdir(python)), str(python.exists())])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_nested_path_next_to_predicate_is_still_flagged: 判定と同じ引数の中でも、判定の外にあるパスは従来どおり数えることを検証する]
    #   処理: [venv のパスを束縛し、判定の結果と生のパスを並べて起動の引数に入れる文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [判定の除外が、判定の外の危険な値まで消さないことを確かめる対照]
    # }
    def test_nested_path_next_to_predicate_is_still_flagged(self):
        source = (
            "import os\n"
            "import subprocess\n"
            "python = venv_python(root)\n"
            "subprocess.Popen([packaged_executable('Touka'), str(os.path.isfile(python)), str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_assigned_predicate_stays_clean: 判定の結果を先に変数へ入れて起動の引数に渡しても、ARCH005が出ないことを検証する]
    #   処理: [venv のパスを束縛し、判定の結果を変数に入れてから起動の引数に入れる文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [既存の挙動（代入された判定は危険を持ち込まない）を崩していないことの対照]
    # }
    def test_assigned_predicate_stays_clean(self):
        source = (
            "import os\n"
            "import subprocess\n"
            "python = venv_python(root)\n"
            "flag = os.path.isfile(python)\n"
            "subprocess.Popen([packaged_executable('Touka'), '--available', str(flag)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_subscript_keeps_captured_interpreter_taint: 添字で選ぶ前の容器の要素が、後の再束縛の後でも起動の危険を保つことを検証する]
    #   処理: [venv のパスを束縛し、容器の要素で起動するパスを作ってから、後の要素で同じ名前を再束縛し、添字の結果を起動する文を解析して、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。添字の結果の危険を、最後の束縛ではなく評価した時点の危険で判定する]
    # }
    def test_subscript_keeps_captured_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "command = [str(python), (python := 'other.py')][0]\n"
            "subprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_subscript_of_safe_container_is_clean: 危険を持たない容器から添字で取り出した値は、起動しても ARCH005 にならないことを検証する]
    #   処理: [安全な名前だけの容器から添字で値を取り出して起動する文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [添字の処理を入れても、危険のない値を誤って危険にしないことの対照]
    # }
    def test_subscript_of_safe_container_is_clean(self):
        source = (
            "import subprocess\ncommand = ['safe.py', 'other.py'][0]\nsubprocess.Popen(command)\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_except_star_handler_state_reaches_later_handler: except* で一致した節の本体の危険が、後の節へ渡ることを検証する]
    #   処理: [安全な名前を束縛し、except* の前の節で venv のパスを束縛し、後の節で起動する文を解析して、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。except* は一致した節が順に実行されうるので、節を択一として扱わない]
    # }
    def test_except_star_handler_state_reaches_later_handler(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "try:\n"
            "    raise ExceptionGroup('group', [ValueError(), TypeError()])\n"
            "except* ValueError:\n"
            "    python = venv_python(root)\n"
            "except* TypeError:\n"
            "    subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_plain_except_handlers_stay_alternatives: 通常の except は1つの節しか実行されないので、前の節の危険を後の節へ渡さないことを検証する]
    #   処理: [except* の例と同じ文の except* を except に変えて解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [except* だけに効く規則が、通常の except を巻き込まないことの対照]
    # }
    def test_plain_except_handlers_stay_alternatives(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "try:\n"
            "    raise ExceptionGroup('group', [ValueError(), TypeError()])\n"
            "except ValueError:\n"
            "    python = venv_python(root)\n"
            "except TypeError:\n"
            "    subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_except_star_raising_handler_state_reaches_later_handler: except* の節が例外を投げても、その節の途中の危険が後の節へ渡ることを検証する]
    #   処理: [安全な名前を束縛し、except* の前の節で venv のパスを束縛してから例外を投げ、後の節で起動する文を解析して、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。例外で抜けた節は本体の戻り値が無いため、_record で集めた例外側の状態を使う]
    # }
    def test_except_star_raising_handler_state_reaches_later_handler(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "try:\n"
            "    raise ExceptionGroup('group', [ValueError(), TypeError()])\n"
            "except* ValueError:\n"
            "    python = venv_python(root)\n"
            "    raise RuntimeError()\n"
            "except* TypeError:\n"
            "    subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_plain_except_raising_handler_stays_alternative: 通常の except が例外を投げても、後の節へ危険を渡さないことを検証する]
    #   処理: [上の例の except* を except に変えて解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [except* だけに効く規則が、通常の except を巻き込まないことの対照]
    # }
    def test_plain_except_raising_handler_stays_alternative(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "try:\n"
            "    raise ExceptionGroup('group', [ValueError(), TypeError()])\n"
            "except ValueError:\n"
            "    python = venv_python(root)\n"
            "    raise RuntimeError()\n"
            "except TypeError:\n"
            "    subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_comprehension_target_mutation_reaches_iterable_container: 内包表記の対象の要素の変更が、反復対象の容器の中身の変更として伝わることを検証する]
    #   処理: [空の容器を要素に持つ容器を作り、内包表記の対象でその要素へ venv のパスを入れてから、容器の最初の要素で起動する文を解析して、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。for 文の版と同じ結果になることを確かめる]
    # }
    def test_comprehension_target_mutation_reaches_iterable_container(self):
        source = (
            "import subprocess\n"
            "commands = [[]]\n"
            "root = 1\n"
            "[command.append(str(venv_python(root))) for command in commands]\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_comprehension_target_of_unrelated_container_is_clean: 内包表記の対象が別の容器の要素のとき、起動する容器へ危険を伝えないことを検証する]
    #   処理: [別の容器の要素へ venv のパスを入れる内包表記を書き、起動する別の容器の最初の要素で起動する文を解析して、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [内包表記の対象の別名を結び直しても、無関係な容器へ危険を広げないことの対照]
    # }
    def test_comprehension_target_of_unrelated_container_is_clean(self):
        source = (
            "import subprocess\n"
            "commands = [[]]\n"
            "other = [[]]\n"
            "root = 1\n"
            "[command.append(str(venv_python(root))) for command in other]\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_shell_command_string_executable_is_classified: コマンドの文字列の先頭の実行ファイルが venv の Python なら、引数があっても ARCH005 になることを検証する]
    #   処理: [venv の Python のパスと引数を1つの文字列に書いて変数に入れ、シェル経由で起動する文を解析して、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。先頭の語だけを実行ファイルとして見る]
    # }
    def test_shell_command_string_executable_is_classified(self):
        source = (
            "import subprocess\nsubprocess.Popen('/tmp/venv/bin/python other.py', shell=True)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_shell_command_of_safe_program_is_clean: 安全なプログラムを起動するシェル経由のコマンドは、ARCH005 にならないことを検証する]
    #   処理: [安全なプログラムの文字列をシェル経由で起動する文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [先頭の語を見る規則が、無関係なコマンドを巻き込まないことの対照]
    # }
    def test_shell_command_of_safe_program_is_clean(self):
        source = "import subprocess\nsubprocess.Popen('git status', shell=True)\n"
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_comprehension_shadowing_iterable_keeps_outer_mutation: 内包表記の対象が反復対象と同じ名前でも、要素の変更を外の容器へ残すことを検証する]
    #   処理: [空の容器を要素に持つ容器を作り、同じ名前の対象で venv のパスを入れてから、容器の最初の要素で起動する文を解析して、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。対象の名前が外の容器を指す場合は、外の名前の危険を消さない]
    # }
    def test_comprehension_shadowing_iterable_keeps_outer_mutation(self):
        source = (
            "import subprocess\n"
            "commands = [[]]\n"
            "root = 1\n"
            "[commands.append(str(venv_python(root))) for commands in commands]\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_message_argument_starting_with_python_path_is_clean: 起動するプログラムの引数の文字列が Python のパスで始まっても、ARCH005 にならないことを検証する]
    #   処理: [パッケージ済みの実行ファイルに、Python のパスで始まるメッセージを引数として渡す文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。シェル経由の判定を、shell=True の直書きの起動だけに限る]
    # }
    def test_message_argument_starting_with_python_path_is_clean(self):
        source = (
            "import subprocess\n"
            "subprocess.Popen([packaged_executable('Touka'), '--message', '/tmp/venv/bin/python was not found'])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_definition_replaces_stale_interpreter_taint: 同じ名前の関数の定義が、前の危険な値を置き換えることを検証する]
    #   処理: [venv のパスを入れた名前を、同じ名前の関数の定義で置き換えてから、パッケージ済みの実行ファイルとその名前を起動する文を解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。定義は名前に新しい値を束縛する]
    # }
    def test_definition_replaces_stale_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "root = 1\n"
            "command = [str(venv_python(root))]\n"
            "def command():\n"
            "    pass\n"
            "subprocess.Popen([packaged_executable('Touka'), str(command)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_quoted_shell_path_with_spaces_is_classified: 空白を含む引用符付きの venv のパスをシェル経由で起動する文で、ARCH005 が1件出ることを検証する]
    #   処理: [引用符で囲んだ空白入りのパスで Python を起動するシェル文を解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。先頭の語を空白で割らず、引用符の中を1語として扱う]
    # }
    def test_quoted_shell_path_with_spaces_is_classified(self):
        source = (
            "import subprocess\n"
            "subprocess.Popen('\"/tmp/venv with space/bin/python\" other.py', shell=True)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_subscript_extracted_alias_reaches_container_launch: 添字で取り出した可変の別名への追加が、元の容器を起動する行に届くことを検証する]
    #   処理: [容器の要素を別名に代入し、別名へ venv_python を追加してから、元の容器で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。添字で取り出した名前を、取り出し元の容器と結ぶ]
    # }
    def test_subscript_extracted_alias_reaches_container_launch(self):
        source = (
            "import subprocess\n"
            "commands = [[]]\n"
            "command = commands[0]\n"
            "command.append(str(venv_python(root)))\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_safe_subscript_alias_is_clean: 添字で取り出した別名に安全な値を入れても、ARCH005 にならないことを検証する]
    #   処理: [容器の要素を別名に代入し、別名へ安全な値を追加してから、容器で起動するソースを解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [添字の結びつけが、無関係な値まで危険にしないことの対照]
    # }
    def test_safe_subscript_alias_is_clean(self):
        source = (
            "import subprocess\n"
            "commands = [[]]\n"
            "command = commands[0]\n"
            "command.append('git')\n"
            "subprocess.Popen(commands[0])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_versioned_suffix_keeps_interpreter_taint: 版の数字の拡張子への置換でも、Python の実行ファイルの危険が残ることを検証する]
    #   処理: [python3.11 のパスを with_suffix で数字の拡張子に置き換えて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。数字で始まる拡張子は、版の部分を残して別の Python 名になりうる]
    # }
    def test_versioned_suffix_keeps_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "from pathlib import Path\n"
            "python = Path('/tmp/venv/bin/python3.11')\n"
            "exe = python.with_suffix('.11')\n"
            "subprocess.Popen([str(exe)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_import_replaces_stale_interpreter_taint: import で名前を別のモジュールに置き換えた後は、前の実行環境の Python の危険が残らないことを検証する]
    #   処理: [Python のパスを名前に入れてから、同じ名前を import で置き換え、その名前を引数に渡して起動するソースを解析し、ARCH005 が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。定義の再束縛と同じく、import の束縛も前の危険を失わせる]
    # }
    def test_import_replaces_stale_interpreter_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "import math as python\n"
            "subprocess.Popen([packaged_executable('Touka'), str(python)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_comprehension_iterable_keeps_evaluated_taint: 内包表記の反復対象が、後の要素で再束縛される前の実行環境の Python を保つことを検証する]
    #   処理: [Python のパスを含む並びを内包表記の反復対象にし、その後の要素で同じ名前を再束縛してから、内包表記の結果で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。反復対象は評価した時点の危険で判定する]
    # }
    def test_comprehension_iterable_keeps_evaluated_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "commands = [exe for exe in [str(python), (python := 'other.py')]]\n"
            "subprocess.Popen(commands)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_irrefutable_match_case_drops_unmatched_taint: ガードのない全てを受ける case の後は、どの case にも一致しない経路の危険を残さないことを検証する]
    #   処理: [Python のパスを名前に入れてから、case _ だけの match で同じ名前を別の実行ファイルに置き換え、その名前で起動するソースを解析し、ARCH005 が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。case _ は必ず一つの本体を実行するので、置き換えられない経路の危険は残さない]
    # }
    def test_irrefutable_match_case_drops_unmatched_taint(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "match mode:\n"
            "    case _:\n"
            "        python = packaged_executable('Touka')\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_attribute_assigned_alias_reaches_launch: 属性へ代入した可変の容器への追加が、属性を通した起動に届くことを検証する]
    #   処理: [空の容器を変数に入れ、属性へ代入してから、変数へ venv_python を追加し、属性の値で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。属性への代入も、受け手と代入された名前を結ぶ]
    # }
    def test_attribute_assigned_alias_reaches_launch(self):
        source = (
            "import subprocess\n"
            "command = []\n"
            "holder.command = command\n"
            "command.append(str(venv_python(root)))\n"
            "subprocess.Popen(holder.command)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_comprehension_local_iterable_does_not_leak_taint: 内包表記の中で前の対象を反復しても、外の同名の変数の危険を失わせず、内包表記の中の危険を外へ残さないことを検証する]
    #   処理: [外の名前を安全な値にし、内包表記の中で venv_python を反復する対象へ束縛してから、外の名前で起動するソースを解析し、ARCH005が出ないことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    #   補足: [Codex の P2 指摘への対応。前の対象を指す反復対象は、外の容器ではないので危険を外へ残さない]
    # }
    def test_comprehension_local_iterable_does_not_leak_taint(self):
        source = (
            "import subprocess\n"
            "python = packaged_executable('Touka')\n"
            "letters = [c for python in [str(venv_python(root))] for c in python]\n"
            "subprocess.Popen([str(python)])\n"
        )
        self.assertEqual(self._rules(source), [])


if __name__ == "__main__":
    unittest.main()
