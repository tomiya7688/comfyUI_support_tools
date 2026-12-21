from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Sequence

# 差分の比較元ref（PR全体の変更を対象にする）
BASE_REF_RANGE = "origin/main...HEAD"


# {
# 責務: [ _run_git_names: git diffのファイル名一覧を取得する ]
# 処理: [ 1: git diff --name-only -zを実行する, 2: 失敗時は空を返す, 3: NUL区切りでpathに分割して返す ]
# 引数: [ args: git diff後ろの引数 ]
# 戻り値: [ names: 変更path一覧 ]
# 補足: -zを付けるとpathは引用符や八進エスケープなしでそのまま出るため、非ASCIIのファイル名も残る。比較元refが存在しない環境では失敗するため、空扱いにして検査漏れを標準エラーへ出す
# }
def _run_git_names(args: list[str]) -> list[str]:
    proc = subprocess.run(
        ["git", "diff", "--name-only", "-z", *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        print(
            f"precheck: git diff {' '.join(args)} が失敗したため、この範囲は対象外です",
            file=sys.stderr,
        )
        return []
    # NUL区切りなので改行を含まないpathも正しく分割でき、空の要素だけを捨てる
    return [path for path in proc.stdout.split("\0") if path]


# {
# 責務: [ _git_changed_files: PR差分と作業ツリー差分の変更file一覧を集める ]
# 処理: [ 1: origin/main...HEADの差分を読む, 2: HEADとの作業ツリー差分を読む, 3: 重複を除いて順序を保って返す ]
# 引数: []
# 戻り値: [ files: 変更path一覧 ]
# 副作用: [ gitを読み取り実行する（変更はしない） ]
# }
def _git_changed_files() -> list[str]:
    collected = [
        *_run_git_names([BASE_REF_RANGE]),
        *_run_git_names(["HEAD"]),
    ]
    seen: set[str] = set()
    files: list[str] = []
    for path in collected:
        if path not in seen:
            seen.add(path)
            files.append(path)
    return files


# {
# 責務: [ plan_precheck: 変更fileからPython事前検査のcommand列を組み立てる ]
# 処理: [ 1: .py fileだけを抽出する, 2: 重複を除く, 3: 対象0件なら空planを返す, 4: py_compileとruff checkのargvを作る ]
# 引数: [ changed_files: 変更path一覧 ]
# 戻り値: [ plan: 実行するargv列（py_compile、ruff check の順） ]
# 補足: 対象がない場合は空リストを返し、main側で検査なし扱いにする
# }
def plan_precheck(changed_files: Sequence[str]) -> list[list[str]]:
    python_files: list[str] = []
    for path in changed_files:
        normalized = path.strip()
        if normalized.endswith(".py") and normalized not in python_files:
            python_files.append(normalized)
    if not python_files:
        return []
    return [
        [sys.executable, "-m", "py_compile", *python_files],
        [sys.executable, "-m", "ruff", "check", *python_files],
    ]


# {
# 責務: [ main: 変更Python fileの事前検査（py_compile、ruff check）を実行する ]
# 処理: [ 1: 変更fileを集める, 2: 削除済みfileを除外する, 3: planを作る, 4: 各commandを順に実行する, 5: 結果を要約して表示する ]
# 引数: [ argv: 未使用の引数列（None可） ]
# 戻り値: [ code: 全commandが成功なら0、それ以外は1 ]
# 副作用: [ 標準出力へ要約を表示し、検査commandを実行する（ファイルは変更しない） ]
# 補足: completion_gateの代替ではなく、PR前の早期確認にだけ使う
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="PR前のローカル事前検査（py_compile と ruff check）"
    )
    parser.parse_args(argv)

    changed = [path for path in _git_changed_files() if os.path.exists(path)]
    plan = plan_precheck(changed)
    if not plan:
        print("precheck: 変更されたPythonファイルがないため、検査対象はありません")
        return 0

    results: list[tuple[str, int]] = []
    for command in plan:
        label = " ".join(command[1:3]) if len(command) > 2 else " ".join(command)
        proc = subprocess.run(command, check=False)
        results.append((label, proc.returncode))

    failed = [label for label, code in results if code != 0]
    for label, code in results:
        status = "OK" if code == 0 else f"NG(exit {code})"
        print(f"precheck: {label}: {status}")
    print(f"precheck: 対象 {len(changed)} 件のうち Python {len(plan[0]) - 3} 件を検査しました")
    if failed:
        print("precheck: 失敗があります。completion_gate の実行前に修正してください")
        return 1
    print("precheck: 全て成功しました（completion_gate の代替ではありません）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
