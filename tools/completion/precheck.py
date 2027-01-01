from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

# リポジトリ直下。外部コマンドの実行場所をcwdへ依存させないための基準
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE_REF = "origin/main"
# 検査コマンドを起動できなかった場合の終了コード（FAIL扱いとして集計する）
LAUNCH_ERROR_RETURNCODE = 2

# コマンドを実行して終了コードを返す関数の型。テストでは外部コマンドを実行しない関数へ差し替える
Runner = Callable[[Sequence[str]], int]
# gitコマンドを実行して標準出力を返す関数の型。テストでは差分の代わりの文字列を返す関数へ差し替える
GitRunner = Callable[[Sequence[str]], str]


# {
#   責務: [CheckCommand: 実行する1件の検査の名前とコマンドを保持する]
#   フィールド: [
#     name: 表示に使う検査名
#     command: 実行する引数列
#   ]
# }
@dataclass(frozen=True)
class CheckCommand:
    name: str
    command: tuple[str, ...]


# {
#   責務: [CheckOutcome: 1件の検査の結果を保持する]
#   フィールド: [
#     name: 表示に使う検査名
#     returncode: 検査の終了コード（0以外はFAIL）
#   ]
# }
@dataclass(frozen=True)
class CheckOutcome:
    name: str
    returncode: int


# {
# 責務: [ parse_changed_files: git diff --name-only の出力から変更ファイル一覧を作る ]
# 処理: [ 1: 行ごとに前後の空白を取り除く, 2: 空行を捨てる, 3: 同じパスの重複を先頭の出現順で除く ]
# 引数: [ git_diff_output: git diff --name-only の標準出力 ]
# 戻り値: [ changed_files: 出現順に並べた重複のないファイルパスの一覧 ]
# }
def parse_changed_files(git_diff_output: str) -> tuple[str, ...]:
    stripped_lines = (line.strip() for line in git_diff_output.splitlines())
    non_empty_paths = [path for path in stripped_lines if path]
    return tuple(dict.fromkeys(non_empty_paths))


# {
# 責務: [ build_diff_command: base_refからHEADまでの差分ファイル一覧を取得するgitコマンドを作る ]
# 処理: [ 1: 3点リファレンスでmerge-base以降の差分を指定する, 2: ファイル名だけを出すオプションを付ける ]
# 引数: [ base_ref: 比較の基準になるref ]
# 戻り値: [ command: git diffの引数列 ]
# }
def build_diff_command(base_ref: str) -> tuple[str, ...]:
    return ("git", "diff", "--name-only", f"{base_ref}...HEAD")


# {
# 責務: [ build_check_commands: quality_gateとcompletion_gateを順に実行する検査コマンドを作る ]
# 処理: [ 1: quality_gateへbase_refを渡すコマンドを作る, 2: completion_gateを引数なしで呼ぶコマンドを作る, 3: 実行順に並べて返す ]
# 引数: [
#   python_executable: 検査を実行するPythonのパス
#   base_ref: quality_gateへ渡す比較基準のref
# ]
# 戻り値: [ commands: 実行順の検査コマンド一覧 ]
# }
def build_check_commands(python_executable: str, base_ref: str) -> tuple[CheckCommand, ...]:
    quality_script = REPO_ROOT / "tools" / "quality" / "quality_gate.py"
    completion_script = REPO_ROOT / "tools" / "completion" / "completion_gate.py"
    return (
        CheckCommand(
            "quality_gate",
            (python_executable, str(quality_script), "--base-ref", base_ref),
        ),
        CheckCommand("completion_gate", (python_executable, str(completion_script))),
    )


# {
# 責務: [ combine_exit_codes: 複数の検査の終了コードを1つの終了コードへ合成する ]
# 処理: [ 1: 全てのコードを確認する, 2: 0以外が1件でもあれば1を返す, 3: 全て0なら0を返す ]
# 引数: [ returncodes: 各検査の終了コード ]
# 戻り値: [ exit_code: 全件0なら0、1件でも0以外なら1 ]
# }
def combine_exit_codes(returncodes: Iterable[int]) -> int:
    if any(returncode != 0 for returncode in returncodes):
        return 1
    return 0


# {
# 責務: [ format_outcome_line: 1件の検査結果を表示用の1行へ整形する ]
# 処理: [ 1: 終了コードが0ならPASSを選ぶ, 2: それ以外はFAILを選ぶ, 3: 「ラベル: 検査名」の形で返す ]
# 引数: [ outcome: 表示する検査結果 ]
# 戻り値: [ line: 1行の表示文字列 ]
# }
def format_outcome_line(outcome: CheckOutcome) -> str:
    label = "PASS" if outcome.returncode == 0 else "FAIL"
    return f"{label}: {outcome.name}"


