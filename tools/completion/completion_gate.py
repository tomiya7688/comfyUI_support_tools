from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass


# {
# 責務: [ CheckResult: 1つの検査の表示名と終了codeを保持する ]
# フィールド: [ name: 表示用のcommand文字列, returncode: 終了code ]
# }
@dataclass(frozen=True)
class CheckResult:
    name: str
    returncode: int


# {
# 責務: [ run: commandを実行して結果を返す ]
# 処理: [ 1: subprocessでcommandを実行する, 2: 表示名と終了codeを返す ]
# 引数: [ command: 実行するcommandのlist ]
# 戻り値: [ result: CheckResult ]
# 副作用: [ subprocessを起動し、出力を標準出力へ流す ]
# }
def run(command: list[str]) -> CheckResult:
    proc = subprocess.run(command)
    return CheckResult(" ".join(command), proc.returncode)


# {
# 責務: [ tracked_python_files: git管理下のPython file一覧を返す ]
# 処理: [ 1: git ls-filesで*.pyを取得する, 2: 空行を除いて返す ]
# 引数: []
# 戻り値: [ files: Python file pathのlist ]
# エラー: [ CalledProcessError: git取得に失敗した場合 ]
# }
def tracked_python_files() -> list[str]:
    proc = subprocess.run(["git", "ls-files", "*.py"], check=True, capture_output=True, text=True)
    return [line for line in proc.stdout.splitlines() if line.strip()]


# {
# 責務: [ compile_check: 追跡中のPythonファイルの構文検査を行う ]
# 処理: [ 1: 追跡中の *.py を列挙する, 2: 対象0件なら失敗扱いにする, 3: py_compileを実行する ]
# 引数: []
# 戻り値: [ result: 構文検査のCheckResult ]
# 補足: 検査対象が0件のまま成功扱いにすると、検査できていないのに通過してしまうため失敗にする
# }
def compile_check() -> CheckResult:
    files = tracked_python_files()
    if not files:
        print("compile: 検査対象のPythonファイルが0件のため、検査できていません", file=sys.stderr)
        return CheckResult("compile (no tracked Python files)", 1)
    return run([sys.executable, "-m", "py_compile", *files])


# {
# 責務: [ quality_check: incremental code quality gateをcompletion gateから実行する ]
# 処理: [ 1: quality_gate.pyを実行する, 2: 結果を返す ]
# 引数: []
# 戻り値: [ result: 品質gateのCheckResult ]
# }
def quality_check() -> CheckResult:
    return run([sys.executable, "tools/quality/quality_gate.py"])


# {
# 責務: [ test_check: unittest discoverを実行する ]
# 処理: [ 1: tests配下のtest_*.pyを探索するcommandを組み立てる, 2: runで実行する ]
# 引数: []
# 戻り値: [ result: CheckResult ]
# 副作用: [ unittestのsubprocessを起動する ]
# }
def test_check() -> CheckResult:
    return run([
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        "tests",
        "-t",
        ".",
        "-p",
        "test_*.py",
    ])


# {
# 責務: [ generated_docs_check: 生成文書の鮮度検査を実行する ]
# 処理: [ 1: generate_docs.py --checkを実行する ]
# 引数: []
# 戻り値: [ result: CheckResult ]
# 副作用: [ subprocessを起動する ]
# }
def generated_docs_check() -> CheckResult:
    return run([sys.executable, "tools/docs/generate_docs.py", "--check"])


# {
# 責務: [ architecture_check: app boundary検査を実行する ]
# 処理: [ 1: app_boundary_check.pyを実行する ]
# 引数: []
# 戻り値: [ result: CheckResult ]
# 副作用: [ subprocessを起動する ]
# }
def architecture_check() -> CheckResult:
    return run([sys.executable, "tools/architecture/app_boundary_check.py"])


# {
# 責務: [ upd_architecture_check: UPD構成検査を実行する ]
# 処理: [ 1: upd_check.pyを実行する ]
# 引数: []
# 戻り値: [ result: CheckResult ]
# 副作用: [ subprocessを起動する ]
# }
def upd_architecture_check() -> CheckResult:
    return run([sys.executable, "tools/architecture/upd_check.py"])


# {
# 責務: [ diff_check: git diff --checkを実行する ]
# 処理: [ 1: 空白誤りを検査するgit diff --checkを実行する ]
# 引数: []
# 戻り値: [ result: CheckResult ]
# 副作用: [ subprocessを起動する ]
# }
def diff_check() -> CheckResult:
    return run(["git", "diff", "--check"])


# {
# 責務: [ main: 全てのcompletion検査を実行し、結果を一つの要約にまとめる ]
# 処理: [ 1: 有効な検査を順に実行する, 2: 例外も含めて全検査の結果を集める, 3: PASS/FAILの一覧と件数を出力する, 4: 1件でもFAILなら非0で終了する ]
# 引数: [ argv: コマンドライン引数（省略時はsys.argv） ]
# 戻り値: [ exit_code: 全検査がPASSなら0、それ以外は非0 ]
# 副作用: [ 各検査コマンドを実行し、標準出力へ要約を表示する ]
# エラー: [ 検査の起動失敗は、その検査をFAILとして集計する ]
# 補足: 失敗した検査があっても後続を止めず、修正対象を一度に把握できるようにする
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run repository completion checks before commit/PR.")
    parser.add_argument("--skip-tests", action="store_true")
    args = parser.parse_args(argv)

    checks = [compile_check, quality_check]
    if not args.skip_tests:
        checks.append(test_check)
    checks.extend([generated_docs_check, architecture_check, upd_architecture_check, diff_check])

    results: list[CheckResult] = []
    for check in checks:
        try:
            result = check()
        except (OSError, subprocess.CalledProcessError) as exc:
            check_name = getattr(check, "__name__", "check")
            print(f"FAIL: {check_name}: {exc}", file=sys.stderr)
            result = CheckResult(check_name, 2)
        results.append(result)
        label = "PASS" if result.returncode == 0 else "FAIL"
        print(f"{label}: {result.name}", file=sys.stderr if label == "FAIL" else sys.stdout)

    failed = [result for result in results if result.returncode != 0]
    passed_count = len(results) - len(failed)
    print(f"SUMMARY: {passed_count} PASS, {len(failed)} FAIL")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
