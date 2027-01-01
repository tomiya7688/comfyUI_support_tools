from pathlib import Path
import sys
import unittest
from unittest import mock

MODULE_DIR = Path(__file__).parents[3] / "tools" / "completion"
sys.path.insert(0, str(MODULE_DIR))

import completion_gate  # noqa: E402

PASS = 0
FAIL = 1


# {
# 責務: [ _patch_all: 完了ゲートの全検査をモック化するpatchを作る ]
# 処理: [ 1: 検査名ごとに指定の戻り値を持つpatchを作る, 2: 未指定の検査は0（PASS）にする ]
# 引数: [ results: 検査関数名から戻り値コードへの辞書 ]
# 戻り値: [ patches: 検査関数名からmock.patchへの辞書 ]
# 補足: 検査の失敗を再現するテストでは、対象の検査だけを上書きする
# }
def _patch_all(results: dict[str, int]):
    names = {
        "compile_check": "compile",
        "quality_check": "quality",
        "test_check": "tests",
        "generated_docs_check": "docs",
        "architecture_check": "architecture",
        "upd_architecture_check": "upd",
        "diff_check": "diff",
    }
    patches = {}
    for attr, label in names.items():
        returncode = results.get(attr, PASS)
        patches[attr] = mock.patch.object(
            completion_gate, attr, return_value=completion_gate.CheckResult(label, returncode)
        )
    return patches


