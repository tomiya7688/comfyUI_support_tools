import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.completion import local_precheck


# {
# 責務: [ LocalPrecheckPlanTests: plan_precheckの対象抽出と空planの挙動を検証する ]
# フィールド: [ ]
# 処理: [ 1: .py抽出を検証する, 2: 空入力を検証する, 3: .py無しを検証する ]
# }
class LocalPrecheckPlanTests(unittest.TestCase):
    # {
    # 責務: [ test_plan_precheck_filters_to_python_files: .py以外を除外して2種のcommandを作ることを検証する ]
    # 処理: [ 1: 混在一覧でplanを作る, 2: py_compileの引数を確認する, 3: ruff checkの引数を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ none: 戻り値なし ]
    # }
    def test_plan_precheck_filters_to_python_files(self):
        plan = local_precheck.plan_precheck(
            ["README.md", "tools/a.py", "doc/b.txt", "tests/test_x.py"]
        )

        self.assertEqual(len(plan), 2)
        compile_command, ruff_command = plan
        self.assertEqual(compile_command[1:3], ["-m", "py_compile"])
        self.assertEqual(compile_command[3:], ["tools/a.py", "tests/test_x.py"])
        self.assertEqual(ruff_command[1:4], ["-m", "ruff", "check"])
        self.assertEqual(ruff_command[4:], ["tools/a.py", "tests/test_x.py"])

    # {
    # 責務: [ test_plan_precheck_empty_list_gives_empty_plan: 空入力では空planになることを検証する ]
    # 処理: [ 1: 空一覧でplanを作る, 2: 空planか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ none: 戻り値なし ]
    # }
    def test_plan_precheck_empty_list_gives_empty_plan(self):
        self.assertEqual(local_precheck.plan_precheck([]), [])

    # {
    # 責務: [ test_plan_precheck_without_python_files_gives_empty_plan: .py無しの一覧で空planになることを検証する ]
    # 処理: [ 1: 非Python一覧でplanを作る, 2: 空planか確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ none: 戻り値なし ]
    # }
    def test_plan_precheck_without_python_files_gives_empty_plan(self):
        self.assertEqual(local_precheck.plan_precheck(["doc/a.md", "x.json"]), [])


# {
# 責務: [ LocalPrecheckMainTests: main の空差分時の挙動を検証する ]
# フィールド: [ ]
# 処理: [ 1: 空差分で0が返ることを検証する ]
# }
class LocalPrecheckMainTests(unittest.TestCase):
    # {
    # 責務: [ test_main_with_empty_diff_returns_zero: 差分が空ならsubprocessを呼ばず0を返すことを検証する ]
    # 処理: [ 1: 差分取得helperを空一覧に差し替える, 2: mainを実行する, 3: 戻り値とsubprocess未実行を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ none: 戻り値なし ]
    # }
    def test_main_with_empty_diff_returns_zero(self):
        with (
            mock.patch.object(local_precheck, "_git_changed_files", return_value=[]),
            mock.patch.object(local_precheck.subprocess, "run") as run,
        ):
            with contextlib.redirect_stdout(io.StringIO()):
                code = local_precheck.main([])

        self.assertEqual(code, 0)
        run.assert_not_called()


# {
# 責務: [ LocalPrecheckGitNamesTests: _run_git_names が非ASCIIのファイル名を正しく返すことを実gitで検証する ]
# フィールド: [ ]
# 処理: [ 1: 一時リポジトリで日本語名のファイルを追加する, 2: 変更一覧に日本語名がそのまま残ることを確認する ]
# }
class LocalPrecheckGitNamesTests(unittest.TestCase):
    # {
    # 責務: [ setUp: 一時リポジトリを作り、初回コミットを行いカレントを移す ]
    # 処理: [ 1: 一時ディレクトリを作る, 2: git initとコミットを行う, 3: カレントを一時ディレクトリへ移す ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ none: 戻り値なし ]
    # 副作用: [ カレントディレクトリを変更する（tearDownで戻す） ]
    # }
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._origin_cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self._git("init", "-q")
        Path("a.py").write_text("x = 1\n", encoding="utf-8")
        self._git("add", "a.py")
        self._git("commit", "-q", "-m", "init")

    # {
    # 責務: [ tearDown: カレントを戻し、一時リポジトリを削除する ]
    # 処理: [ 1: 元のカレントへ戻す, 2: 一時ディレクトリを破棄する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ none: 戻り値なし ]
    # 副作用: [ カレントディレクトリを戻す ]
    # }
    def tearDown(self):
        os.chdir(self._origin_cwd)
        self._tmp.cleanup()

    # {
    # 責務: [ _git: 一時リポジトリでgitコマンドを実行する ]
    # 処理: [ 1: 作者情報を-cで渡してgitを実行する, 2: 失敗時は例外にする ]
    # 引数: [ self: テストケース, args: gitへ渡す引数 ]
    # 戻り値: [ none: 戻り値なし ]
    # 副作用: [ 一時リポジトリにコミット等を作る ]
    # }
    def _git(self, *args):
        subprocess.run(
            ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *args],
            check=True,
            capture_output=True,
        )

    # {
    # 責務: [ test_non_ascii_name_survives_run_git_names: 日本語のファイル名が変更一覧にそのまま残ることを検証する ]
    # 処理: [ 1: 日本語名のファイルを追加してコミットする, 2: HEAD~1..HEADの変更一覧を取得する, 3: 日本語名がそのまま含まれることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ none: 戻り値なし ]
    # }
    def test_non_ascii_name_survives_run_git_names(self):
        name = "テスト用ファイル.py"
        Path(name).write_text("y = 2\n", encoding="utf-8")
        self._git("add", name)
        self._git("commit", "-q", "-m", "add")

        names = local_precheck._run_git_names(["HEAD~1", "HEAD"])

        self.assertEqual(names, [name])

    # {
    # 責務: [ test_non_ascii_python_file_is_planned: 日本語名の.pyがprecheckの対象に残ることを検証する ]
    # 処理: [ 1: 日本語名の.pyを変更一覧に入れてplanを作る, 2: py_compileの対象に含まれることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ none: 戻り値なし ]
    # }
    def test_non_ascii_python_file_is_planned(self):
        name = "検査対象.py"
        plan = local_precheck.plan_precheck([name, "README.md"])

        self.assertEqual(plan[0][3:], [name])
        self.assertEqual(plan[1][4:], [name])


if __name__ == "__main__":
    unittest.main()
