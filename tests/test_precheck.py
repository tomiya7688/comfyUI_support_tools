from __future__ import annotations

import io
import subprocess
import unittest
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout

from tools.completion import precheck
from tools.completion.precheck import CheckCommand, CheckOutcome


# {
#   責務: [FakeRunner: 外部コマンドを実行せず、登録された終了コードを返しつつ呼び出しを記録する]
#   フィールド: [
#     returncodes: コマンド名（quality_gate / completion_gate）ごとの終了コード
#     calls: 受け取ったコマンド引数列の記録
#     raise_os_error: 起動失敗を模擬するコマンド名の集合
#   ]
# }
class FakeRunner:
    # {
    #   責務: [__init__: 模擬runnerの終了コード表と起動失敗指定を受け取り、呼び出し記録を空で始める]
    #   処理: [
    #     1: 終了コード表を保持する（省略時は空）
    #     2: 呼び出し記録を空のlistで作る
    #     3: 起動失敗を模擬するコマンド名を保持する
    #   ]
    #   引数: [
    #     returncodes: コマンド名ごとの終了コード
    #     raise_os_error: 起動失敗を模擬するコマンド名の集合
    #   ]
    #   戻り値: []
    # }
    def __init__(
        self,
        returncodes: dict[str, int] | None = None,
        raise_os_error: frozenset[str] = frozenset(),
    ) -> None:
        self.returncodes = returncodes or {}
        self.calls: list[tuple[str, ...]] = []
        self.raise_os_error = raise_os_error

    # {
    #   責務: [__call__: 検査コマンドの代わりに終了コードを返す]
    #   処理: [
    #     1: 呼び出されたコマンドを記録する
    #     2: コマンドにquality_gate / completion_gateが含まれるか調べる
    #     3: 起動失敗の指定があればOSErrorを送出する
    #     4: 登録された終了コードを返す（未登録は0）
    #   ]
    #   引数: [command: 実行されるはずだった引数列]
    #   戻り値: [returncode: 模擬した終了コード]
    #   エラー: [OSError: 起動失敗を模擬する場合に送出する]
    # }
    def __call__(self, command: Sequence[str]) -> int:
        self.calls.append(tuple(command))
        name = _name_of(command)
        if name in self.raise_os_error:
            raise OSError("cannot launch")
        return self.returncodes.get(name, 0)


# {
#   責務: [_name_of: 検査コマンドの引数列から検査の種類名を取り出す]
#   処理: [
#     1: 引数列の中からquality_gateまたはcompletion_gateを含む要素を探す
#     2: 見つかった検査名を返す
#   ]
#   引数: [command: 検査コマンドの引数列]
#   戻り値: [name: 検査名。該当しなければ空文字]
# }
def _name_of(command: Sequence[str]) -> str:
    for item in command:
        if "quality_gate" in item:
            return "quality_gate"
        if "completion_gate" in item:
            return "completion_gate"
    return ""


# {
#   責務: [FakeGitRunner: 外部gitを実行せず、登録された差分出力を返す]
#   フィールド: [
#     output: git diff --name-only の代わりに返す標準出力
#     calls: 受け取ったgitコマンドの記録
#   ]
# }
class FakeGitRunner:
    # {
    #   責務: [__init__: 模擬gitが返す差分出力を受け取り、呼び出し記録を空で始める]
    #   処理: [
    #     1: 差分出力を保持する
    #     2: 呼び出し記録を空のlistで作る
    #   ]
    #   引数: [output: 返す差分出力]
    #   戻り値: []
    # }
    def __init__(self, output: str = "") -> None:
        self.output = output
        self.calls: list[tuple[str, ...]] = []

    # {
    #   責務: [__call__: gitコマンドの代わりに登録済みの差分出力を返す]
    #   処理: [
    #     1: 呼び出されたgitコマンドを記録する
    #     2: 登録された差分出力を返す
    #   ]
    #   引数: [command: 実行されるはずだったgitの引数列]
    #   戻り値: [stdout: 登録された差分出力]
    # }
    def __call__(self, command: Sequence[str]) -> str:
        self.calls.append(tuple(command))
        return self.output


# {
#   責務: [ParseChangedFilesTests: 差分ファイル一覧の解析を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class ParseChangedFilesTests(unittest.TestCase):
    # {
    #   責務: [test_keeps_order_and_drops_blank_lines: 空行を除き、出現順を保つことを確認する]
    #   処理: [
    #     1: 空行と空白だけの行を含む差分出力を解析する
    #     2: 残ったパスが出現順のtupleになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_keeps_order_and_drops_blank_lines(self) -> None:
        output = "tools/a.py\n\n   \ntests/test_a.py\n"
        self.assertEqual(
            precheck.parse_changed_files(output),
            ("tools/a.py", "tests/test_a.py"),
        )

    # {
    #   責務: [test_strips_whitespace_and_crlf: 前後の空白やCRLFを取り除くことを確認する]
    #   処理: [
    #     1: CRLF改行と前後の空白を含む出力を解析する
    #     2: パスだけが残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_strips_whitespace_and_crlf(self) -> None:
        output = "  tools/a.py\r\ntests/test_a.py \r\n"
        self.assertEqual(
            precheck.parse_changed_files(output),
            ("tools/a.py", "tests/test_a.py"),
        )

    # {
    #   責務: [test_removes_duplicates_keeping_first: 同じパスの重複を先頭の位置で1件にすることを確認する]
    #   処理: [
    #     1: 同じパスが複数回現れる出力を解析する
    #     2: 先頭の出現順を保って1件ずつになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_removes_duplicates_keeping_first(self) -> None:
        output = "a.py\nb.py\na.py\n"
        self.assertEqual(precheck.parse_changed_files(output), ("a.py", "b.py"))

    # {
    #   責務: [test_empty_output_gives_no_files: 差分がない場合に空の一覧になることを確認する]
    #   処理: [
    #     1: 空文字列を解析する
    #     2: 空のtupleになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_output_gives_no_files(self) -> None:
        self.assertEqual(precheck.parse_changed_files(""), ())


