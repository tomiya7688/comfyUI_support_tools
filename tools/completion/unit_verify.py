"""作業単位（ブランチまたはsha）を一時的な作業ツリーで検証する。

並列実装の完了報告ごとに手で行っていた確認（差分行数、コミットメッセージの作者表記、
変更テストの実行、quality_gate、completion_gate）を1コマンドにまとめる。
検証は `git worktree add --detach` で作る一時ツリーで行い、現在の作業ツリーは変更しない。
使い方: python tools/completion/unit_verify.py <ブランチ名またはsha> [--base origin/main]
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# 検証に使うPythonの固定パス
PYTHON = "/usr/bin/python3.12"
# リポジトリのルート（このファイルは tools/completion/ 配下にある）
REPO_ROOT = Path(__file__).resolve().parents[2]
# コミットメッセージに含めてはいけない作者・モデル表記（大文字小文字を区別しない）
FORBIDDEN_RE = re.compile(
    r"co-authored|haiku|sonnet|opus|claude-(haiku|sonnet|opus|fable)", re.IGNORECASE
)
# completion_gate の集計行（例: SUMMARY: 5 PASS, 0 FAIL）
SUMMARY_RE = re.compile(r"SUMMARY: (\d+) PASS, (\d+) FAIL")
# 結果表示に使う末尾の行数上限
TAIL_LINES = 3


# {
#   責務: [run_git: リポジトリに対してgitコマンドを実行する]
#   処理: [1: git -C <repo> を先頭に付ける, 2: 出力を文字列で取得する, 3: 失敗しても例外にせず結果を返す]
#   引数: [repo: 対象リポジトリのパス, args: gitに渡す引数]
#   戻り値: [subprocess.CompletedProcess[str]: 終了コードと標準出力・標準エラー]
# }
def run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


# {
#   責務: [changed_test_modules: 差分に含まれるテストファイルをunittestのモジュール名へ変換する]
#   処理: [1: base...sha の変更ファイル名を取得する（削除されたファイルは除く）, 2: tests/test_*.py だけを選ぶ, 3: 拡張子を外して . 区切りにする]
#   引数: [repo: 対象リポジトリのパス, base: 比較の基準ref, sha: 検証する作業単位のsha]
#   戻り値: [list[str]: unittestのモジュール名の一覧（例: tests.test_x）]
#   エラー: [RuntimeError: git diff が失敗した場合]
#   補足: [削除されたテストは一時ツリーに無く実行できないため除外する]
# }
def changed_test_modules(repo: Path, base: str, sha: str) -> list[str]:
    proc = run_git(repo, "diff", "--name-only", "--diff-filter=d", f"{base}...{sha}")
    if proc.returncode != 0:
        raise RuntimeError(f"git diff --name-only に失敗しました: {proc.stderr.strip()}")
    modules: list[str] = []
    for line in proc.stdout.splitlines():
        path = line.strip()
        name = Path(path).name
        if path.startswith("tests/") and name.startswith("test_") and name.endswith(".py"):
            modules.append(path[: -len(".py")].replace("/", "."))
    return modules


# {
#   責務: [run_unittest: 一時ツリーで1つのテストモジュールを実行する]
#   処理: [1: PYTHONPATH=src と PATH だけを持つ環境を作る, 2: 一時ツリーを作業ディレクトリにして unittest を実行する, 3: 終了コードと出力の末尾を返す]
#   引数: [worktree: 一時ツリーのパス, module: unittestのモジュール名]
#   戻り値: [tuple[bool, str]: 成功したかどうかと、出力の末尾の文字列]
# }
def run_unittest(worktree: Path, module: str) -> tuple[bool, str]:
    env = {"PYTHONPATH": "src", "PATH": os.environ.get("PATH", "")}
    proc = subprocess.run(
        [PYTHON, "-m", "unittest", module, "-q"],
        cwd=str(worktree),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    output = (proc.stdout + proc.stderr).strip().splitlines()
    tail = " / ".join(output[-TAIL_LINES:])
    return proc.returncode == 0, tail


# {
#   責務: [run_gate: 一時ツリーで検証スクリプトを実行し、その出力を返す]
#   処理: [1: 一時ツリーを作業ディレクトリにしてスクリプトを実行する, 2: 出力を結合して返す]
#   引数: [worktree: 一時ツリーのパス, script: 実行するスクリプトの相対パス, args: スクリプトに渡す引数]
#   戻り値: [tuple[int, str]: 終了コードと標準出力・標準エラーを結合した文字列]
# }
def run_gate(worktree: Path, script: str, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        [PYTHON, script, *args],
        cwd=str(worktree),
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr


# {
#   責務: [verify_unit: 作業単位を一時ツリーで検証し、結果の一覧を表示する]
#   処理: [1: 必要ならoriginを取得する, 2: refをshaへ解決する, 3: 差分行数と作者表記を確認する, 4: 一時ツリーで変更テスト・quality_gate・completion_gateを実行する, 5: 一時ツリーを必ず削除する]
#   引数: [repo: 対象リポジトリのパス, ref: ブランチ名またはsha, base: 比較の基準ref]
#   戻り値: [list[str]: 問題の一覧（空なら全項目が通った）]
#   エラー: [なし（想定内の失敗は問題の一覧に入れる）]
# }
def verify_unit(repo: Path, ref: str, base: str) -> list[str]:
    problems: list[str] = []

    # 基準がorigin/mainの時は最新を取得する（取得できなければ古い状態で判定しない）
    if base == "origin/main":
        fetch = run_git(repo, "fetch", "-q", "origin", "main")
        if fetch.returncode != 0:
            problems.append(f"git fetch origin main に失敗: {fetch.stderr.strip()}")
            return problems

    resolved = run_git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if resolved.returncode != 0 or not resolved.stdout.strip():
        problems.append(f"refを解決できません: {ref}")
        return problems
    sha = resolved.stdout.strip()
    print(f"sha: {sha[:7]} (ref={ref}, base={base})")

    numstat = run_git(repo, "diff", "--numstat", f"{base}...{sha}")
    if numstat.returncode != 0:
        problems.append(f"git diff --numstat に失敗: {numstat.stderr.strip()}")
        return problems
    added = deleted = files = 0
    for line in numstat.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        files += 1
        added += int(parts[0]) if parts[0].isdigit() else 0
        deleted += int(parts[1]) if parts[1].isdigit() else 0
    print(f"差分: ファイル数={files}, +{added} -{deleted}")

    messages = run_git(repo, "log", "--format=%B", f"{base}..{sha}")
    if messages.returncode != 0:
        problems.append(f"コミットメッセージを取得できません: {messages.stderr.strip()}")
    elif FORBIDDEN_RE.search(messages.stdout):
        problems.append(
            "コミットメッセージに作者・モデル表記（co-authored/haiku/sonnet/opus/claude-*）が含まれています"
        )

    try:
        modules = changed_test_modules(repo, base, sha)
    except RuntimeError as exc:
        problems.append(str(exc))
        return problems
    print(f"テストモジュール数: {len(modules)}")

    # 一時ツリーは必ず削除する（try/finally）
    with tempfile.TemporaryDirectory(prefix="unit_verify_") as tmp:
        worktree = Path(tmp) / "tree"
        add = run_git(repo, "worktree", "add", "--detach", str(worktree), sha)
        if add.returncode != 0:
            problems.append(f"一時ツリーを作れません: {add.stderr.strip()}")
            return problems
        try:
            for module in modules:
                ok, tail = run_unittest(worktree, module)
                if not ok:
                    problems.append(f"テスト失敗: {module}: {tail}")

            code, out = run_gate(worktree, "tools/quality/quality_gate.py", ["--base-ref", base])
            last_line = out.strip().splitlines()[-1] if out.strip() else ""
            print(f"quality: {last_line}")
            if code != 0 or not last_line.startswith("OK"):
                problems.append(f"quality_gate が通りません（終了コード={code}）: {last_line}")

            code, out = run_gate(worktree, "tools/completion/completion_gate.py", [])
            summary = SUMMARY_RE.findall(out)
            print(
                f"completion: {summary[-1][0]} PASS, {summary[-1][1]} FAIL"
                if summary
                else "completion: SUMMARY行なし"
            )
            if not summary:
                problems.append("completion_gate の SUMMARY 行がありません")
            elif int(summary[-1][1]) != 0:
                problems.append(f"completion_gate に失敗があります: {summary[-1][1]} FAIL")
        finally:
            run_git(repo, "worktree", "remove", "--force", str(worktree))
    return problems


# {
#   責務: [main: コマンドライン引数を読み、作業単位の検証結果を表示する]
#   処理: [1: 引数を解釈する, 2: verify_unit を実行する, 3: 問題の一覧から VERIFIED / NOT_VERIFIED を表示する]
#   引数: [argv: コマンドライン引数（省略時はsys.argv）]
#   戻り値: [int: 通れば0、通らなければ1]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="作業単位（ブランチまたはsha）を一時ツリーで検証する。"
    )
    parser.add_argument("ref", help="検証するブランチ名またはsha")
    parser.add_argument("--base", default="origin/main", help="比較の基準ref（既定: origin/main）")
    args = parser.parse_args(argv)

    problems = verify_unit(REPO_ROOT, args.ref, args.base)
    if problems:
        print("問題:")
        for problem in problems:
            print(f"  - {problem}")
        print("NOT_VERIFIED")
        return 1
    print("VERIFIED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
