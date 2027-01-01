"""Generate a small, reproducible work packet from a GitHub Issue.

The command deliberately stores issue metadata and a bounded diff instead of
copying repository-wide documents into every task context.
"""
from __future__ import annotations

import argparse
import ast
import json
import subprocess
from pathlib import Path


# {
#   責務: [外部commandを実行して標準出力を返す]
#   処理: [1: cwdでcommandを実行する, 2: UTF-8のtextとして出力を取得する]
#   引数: [command: 引数list, cwd: 実行フォルダ]
#   戻り値: [str: 標準出力]
#   エラー: [CalledProcessError: commandが失敗した場合]
# }
def run(command: list[str], cwd: Path) -> str:
    result = subprocess.run(
        command,
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout


# {
#   責務: [base...HEADで変更されたfile名を集める]
#   処理: [1: git diff --name-onlyを実行する, 2: 空行を除く]
#   引数: [root: repository root, base: 比較元ref]
#   戻り値: [list[str]: 変更file path]
# }
def changed_files(root: Path, base: str) -> list[str]:
    output = run(["git", "diff", "--name-only", f"{base}...HEAD"], root)
    return [line.strip() for line in output.splitlines() if line.strip()]


# {
#   責務: [変更された.py fileのclassと関数の位置と名前を一覧にする]
#   処理: [1: .py以外・存在しないfileを除く, 2: ASTを解析する（OSErrorと構文エラーは飛ばす）, 3: ClassDefとFunctionDefを集め重複を除いて並べる]
#   引数: [root: repository root, files: 変更file一覧]
#   戻り値: [list[str]: 'file:行 名前'形式の一覧]
# }
def changed_symbols(root: Path, files: list[str]) -> list[str]:
    symbols: list[str] = []
    for relative in files:
        path = root / relative
        if path.suffix != ".py" or not path.is_file():
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=relative)
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.append(f"{relative}:{node.lineno} {node.name}")
    return sorted(set(symbols))


# {
#   責務: [Issueと差分から.codex/tasks/<番号>の作業packetを作る]
#   処理: [1: gh issue viewでtitle・body・urlを取得する, 2: 変更file一覧と差分を取得する, 3: 差分をmax_diff行で切り詰める, 4: task.md・files.txt・symbols.txt・constraints.md・diff.patchを書く]
#   引数: [root: repository root, issue: Issue番号, base: 比較元ref, max_diff: 差分の最大行数]
#   戻り値: [Path: 作成したpacket directory]
#   副作用: [.codex/tasks配下へfileを書き込む]
#   エラー: [CalledProcessError: git・ghの実行に失敗した場合]
# }
def create_packet(root: Path, issue: int, base: str, max_diff: int) -> Path:
    issue_data = json.loads(run(["gh", "issue", "view", str(issue), "--json", "number,title,body,url"], root))
    files = changed_files(root, base)
    diff = run(["git", "diff", f"{base}...HEAD", "--", *files], root) if files else ""
    diff_lines = diff.splitlines()
    if len(diff_lines) > max_diff:
        diff = "\n".join(diff_lines[:max_diff]) + f"\n\n[diff truncated at {max_diff} lines]\n"
    packet = root / ".codex" / "tasks" / str(issue)
    packet.mkdir(parents=True, exist_ok=True)
    (packet / "task.md").write_text(
        f"# Issue #{issue}: {issue_data['title']}\n\n"
        f"URL: {issue_data['url']}\n\n{issue_data.get('body', '').strip()}\n",
        encoding="utf-8",
    )
    (packet / "files.txt").write_text("\n".join(files) + ("\n" if files else ""), encoding="utf-8")
    (packet / "symbols.txt").write_text("\n".join(changed_symbols(root, files)) + "\n", encoding="utf-8")
    (packet / "constraints.md").write_text(
        "- Search-first, Read-second.\n- Keep unrelated files out of the change.\n"
        "- Validate with targeted tests and report unverified areas.\n",
        encoding="utf-8",
    )
    (packet / "diff.patch").write_text(diff, encoding="utf-8")
    return packet


# {
#   責務: [CLI引数からtask packetを作成し、そのpathを表示する]
#   処理: [1: 引数を解析する, 2: max_diff_linesを1以上に揃える, 3: create_packetを呼んで結果を表示する]
#   引数: [なし（argparseがsys.argvを読む）]
#   戻り値: [None]
#   副作用: [stdoutへpathを出力し、packet fileを作る]
# }
def main() -> None:
    parser = argparse.ArgumentParser(description="Create a bounded Codex task packet from a GitHub Issue")
    parser.add_argument("issue", type=int, help="GitHub Issue number")
    parser.add_argument("--base", default="origin/main", help="Git diff base (default: origin/main)")
    parser.add_argument("--max-diff-lines", type=int, default=400, help="Maximum diff lines in packet")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    packet = create_packet(args.root.resolve(), args.issue, args.base, max(1, args.max_diff_lines))
    print(packet)


if __name__ == "__main__":
    main()