# {
#   責務: [BuildCommandsTests: 差分取得コマンドと検査コマンドの組み立てを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class BuildCommandsTests(unittest.TestCase):
    # {
    #   責務: [test_diff_command_uses_three_dot_range: 差分取得がmerge-base以降の範囲を指定することを確認する]
    #   処理: [
    #     1: base_refを指定して差分取得コマンドを作る
    #     2: 3点リファレンスとファイル名のみのオプションが含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_diff_command_uses_three_dot_range(self) -> None:
        self.assertEqual(
            precheck.build_diff_command("origin/main"),
            ("git", "diff", "--name-only", "origin/main...HEAD"),
        )

    # {
    #   責務: [test_check_commands_run_quality_then_completion: 検査が品質gate、completion gateの順になることを確認する]
    #   処理: [
    #     1: Python実行パスとbase_refを渡して検査コマンドを作る
    #     2: 名前の順序を確認する
    #     3: quality_gateにbase_refが渡ること、completion_gateは引数なしであることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_check_commands_run_quality_then_completion(self) -> None:
        commands = precheck.build_check_commands("/usr/bin/python3.12", "origin/main")
        self.assertEqual(
            [check.name for check in commands],
            ["quality_gate", "completion_gate"],
        )
        quality_command = commands[0].command
        self.assertEqual(quality_command[0], "/usr/bin/python3.12")
        self.assertEqual(quality_command[-2:], ("--base-ref", "origin/main"))
        completion_command = commands[1].command
        self.assertEqual(completion_command[0], "/usr/bin/python3.12")
        self.assertEqual(len(completion_command), 2)


# {
#   責務: [CombineExitCodesTests: 終了コードの合成規則を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class CombineExitCodesTests(unittest.TestCase):
    # {
    #   責務: [test_all_zero_gives_zero: 全検査が0なら合成結果も0になることを確認する]
    #   処理: [
    #     1: 全て0の終了コードを合成する
    #     2: 0が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_all_zero_gives_zero(self) -> None:
        self.assertEqual(precheck.combine_exit_codes([0, 0]), 0)

    # {
    #   責務: [test_any_failure_gives_one: 1件でも0以外があれば1になることを確認する]
    #   処理: [
    #     1: 先頭だけ失敗、末尾だけ失敗、起動失敗相当の2を含む組を合成する
    #     2: いずれも1が返ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_any_failure_gives_one(self) -> None:
        self.assertEqual(precheck.combine_exit_codes([1, 0]), 1)
        self.assertEqual(precheck.combine_exit_codes([0, 1]), 1)
        self.assertEqual(precheck.combine_exit_codes([0, 2]), 1)


# {
#   責務: [FormatOutcomeLineTests: 結果1行の表示形式を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class FormatOutcomeLineTests(unittest.TestCase):
    # {
    #   責務: [test_pass_and_fail_labels: PASSとFAILの表示ラベルを確認する]
    #   処理: [
    #     1: 終了コード0と1の結果を整形する
    #     2: PASS行とFAIL行になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_pass_and_fail_labels(self) -> None:
        self.assertEqual(
            precheck.format_outcome_line(CheckOutcome("quality_gate", 0)),
            "PASS: quality_gate",
        )
        self.assertEqual(
            precheck.format_outcome_line(CheckOutcome("completion_gate", 1)),
            "FAIL: completion_gate",
        )


# {
#   責務: [RunChecksTests: 検査の実行順と起動失敗時の扱いを確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class RunChecksTests(unittest.TestCase):
    # {
    #   責務: [test_launch_failure_is_recorded_and_next_check_runs: 起動失敗の検査をFAILとして記録し後続を実行することを確認する]
    #   処理: [
    #     1: quality_gateの起動に失敗させる模擬runnerを作る
    #     2: 2件の検査を実行する
    #     3: quality_gateが2、completion_gateが0の結果になることを確認する
    #     4: 両方の検査が呼ばれたことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_launch_failure_is_recorded_and_next_check_runs(self) -> None:
        commands = (
            CheckCommand("quality_gate", ("python", "quality_gate.py")),
            CheckCommand("completion_gate", ("python", "completion_gate.py")),
        )
        runner = FakeRunner(raise_os_error=frozenset({"quality_gate"}))
        outcomes = precheck.run_checks(commands, runner)
        self.assertEqual(
            outcomes,
            (
                CheckOutcome("quality_gate", precheck.LAUNCH_ERROR_RETURNCODE),
                CheckOutcome("completion_gate", 0),
            ),
        )
        self.assertEqual(len(runner.calls), 2)