# {
# 責務: [ CompletionGateTests: 完了ゲートの判定結果と、各検査の成否の扱いを検証する ]
# フィールド: [ ]
# }
class CompletionGateTests(unittest.TestCase):
    # {
    # 責務: [ _run_main: 全検査をモック化した状態で完了ゲートmainを実行する ]
    # 処理: [ 1: _patch_allでpatchを開始する, 2: mainを実行する, 3: patchを必ず停止する ]
    # 引数: [ argv: mainへ渡す引数, results: 戻り値を上書きする検査の辞書 ]
    # 戻り値: [ exit_code: mainの終了コード, mocks: 検査名からmockへの辞書 ]
    # 副作用: [ 検査関数をモックに差し替えてから元に戻す ]
    # }
    def _run_main(self, argv, results=None):
        patches = _patch_all(results or {})
        mocks = {}
        started = []
        try:
            for attr, patch in patches.items():
                mocks[attr] = patch.start()
                started.append(patch)
            exit_code = completion_gate.main(argv)
        finally:
            for patch in started:
                patch.stop()
        return exit_code, mocks

    # {
    # 責務: [ test_runs_all_checks_even_after_a_failure: 1件失敗しても後続検査が全て実行されることを確認する ]
    # 処理: [ 1: compile検査をFAILにする, 2: mainを実行する, 3: 終了コードと後続検査の呼び出しを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_runs_all_checks_even_after_a_failure(self):
        exit_code, mocks = self._run_main([], {"compile_check": FAIL})
        self.assertEqual(exit_code, FAIL)
        for attr in ("quality_check", "test_check", "generated_docs_check",
                     "architecture_check", "upd_architecture_check", "diff_check"):
            mocks[attr].assert_called_once()

    # {
    # 責務: [ test_fails_when_generated_docs_are_stale: 生成文書の不整合で失敗し、後続が実行されることを確認する ]
    # 処理: [ 1: docs検査をFAILにする, 2: mainを実行する, 3: 終了コードと後続検査の呼び出しを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_fails_when_generated_docs_are_stale(self):
        exit_code, mocks = self._run_main([], {"generated_docs_check": FAIL})
        self.assertEqual(exit_code, FAIL)
        mocks["architecture_check"].assert_called_once()
        mocks["diff_check"].assert_called_once()

    # {
    # 責務: [ test_fails_on_architecture_violation: アーキテクチャ違反で失敗することを確認する ]
    # 処理: [ 1: architecture検査をFAILにする, 2: mainを実行する, 3: 終了コードと後続のUPD検査の呼び出しを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_fails_on_architecture_violation(self):
        exit_code, mocks = self._run_main([], {"architecture_check": FAIL})
        self.assertEqual(exit_code, FAIL)
        mocks["upd_architecture_check"].assert_called_once()

    # {
    # 責務: [ test_fails_on_upd_architecture_violation: UPD違反で失敗することを確認する ]
    # 処理: [ 1: upd検査をFAILにする, 2: mainを実行する, 3: 終了コードと後続のdiff検査の呼び出しを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_fails_on_upd_architecture_violation(self):
        exit_code, mocks = self._run_main([], {"upd_architecture_check": FAIL})
        self.assertEqual(exit_code, FAIL)
        mocks["diff_check"].assert_called_once()

    # {
    # 責務: [ test_passes_when_every_check_passes: 全検査PASSで成功終了することを確認する ]
    # 処理: [ 1: 全検査をPASSにする, 2: mainを実行する, 3: 終了コードとtest検査の呼び出しを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_passes_when_every_check_passes(self):
        exit_code, mocks = self._run_main([])
        self.assertEqual(exit_code, PASS)
        mocks["test_check"].assert_called_once()

    # {
    # 責務: [ test_skip_tests_does_not_run_test_check: --skip-testsでテスト検査を省くことを確認する ]
    # 処理: [ 1: --skip-testsを指定してmainを実行する, 2: 終了コードとテスト検査の非呼び出し、他検査の呼び出しを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_skip_tests_does_not_run_test_check(self):
        exit_code, mocks = self._run_main(["--skip-tests"])
        self.assertEqual(exit_code, PASS)
        mocks["test_check"].assert_not_called()
        mocks["quality_check"].assert_called_once()
        mocks["generated_docs_check"].assert_called_once()

    # {
    # 責務: [ test_exception_in_a_check_is_counted_as_failure: 検査の例外がFAILとして集計されることを確認する ]
    # 処理: [ 1: quality検査が例外を送出するようにする, 2: mainを実行する, 3: 終了コードがFAILであることを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_exception_in_a_check_is_counted_as_failure(self):
        patches = _patch_all({})
        patches["quality_check"] = mock.patch.object(
            completion_gate, "quality_check", side_effect=OSError("missing interpreter")
        )
        started = []
        try:
            for patch in patches.values():
                patch.start()
                started.append(patch)
            exit_code = completion_gate.main([])
        finally:
            for patch in started:
                patch.stop()
        self.assertEqual(exit_code, FAIL)

    # {
    # 責務: [ test_zero_tracked_python_files_is_a_failure_not_a_pass: 対象0件のcompile検査が成功扱いにならないことを確認する ]
    # 処理: [ 1: 追跡ファイル一覧を空にする, 2: compile_checkを実行する, 3: 戻り値が非0であり、実行コマンドが呼ばれないことを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_zero_tracked_python_files_is_a_failure_not_a_pass(self):
        with mock.patch.object(completion_gate, "tracked_python_files", return_value=[]), \
             mock.patch.object(completion_gate, "run") as run:
            result = completion_gate.compile_check()
        self.assertNotEqual(result.returncode, 0)
        run.assert_not_called()

    # {
    # 責務: [ test_compile_check_splits_paths_to_fit_command_line: パス一覧が長い場合に分割してpy_compileが実行されることを確認する ]
    # 処理: [ 1: 予算を超える長さのパス一覧を作る, 2: compile_checkを実行する, 3: 実行コマンドが複数回に分かれ、全パスが欠落なく含まれることを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_compile_check_splits_paths_to_fit_command_line(self):
        paths = [f"tests/fake_{index:03d}_{'x' * 60}.py" for index in range(200)]
        commands = []

        # {
        #   責務: [fake_run: runの代役として実行コマンドを記録し成功を返す]
        #   処理: [1: 実行コマンドをcommandsへ保存する, 2: 成功のCheckResultを返す]
        #   引数: [command: 実行対象のコマンド配列]
        #   戻り値: [成功のCheckResult]
        # }
        def fake_run(command):
            commands.append(command)
            return completion_gate.CheckResult("compile", 0)

        with mock.patch.object(completion_gate, "tracked_python_files", return_value=paths), \
             mock.patch.object(completion_gate, "run", side_effect=fake_run):
            result = completion_gate.compile_check()
        self.assertEqual(result.returncode, 0)
        self.assertGreater(len(commands), 1)
        compiled = [path for command in commands for path in command[3:]]
        self.assertEqual(compiled, paths)
        for command in commands:
            self.assertLessEqual(sum(len(path) + 1 for path in command[3:]), completion_gate.COMMAND_CHAR_BUDGET)

    # {
    # 責務: [ test_compile_check_stops_at_first_failing_chunk: 分割した検査の途中で失敗したら残りを実行しないことを確認する ]
    # 処理: [ 1: 分割が必要なパス一覧を作る, 2: 最初の分割だけ失敗させる, 3: 実行回数が1回で戻り値が非0であることを検証する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_compile_check_stops_at_first_failing_chunk(self):
        paths = [f"tests/fake_{index:03d}_{'x' * 60}.py" for index in range(200)]
        calls = []

        # {
        #   責務: [fake_run: runの代役として実行回数を記録し失敗を返す]
        #   処理: [1: 実行コマンドをcallsへ保存する, 2: 失敗のCheckResultを返す]
        #   引数: [command: 実行対象のコマンド配列]
        #   戻り値: [失敗のCheckResult]
        # }
        def fake_run(command):
            calls.append(command)
            return completion_gate.CheckResult("compile", 1)

        with mock.patch.object(completion_gate, "tracked_python_files", return_value=paths), \
             mock.patch.object(completion_gate, "run", side_effect=fake_run):
            result = completion_gate.compile_check()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