# {
# 責務: [ run_checks: 検査コマンドを順に実行し、それぞれの結果を集める ]
# 処理: [ 1: 検査コマンドを先頭から順に実行する, 2: 起動に失敗した検査はFAILとして記録する, 3: 後続の検査は止めずに続ける, 4: 全件の結果を実行順に返す ]
# 引数: [
#   commands: 実行する検査コマンド一覧
#   runner: コマンドを実行して終了コードを返す関数
# ]
# 戻り値: [ outcomes: 実行順の検査結果一覧 ]
# エラー: [ OSError: コマンドを起動できない場合はFAIL扱いにして継続する ]
# }
def run_checks(commands: Sequence[CheckCommand], runner: Runner) -> tuple[CheckOutcome, ...]:
    outcomes: list[CheckOutcome] = []
    for check in commands:
        try:
            returncode = runner(check.command)
        except OSError as exc:
            print(f"FAIL: {check.name}: {exc}", file=sys.stderr)
            returncode = LAUNCH_ERROR_RETURNCODE
        outcomes.append(CheckOutcome(check.name, returncode))
    return tuple(outcomes)


# {
# 責務: [ run_command: 外部コマンドを実行し、終了コードを返す ]
# 処理: [ 1: リポジトリ直下をcwdにして実行する, 2: 標準出力と標準エラーは検査側の出力をそのまま流す, 3: 終了コードを返す ]
# 引数: [ command: 実行する引数列 ]
# 戻り値: [ returncode: 実行したコマンドの終了コード ]
# エラー: [ OSError: 実行ファイルを起動できない場合に送出する ]
# 副作用: [ 外部コマンドを実行し、その出力を標準出力・標準エラーへ流す ]
# }
def run_command(command: Sequence[str]) -> int:
    return subprocess.run(list(command), cwd=REPO_ROOT, check=False).returncode


# {
# 責務: [ run_git_command: gitコマンドを実行し、標準出力を文字列で返す ]
# 処理: [ 1: リポジトリ直下をcwdにして実行する, 2: 標準出力を取得する, 3: 終了コードが0以外なら例外にする ]
# 引数: [ command: 実行するgitの引数列 ]
# 戻り値: [ stdout: gitの標準出力 ]
# エラー: [ CalledProcessError: gitが0以外で終了した場合に送出する ]
# 副作用: [ gitコマンドを実行する（読み取りのみ） ]
# }
def run_git_command(command: Sequence[str]) -> str:
    completed = subprocess.run(
        list(command),
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout


# {
# 責務: [ fetch_changed_files: base_refとの差分ファイル一覧を取得して解析する ]
# 処理: [ 1: 差分取得コマンドを作る, 2: git_runnerで実行する, 3: 出力をparse_changed_filesで解析する ]
# 引数: [
#   base_ref: 比較の基準になるref
#   git_runner: gitコマンドを実行して標準出力を返す関数
# ]
# 戻り値: [ changed_files: 差分ファイルパスの一覧 ]
# エラー: [ CalledProcessError: git diffが失敗した場合に送出する ]
# }
def fetch_changed_files(base_ref: str, git_runner: GitRunner) -> tuple[str, ...]:
    return parse_changed_files(git_runner(build_diff_command(base_ref)))


# {
# 責務: [ main: PR前の簡易自己チェックとして差分取得と既存gateの実行をまとめて行う ]
# 処理: [ 1: 引数を読む, 2: 差分ファイル一覧を取得して件数を表示する, 3: quality_gateとcompletion_gateを順に実行する, 4: 各結果を1行ずつ表示する, 5: 終了コードを合成して返す ]
# 引数: [
#   argv: コマンドライン引数（省略時はsys.argv）
#   runner: 検査コマンドを実行する関数（省略時は外部コマンドを実行する）
#   git_runner: gitコマンドを実行する関数（省略時は外部gitを実行する）
# ]
# 戻り値: [ exit_code: 全検査がPASSなら0、1件でもFAILなら1 ]
# 副作用: [ 外部コマンドを実行し、結果を標準出力へ表示する ]
# エラー: [ git diffが失敗した場合は検査を実行せずFAILとして1を返す ]
# }
def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Runner | None = None,
    git_runner: GitRunner | None = None,
) -> int:
    parser = argparse.ArgumentParser(
        description="Run quality_gate and completion_gate against the base ref before PR."
    )
    parser.add_argument("--base-ref", default=DEFAULT_BASE_REF)
    args = parser.parse_args(argv)

    # 差分が取れなければ検査範囲が決まらないため、検査を始めずに失敗にする
    try:
        changed_files = fetch_changed_files(args.base_ref, git_runner or run_git_command)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: git diff against {args.base_ref}: {exc}", file=sys.stderr)
        return 1
    print(f"INFO: changed files={len(changed_files)} base={args.base_ref}")

    commands = build_check_commands(sys.executable, args.base_ref)
    outcomes = run_checks(commands, runner or run_command)
    for outcome in outcomes:
        print(format_outcome_line(outcome))
    return combine_exit_codes(outcome.returncode for outcome in outcomes)


if __name__ == "__main__":
    raise SystemExit(main())