# {
#   責務: [PrecheckMainTests: main全体の終了コードと表示を外部コマンドなしで確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class PrecheckMainTests(unittest.TestCase):
    # {
    #   責務: [run_main: 差分と検査の模擬runnerを使ってmainを実行し、終了コードと標準出力を返す]
    #   処理: [
    #     1: 模擬runnerと模擬gitを作る
    #     2: mainを引数付きで実行し、標準出力と標準エラーを取り込む
    #     3: 終了コードと標準出力を返す
    #   ]
    #   引数: [
    #     returncodes: 検査名ごとの終了コード
    #     git_output: 模擬gitの差分出力
    #   ]
    #   戻り値: [result: 終了コード、標準出力、模擬runner、模擬gitの組]
    # }
    def _run_main(
        self,
        returncodes: dict[str, int],
        git_output: str = "tools/a.py\n",
    ) -> tuple[int, str, FakeRunner, FakeGitRunner]:
        runner = FakeRunner(returncodes)
        git_runner = FakeGitRunner(git_output)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            exit_code = precheck.main([], runner=runner, git_runner=git_runner)
        return exit_code, stdout.getvalue(), runner, git_runner

    # {
    #   責務: [test_all_pass_returns_zero: 全検査PASSなら0を返し、各結果を1行ずつ出すことを確認する]
    #   処理: [
    #     1: 全検査が0を返す模擬runnerでmainを実行する
    #     2: 終了コードが0になることを確認する
    #     3: PASS行が検査数分あることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_all_pass_returns_zero(self) -> None:
        exit_code, stdout, _, _ = self._run_main({})
        self.assertEqual(exit_code, 0)
        self.assertIn("PASS: quality_gate", stdout)
        self.assertIn("PASS: completion_gate", stdout)

    # {
    #   責務: [test_quality_failure_returns_one: quality_gateだけ失敗しても1を返すことを確認する]
    #   処理: [
    #     1: quality_gateだけ1を返す模擬runnerでmainを実行する
    #     2: 終了コードが1になることを確認する
    #     3: completion_gateも実行されたことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_quality_failure_returns_one(self) -> None:
        exit_code, stdout, runner, _ = self._run_main({"quality_gate": 1})
        self.assertEqual(exit_code, 1)
        self.assertIn("FAIL: quality_gate", stdout)
        self.assertIn("PASS: completion_gate", stdout)
        self.assertEqual(len(runner.calls), 2)

    # {
    #   責務: [test_completion_failure_returns_one: completion_gateだけ失敗しても1を返すことを確認する]
    #   処理: [
    #     1: completion_gateだけ1を返す模擬runnerでmainを実行する
    #     2: 終了コードが1になることを確認する
    #     3: FAIL行がcompletion_gateになることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_completion_failure_returns_one(self) -> None:
        exit_code, stdout, _, _ = self._run_main({"completion_gate": 1})
        self.assertEqual(exit_code, 1)
        self.assertIn("FAIL: completion_gate", stdout)

    # {
    #   責務: [test_diff_failure_stops_before_checks: 差分取得に失敗したら検査を実行せず1を返すことを確認する]
    #   処理: [
    #     1: 差分取得で例外を送出する模擬gitを作る
    #     2: mainを実行する
    #     3: 終了コードが1で、検査コマンドが1件も呼ばれないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_diff_failure_stops_before_checks(self) -> None:
        # {
        #   責務: [failing_git: gitが失敗した状況を模擬する]
        #   処理: [
        #     1: 受け取った引数列を使ってCalledProcessErrorを送出する
        #   ]
        #   引数: [command: 実行されるはずだったgitの引数列]
        #   戻り値: []
        #   エラー: [CalledProcessError: 常に送出する]
        # }
        def failing_git(command: Sequence[str]) -> str:
            raise subprocess.CalledProcessError(128, list(command))

        runner = FakeRunner()
        stderr = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            exit_code = precheck.main([], runner=runner, git_runner=failing_git)
        self.assertEqual(exit_code, 1)
        self.assertEqual(runner.calls, [])

    # {
    #   責務: [test_git_diff_uses_base_ref_option: --base-refで指定したrefが差分取得に使われることを確認する]
    #   処理: [
    #     1: --base-refを指定してmainを実行する
    #     2: 模擬gitに渡されたコマンドにそのrefが含まれることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_git_diff_uses_base_ref_option(self) -> None:
        runner = FakeRunner()
        git_runner = FakeGitRunner("a.py\n")
        with redirect_stdout(io.StringIO()):
            precheck.main(["--base-ref", "origin/develop"], runner=runner, git_runner=git_runner)
        self.assertEqual(
            git_runner.calls,
            [("git", "diff", "--name-only", "origin/develop...HEAD")],
        )


if __name__ == "__main__":
    unittest.main()
