from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from diff_context import DiffContext, collect_diff_context
from select_task import DEFAULT_REPOSITORY, Issue, _request_json, compact_packet


# {
# 責務: [ TaskPacket: 作業指示に必要な項目を圧縮して保持する ]
# フィールド: [ issue: Issue番号, title: 題名, priority: 優先度, url: Issue URL, goal: 目的, scope: 範囲, out_of_scope: 対象外, required: 必須事項, acceptance: 完了条件, dependencies: 依存, validation: 検証方法, changed_files: 差分file, changed_symbols: 差分symbol, compact_patch: 抜粋diff ]
# }
@dataclass(frozen=True)
class TaskPacket:
    issue: int
    title: str
    priority: str
    url: str
    goal: list[str]
    scope: list[str]
    out_of_scope: list[str]
    required: list[str]
    acceptance: list[str]
    dependencies: list[str]
    validation: list[str]
    changed_files: list[str]
    changed_symbols: list[str]
    compact_patch: list[str]


SECTION_MAP = {
    "目的": "goal", "goal": "goal",
    "対応内容": "scope", "scope": "scope", "方針": "scope",
    "必須要件": "required", "required": "required",
    "完了条件": "acceptance", "acceptance": "acceptance",
    "依存": "dependencies", "dependencies": "dependencies",
    "validation": "validation", "検証": "validation",
    "out of scope": "out_of_scope", "対象外": "out_of_scope",
}


# {
# 責務: [ fetch_issue: 指定番号のIssueをGitHub APIから取得する ]
# 処理: [ 1: Issue APIのURLを組み立てる, 2: JSON応答を取得する, 3: PRまたは非dictなら失敗させる, 4: Issueへ変換する ]
# 引数: [ repository: owner/name形式のrepository, number: Issue番号, token: 認証token（任意） ]
# 戻り値: [ issue: 取得したIssue ]
# エラー: [ RuntimeError: Issueが無い、またはPRである ]
# 副作用: [ GitHub APIへ通信する ]
# }
def fetch_issue(repository: str, number: int, token: str | None = None) -> Issue:
    payload = _request_json(f"https://api.github.com/repos/{repository}/issues/{number}", token)
    if not isinstance(payload, dict) or "pull_request" in payload:
        raise RuntimeError(f"Issue #{number} was not found")
    return Issue(int(payload["number"]), str(payload.get("title", "")), str(payload.get("body") or ""), str(payload.get("html_url", "")))


# {
# 責務: [ parse_sections: Issue本文を見出しごとの項目へ分ける ]
# 処理: [ 1: 見出しを対応する項目名へ割り当てる, 2: 箇条書きを項目として集める, 3: 見出し直後の本文を最大3件集める, 4: 項目別の辞書を返す ]
# 引数: [ body: Issue本文 ]
# 戻り値: [ sections: 項目名をkeyとするlistの辞書 ]
# }
def parse_sections(body: str) -> dict[str, list[str]]:
    result = {value: [] for value in set(SECTION_MAP.values())}
    current: str | None = None
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            heading = line[3:].strip().lower()
            current = next((value for key, value in SECTION_MAP.items() if key in heading), None)
            continue
        if current is None or not line:
            continue
        if line.startswith("-"):
            result[current].append(line.lstrip("- "))
        elif not line.startswith("#") and len(result[current]) < 3:
            result[current].append(line)
    return result


# {
# 責務: [ build_packet: Issueと差分文脈から作業packetを組み立てる ]
# 処理: [ 1: 本文を節に分ける, 2: 完了条件が無ければ圧縮版の完了条件を使う, 3: 差分情報を補う, 4: 上限件数を付けてTaskPacketを作る ]
# 引数: [ issue: 対象Issue, diff: 差分文脈（Noneなら空） ]
# 戻り値: [ packet: TaskPacket ]
# }
def build_packet(issue: Issue, diff: DiffContext | None = None) -> TaskPacket:
    sections = parse_sections(issue.body)
    compact = compact_packet(issue)
    diff = diff or DiffContext([], [], [])
    return TaskPacket(
        issue.number, issue.title, issue.priority, issue.html_url,
        sections["goal"][:4], sections["scope"][:8], sections["out_of_scope"][:6],
        sections["required"][:10], (sections["acceptance"] or list(compact["acceptance"]))[:10],
        sections["dependencies"][:8], sections["validation"][:8],
        diff.changed_files[:30], diff.changed_symbols[:30], diff.patch_lines[:80],
    )


# {
# 責務: [ write_packet: packetをIssue番号のdirectoryへJSONとして保存する ]
# 処理: [ 1: Issue番号のdirectoryを作る, 2: task.jsonを整形して書く, 3: 保存pathを返す ]
# 引数: [ packet: 保存するTaskPacket, root: 出力root（既定は.codex/tasks） ]
# 戻り値: [ path: 保存したtask.jsonのpath ]
# 副作用: [ directoryとtask.jsonを作成・上書きする ]
# }
def write_packet(packet: TaskPacket, root: Path = Path(".codex/tasks")) -> Path:
    task_dir = root / str(packet.issue)
    task_dir.mkdir(parents=True, exist_ok=True)
    path = task_dir / "task.json"
    path.write_text(json.dumps(asdict(packet), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


# {
# 責務: [ main: IssueからTask packetを作るCLIを実行する ]
# 処理: [ 1: 引数を解析する, 2: Issueを取得する, 3: 差分文脈を集めてpacketを作る, 4: stdoutへ出すかfileへ保存する, 5: 終了codeを返す ]
# 引数: [ argv: コマンドライン引数のlist（Noneならsys.argv[1:]）, issue: Issue番号, --repo: 対象repository, --base: 比較元ref（既定main）, --max-patch-lines: diff抜粋の最大行数, --output-root: 出力root（既定は.codex/tasks）, --stdout: JSONを標準出力へ出す ]
# 戻り値: [ code: 0は成功、2は取得失敗 ]
# エラー: [ RuntimeError: stderrへ表示しcode 2を返す ]
# 副作用: [ GitHub APIへ通信する, git diffを起動する, --stdout指定時以外はtask.jsonを書く ]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a compact Codex task packet from one GitHub Issue.")
    parser.add_argument("issue", type=int)
    parser.add_argument("--repo", default=DEFAULT_REPOSITORY)
    parser.add_argument("--base", default="main")
    parser.add_argument("--max-patch-lines", type=int, default=80)
    parser.add_argument("--output-root", default=".codex/tasks")
    parser.add_argument("--stdout", action="store_true")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        issue = fetch_issue(args.repo, args.issue, os.getenv("GITHUB_TOKEN"))
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    packet = build_packet(issue, collect_diff_context(args.base, max(0, args.max_patch_lines)))
    if args.stdout:
        print(json.dumps(asdict(packet), ensure_ascii=False, indent=2))
    else:
        print(write_packet(packet, Path(args.output_root)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
