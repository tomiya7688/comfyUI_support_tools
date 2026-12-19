import json
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).parents[3]
MODULE_DIR = REPOSITORY_ROOT / "tools" / "architecture"
sys.path.insert(0, str(MODULE_DIR))

import app_boundary_check  # noqa: E402

EMBEDDED_START_PATH = "scripts/backend/embedded_start_webui.py"


# {
#   責務: [AppBoundaryIndirectInterpreterTests: venv_python の戻り値や Scripts/python.exe の変数を経由する起動の検出と、既知負債の基準を検証する]
#   フィールド: [なし: 各testで入力のソースを作る]
# }
class AppBoundaryIndirectInterpreterTests(unittest.TestCase):
    # {
    #   責務: [_rules: ソースを解析し、見つかった規則の一覧を返す]
    #   処理: [scripts/backend の例のパスで scan_source を呼び、違反の規則名を順に集める]
    #   引数: [source: 解析するソース]
    #   戻り値: [list[str]: 違反の規則名の一覧]
    # }
    def _rules(self, source: str) -> list[str]:
        return [
            item.rule
            for item in app_boundary_check.scan_source("scripts/backend/example.py", source)
        ]

    # {
    #   責務: [test_venv_python_variable_passed_to_popen_is_detected: venv_python の戻り値を変数に入れて Popen へ渡す起動を検出することを検証する]
    #   処理: [venv_python の結果を変数に代入し、その変数を Popen の先頭要素に渡すソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_venv_python_variable_passed_to_popen_is_detected(self):
        source = (
            "import subprocess\n"
            "python = venv_python(root)\n"
            "subprocess.Popen([str(python), 'x.py'])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_scripts_python_path_variable_is_detected: Scripts/python.exe を組み立てた変数による起動を検出することを検証する]
    #   処理: [Path で Scripts/python.exe を組み立てて変数に入れ、subprocess.run で起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_scripts_python_path_variable_is_detected(self):
        source = (
            "import subprocess\n"
            "python = Path(root) / 'Scripts' / 'python.exe'\n"
            "subprocess.run([str(python), 'x.py'])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_split_scripts_path_variable_is_detected: 代入を分けて組み立てた Scripts/python.exe のパスによる起動を検出することを検証する]
    #   処理: [基底のディレクトリを別の変数に入れ、そこから python.exe を組み立てて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_split_scripts_path_variable_is_detected(self):
        source = (
            "import subprocess\n"
            "base = Path(root) / 'venv'\n"
            "python = base / 'Scripts' / 'python.exe'\n"
            "subprocess.Popen([python, 'x.py'])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_assembly_function_without_launch_name_is_detected: 起動を表さない名前の組み立て関数の戻り値を起動へ渡す経路を検出することを検証する]
    #   処理: [venv_python の結果を build_cmd へ渡し、その戻り値を Popen へ渡すソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_assembly_function_without_launch_name_is_detected(self):
        source = (
            "import subprocess\n"
            "python_path = venv_python(root)\n"
            "cmd = build_cmd(str(python_path), 'x.py', flags)\n"
            "subprocess.Popen(cmd)\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_launch_spec_script_with_venv_interpreter_is_detected: .py の起動スクリプト名を持つ launch spec を venv の Python で起動する経路を検出することを検証する]
    #   処理: [launch spec から script 名を取り、venv_python と組み合わせて起動するソースを解析し、ARCH005が1件出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_launch_spec_script_with_venv_interpreter_is_detected(self):
        source = (
            "import subprocess\n"
            "launch_spec = get_spec()\n"
            "launch_py = RUNTIME_DIR / launch_spec.launch_script_name\n"
            "subprocess.Popen([str(venv_python(root)), str(launch_py)])\n"
        )
        self.assertEqual(self._rules(source), ["ARCH005"])

    # {
    #   責務: [test_packaged_executable_variable_is_not_flagged: 既知の packaged executable helper の結果を起動しても違反にしないことを検証する]
    #   処理: [packaged_executable("Touka") の結果を変数に入れて Popen へ渡すソースを解析し、違反が無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_packaged_executable_variable_is_not_flagged(self):
        source = (
            "import subprocess\n"
            "exe = packaged_executable('Touka')\n"
            "subprocess.Popen([str(exe), '--port', '7860'])\n"
        )
        self.assertEqual(self._rules(source), [])

    # {
    #   責務: [test_embedded_start_webui_debt_is_one_arch005: 既知負債の embedded_start_webui.py が ARCH005 を1件だけ出すことを検証する]
    #   処理: [実ファイルのソースを解析し、ARCH005 が1件だけ出て、起動の行が Popen の行であることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_embedded_start_webui_debt_is_one_arch005(self):
        source = (REPOSITORY_ROOT / EMBEDDED_START_PATH).read_text(encoding="utf-8")
        found = app_boundary_check.scan_source(EMBEDDED_START_PATH, source)
        self.assertEqual([item.rule for item in found], ["ARCH005"])
        lines = source.splitlines()
        # 起動を表す組み立て関数 build_launch_command へ venv の Python を渡す行が検出位置になる
        self.assertIn("build_launch_command(str(python_path)", lines[found[0].line - 1])

    # {
    #   責務: [test_repository_gate_passes_with_recorded_debt: 既知負債を基準へ登録した現在のリポジトリでゲートが通ることを検証する]
    #   処理: [リポジトリ全体を、登録済みの baseline で走査し、エラーが無いことを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_repository_gate_passes_with_recorded_debt(self):
        _, errors = app_boundary_check.scan_repository(REPOSITORY_ROOT)
        self.assertEqual(errors, [])

    # {
    #   責務: [test_repository_gate_fails_without_debt_record: 基準が空なら既知負債の ARCH005 でゲートが失敗することを検証する]
    #   処理: [空の baseline を一時ファイルに書き、リポジトリ全体を走査して、embedded_start_webui.py の ARCH005 がエラーになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_repository_gate_fails_without_debt_record(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            empty_baseline = Path(temp_dir) / "baseline.json"
            empty_baseline.write_text(json.dumps({"allow": []}), encoding="utf-8")
            _, errors = app_boundary_check.scan_repository(REPOSITORY_ROOT, empty_baseline)
        self.assertIn(f"{EMBEDDED_START_PATH} ARCH005: 1 violation(s), baseline allows 0", errors)


if __name__ == "__main__":
    unittest.main()
