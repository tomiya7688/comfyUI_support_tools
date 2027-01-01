"""Run the common pre-commit completion gate for this repository."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


# {
# 責務: [ project_root: リポジトリルートのパスを返す ]
# 処理: [ 1: このfileの絶対pathを解決する, 2: 上位2階層のdirectoryを返す ]
# 引数: []
# 戻り値: [ root: リポジトリルートのPath ]
# }
def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


# {
# 責務: [ run: 指定commandを実行し成否を表示する ]
# 処理: [ 1: 開始行を表示する, 2: commandをrootで実行する, 3: 終了codeに応じて結果を表示する, 4: 成否を返す ]
# 引数: [ root: 実行directory, label: 表示名, command: 実行するcommandとその引数 ]
# 戻り値: [ ok: 終了codeが0ならtrue ]
# 副作用: [ 標準出力へ表示する, subprocessを起動する ]
# }
def run(root: Path, label: str, command: list[str]) -> bool:
    print(f"[RUN] {label}: {' '.join(command)}")
    result = subprocess.run(command, cwd=root, check=False)
    if result.returncode:
        print(f"[FAIL] {label} ({result.returncode})")
        return False
    print(f"[OK] {label}")
    return True


# {
# 責務: [ existing_python_roots: 存在するPython検査対象directoryを返す ]
# 処理: [ 1: scripts・nuno・toolsの候補を順に確認する, 2: 存在するdirectory名を返す ]
# 引数: [ root: repository root ]
# 戻り値: [ names: 存在するdirectory名のlist ]
# }
def existing_python_roots(root: Path) -> list[str]:
    return [name for name in ("scripts", "nuno", "tools") if (root / name).exists()]


# {
# 責務: [ main: completion checkを順に実行し終了codeを返す ]
# 処理: [ 1: 引数を解析する, 2: 実行するcheck一覧を組み立てる, 3: 各checkを実行し失敗時は停止する, 4: git statusを表示して成功codeを返す ]
# 引数: [ --check-generated: 生成docsを更新せず検証する, --skip-tests: unit testを省く ]
# 戻り値: [ code: 0は成功、1は失敗 ]
# 副作用: [ 各checkのsubprocessを起動する, 標準出力へ結果を表示する ]
# }
def main() -> int:
    parser = argparse.ArgumentParser(description="Run ComfyUI Support Tools completion checks")
    parser.add_argument(
        "--check-generated",
        action="store_true",
        help="verify generated docs without updating them",
    )
    parser.add_argument("--skip-tests", action="store_true", help="skip unit tests")
    args = parser.parse_args()

    root = project_root()
    python = sys.executable
    docs_command = [python, "tools/docs/generate_docs.py"]
    if args.check_generated:
        docs_command.append("--check")

    checks: list[tuple[str, list[str]]] = [
        ("generated docs", docs_command),
    ]
    if not args.skip_tests and (root / "tests").exists():
        checks.append(("unit tests", [python, "-m", "unittest", "discover", "-s", "tests", "-v"]))

    roots = existing_python_roots(root)
    if roots:
        checks.append(("python compile", [python, "-m", "compileall", "-q", *roots]))

    checks.append(("git diff check", ["git", "diff", "--check"]))

    for label, command in checks:
        if not run(root, label, command):
            print("[STOP] Completion gate failed. Do not commit or open/merge a PR yet.")
            return 1

    run(root, "git status", ["git", "status", "--short"])
    print("[DONE] Completion gate passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
