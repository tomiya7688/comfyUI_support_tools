import contextlib
import io
import unittest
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


if __name__ == "__main__":
    unittest.main()
