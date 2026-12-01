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

    def test_detects_python_exe_path_variable(self):
        # Issue #446 の NG 例2: Scripts/python.exe を組み立てて実行する
        source = (
            "import subprocess\n"
            "python = Path(root) / 'Scripts/python.exe'\n"
            "subprocess.run([str(python), 'tool.py'])\n"
        )
        rules = [item.rule for item in app_boundary_check.scan_source("scripts/backend/example.py", source)]
        self.assertEqual(rules, ["ARCH005"])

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
