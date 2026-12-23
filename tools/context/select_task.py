from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

import certifi

DEFAULT_REPOSITORY = "tomiya7688/comfyUI_support_tools"
PRIORITY_ORDER = ("P0", "P1", "P2", "P3")
NON_TASK_TITLES = ("roadmap", "索引", "backlog", "バックログ", "基盤を導入")


# {
# 責務: [ Issue: GitHub Issueの情報を保持し、優先度と実装対象判定を提供する ]
# フィールド: [ number: Issue番号, title: 題名, body: 本文, html_url: GitHub上のURL ]
# }
@dataclass(frozen=True)
class Issue:
    number: int
    title: str
    body: str
    html_url: str

    # {
    # 責務: [ priority: 題名の[P0]〜[P3]から優先度を取り出す ]
    # 処理: [ 1: 題名から[Pn]形式を検索する, 2: 見つかれば大文字で返し、無ければP3を返す ]
    # 引数: []
    # 戻り値: [ priority: P0〜P3の優先度 ]
    # }
    @property
    def priority(self) -> str:
        match = re.search(r"\[(P[0-3])\]", self.title, re.IGNORECASE)
        return match.group(1).upper() if match else "P3"

    # {
    # 責務: [ is_implementation_task: 題名が実装対象外の印を含まないか判定する ]
    # 処理: [ 1: 題名を小文字にする, 2: NON_TASK_TITLESのどれも含まなければtrueを返す ]
    # 引数: []
    # 戻り値: [ is_task: 実装対象ならtrue ]
    # }
    @property
    def is_implementation_task(self) -> bool:
        title = self.title.lower()
        return not any(marker.lower() in title for marker in NON_TASK_TITLES)


# {
#   責務: [_request_json: 管理対象CA bundleで検証しながらGitHub JSONを取得する]
#   処理: [1: 認証要求を組み立てる, 2: certifiでTLS検証する, 3: JSON応答をdecodeする]
#   引数: [url: GitHub API URL, token: Optional API token]
#   戻り値: [payload: decode済みJSON応答]
#   エラー: [RuntimeError: GitHub APIエラーまたは接続不可]
# }
def _request_json(url: str, token: str | None = None) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "comfyui-support-tools-context-selector",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(
            request,
            timeout=15,
            context=ssl.create_default_context(cafile=certifi.where()),
        ) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub API error: HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GitHub API unavailable: {exc.reason}") from exc


# {
# 責務: [ fetch_open_issues: GitHubからopen Issueを取得しPRを除いて返す ]
# 処理: [ 1: open Issue APIのURLを組み立てる, 2: JSON応答を取得する, 3: 応答が配列でなければ失敗させる, 4: PRを除いてIssueへ変換する ]
# 引数: [ repository: owner/name形式のrepository, token: 認証token（任意） ]
# 戻り値: [ issues: Issueのlist ]
# エラー: [ RuntimeError: 応答が配列ではない ]
# 副作用: [ GitHub APIへ通信する ]
# }
def fetch_open_issues(repository: str, token: str | None = None) -> list[Issue]:
    url = f"https://api.github.com/repos/{repository}/issues?state=open&per_page=100"
    payload = _request_json(url, token)
    if not isinstance(payload, list):
        raise RuntimeError("Unexpected GitHub API response")

    issues: list[Issue] = []
    for item in payload:
        if not isinstance(item, dict) or "pull_request" in item:
            continue
        issues.append(
            Issue(
                number=int(item["number"]),
                title=str(item.get("title", "")),
                body=str(item.get("body") or ""),
                html_url=str(item.get("html_url", "")),
            )
        )
    return issues


# {
# 責務: [ select_issue: 実装対象Issueから最優先の1件を選ぶ ]
# 処理: [ 1: 実装対象だけを候補にする, 2: 候補が無ければNoneを返す, 3: 優先度順位と番号の順で最小のものを選ぶ ]
# 引数: [ issues: Issueのlist ]
# 戻り値: [ issue: 選んだIssue、無ければNone ]
# }
def select_issue(issues: list[Issue]) -> Issue | None:
    candidates = [issue for issue in issues if issue.is_implementation_task]
    if not candidates:
        return None

    priority_rank = {priority: index for index, priority in enumerate(PRIORITY_ORDER)}
    return min(
        candidates,
        key=lambda issue: (priority_rank.get(issue.priority, len(PRIORITY_ORDER)), issue.number),
    )


# {
# 責務: [ compact_packet: Issueから短い作業packetを作る ]
# 処理: [ 1: 本文の「完了条件」またはAcceptanceの節を探す, 2: その節の箇条書きを集める, 3: 番号・優先度・題名・URL・完了条件（最大8件）を辞書にする ]
# 引数: [ issue: 対象Issue ]
# 戻り値: [ packet: 作業packetの辞書 ]
# }
def compact_packet(issue: Issue) -> dict[str, object]:
    acceptance = []
    capture = False
    for raw_line in issue.body.splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            capture = "完了条件" in line or "Acceptance" in line
            continue
        if capture and line.startswith("-"):
            acceptance.append(line.lstrip("- "))
        elif capture and line:
            capture = False

    return {
        "issue": issue.number,
        "priority": issue.priority,
        "title": issue.title,
        "url": issue.html_url,
        "acceptance": acceptance[:8],
    }


# {
# 責務: [ parse_args: CLI引数を解析する ]
# 処理: [ 1: argparserを作る, 2: 引数を解析して返す ]
# 引数: [ argv: コマンドライン引数のlist, --repo: 対象repository（owner/name）, --json: JSON形式で出力する ]
# 戻り値: [ args: 解析結果のNamespace ]
# }
def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Select one highest-priority implementation Issue.")
    parser.add_argument("--repo", default=DEFAULT_REPOSITORY, help="GitHub repository in owner/name form")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    return parser.parse_args(argv)


# {
# 責務: [ main: 実装対象Issueを1件選んで表示する ]
# 処理: [ 1: 引数を解析する, 2: GITHUB_TOKENを読んでopen Issueを取得する, 3: 最優先のIssueを選ぶ, 4: packetをJSONまたは文字列で表示する, 5: 終了codeを返す ]
# 引数: [ argv: コマンドライン引数のlist（Noneならsys.argv[1:]） ]
# 戻り値: [ code: 0は選択成功、1は候補無し、2は取得失敗 ]
# エラー: [ RuntimeError: 取得失敗としてstderrへ表示しcode 2を返す ]
# 副作用: [ GitHub APIへ通信する, 環境変数GITHUB_TOKENを読む, 標準出力・標準エラーへ表示する ]
# }
def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        issue = select_issue(fetch_open_issues(args.repo, os.getenv("GITHUB_TOKEN")))
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if issue is None:
        print("No implementation Issue found.")
        return 1

    packet = compact_packet(issue)
    if args.json:
        print(json.dumps(packet, ensure_ascii=False, separators=(",", ":")))
    else:
        print(f"#{packet['issue']} {packet['priority']} {packet['title']}")
        for item in packet["acceptance"]:
            print(f"- {item}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
