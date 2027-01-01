from __future__ import annotations

import argparse
import json
import os
import subprocess
import ssl
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

import certifi

DEFAULT_REPOSITORY = "tomiya7688/comfyUI_support_tools"
SAFE_MERGEABLE_STATES = {"clean", "unstable"}
BLOCKING_STATUS_STATES = {"failure", "error"}
SAFE_CHECK_CONCLUSIONS = {"success", "neutral", "skipped"}


# {
# 責務: [ SafetyResult: PR安全検査の合否と理由を保持する ]
# フィールド: [ ok: 合格ならtrue, reasons: 不合格の理由list ]
# }
@dataclass(frozen=True)
class SafetyResult:
    ok: bool
    reasons: tuple[str, ...]


# {
# 責務: [ _run_git: git commandを実行し標準出力を整えて返す ]
# 処理: [ 1: git引数を渡して実行する, 2: 標準出力の前後空白を除く ]
# 引数: [ args: git subcommandと引数 ]
# 戻り値: [ stdout: 整形済みの標準出力 ]
# エラー: [ CalledProcessError: gitが非0終了した ]
# 副作用: [ gitのsubprocessを起動する ]
# }
def _run_git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


# {
# 責務: [ current_branch: 現在のbranch名を返す ]
# 処理: [ 1: git branch --show-currentを実行する ]
# 引数: []
# 戻り値: [ branch: 現在のbranch名 ]
# }
def current_branch() -> str:
    return _run_git("branch", "--show-current")


# {
# 責務: [ changed_files: base...HEADで変更されたfile一覧を返す ]
# 処理: [ 1: git diff --name-onlyを実行する, 2: 空行を除いて返す ]
# 引数: [ base: 比較元ref ]
# 戻り値: [ files: 変更file pathのlist ]
# }
def changed_files(base: str = "main") -> list[str]:
    output = _run_git("diff", "--name-only", f"{base}...HEAD")
    return [line.strip() for line in output.splitlines() if line.strip()]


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
        "User-Agent": "comfyui-support-tools-pr-safety",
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
# 責務: [ fetch_pr: PR情報をGitHub APIから取得する ]
# 処理: [ 1: PR APIのURLを組み立てる, 2: JSONを取得する, 3: dictでなければ失敗させる ]
# 引数: [ repository: owner/name形式のrepository, number: PR番号, token: 認証token（任意） ]
# 戻り値: [ pr: PR情報の辞書 ]
# エラー: [ RuntimeError: 応答が想定外の形式 ]
# 副作用: [ GitHub APIへ通信する ]
# }
def fetch_pr(repository: str, number: int, token: str | None = None) -> dict[str, object]:
    payload = _request_json(f"https://api.github.com/repos/{repository}/pulls/{number}", token)
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected pull request response")
    return payload


# {
# 責務: [ fetch_combined_status: commitの統合statusをGitHub APIから取得する ]
# 処理: [ 1: status APIのURLを組み立てる, 2: JSONを取得する, 3: dictでなければ失敗させる ]
# 引数: [ repository: owner/name形式のrepository, sha: commit SHA, token: 認証token（任意） ]
# 戻り値: [ status: 統合status辞書 ]
# エラー: [ RuntimeError: 応答が想定外の形式 ]
# 副作用: [ GitHub APIへ通信する ]
# }
def fetch_combined_status(repository: str, sha: str, token: str | None = None) -> dict[str, object]:
    payload = _request_json(f"https://api.github.com/repos/{repository}/commits/{sha}/status", token)
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected commit status response")
    return payload


# {
# 責務: [ fetch_check_runs: commitのcheck run一覧をGitHub APIから取得する ]
# 処理: [ 1: check-runs APIのURLを組み立てる, 2: JSONを取得する, 3: dictでなければ失敗させる ]
# 引数: [ repository: owner/name形式のrepository, sha: commit SHA, token: 認証token（任意） ]
# 戻り値: [ checks: check run辞書 ]
# エラー: [ RuntimeError: 応答が想定外の形式 ]
# 副作用: [ GitHub APIへ通信する ]
# }
def fetch_check_runs(repository: str, sha: str, token: str | None = None) -> dict[str, object]:
    payload = _request_json(f"https://api.github.com/repos/{repository}/commits/{sha}/check-runs", token)
    if not isinstance(payload, dict):
        raise RuntimeError("Unexpected check-runs response")
    return payload


# {
# 責務: [ _ref_name: PR のbase・headのbranch名を返す ]
# 処理: [ 1: 指定側の辞書を取り出す, 2: refを文字列で返す ]
# 引数: [ pr: PR情報, side: base またはhead ]
# 戻り値: [ ref: branch名、無ければ空文字 ]
# }
def _ref_name(pr: dict[str, object], side: str) -> str:
    value = pr.get(side)
    return str(value.get("ref") or "") if isinstance(value, dict) else ""


# {
# 責務: [ _repo_name: PR のbase・headのrepository名を返す ]
# 処理: [ 1: 指定側の辞書を取り出す, 2: repositoryのfull_nameを返す ]
# 引数: [ pr: PR情報, side: base またはhead ]
# 戻り値: [ name: owner/name、無ければ空文字 ]
# }
def _repo_name(pr: dict[str, object], side: str) -> str:
    value = pr.get(side)
    if not isinstance(value, dict):
        return ""
    repo = value.get("repo")
    return str(repo.get("full_name") or "") if isinstance(repo, dict) else ""


# {
# 責務: [ evaluate: PR・status・check・差分を見て自動処理を止めるべきか判定する ]
# 処理: [ 1: 既定branchとdraft・open状態を確認する, 2: base・head・repositoryの一致を確認する, 3: mergeabilityを確認する, 4: 統合statusを確認する, 5: check runが完了し成功しているか確認する, 6: 許可prefix外の差分を確認する, 7: 結果を返す ]
# 引数: [ branch: 現在のbranch, pr: PR情報, status: 統合status, checks: check run情報, files: 変更file一覧, allowed_prefixes: 許可するpath prefix, expected_repository: 期待するrepository, expected_base: 期待するbase branch ]
# 戻り値: [ result: SafetyResult ]
# }
def evaluate(
    branch: str,
    pr: dict[str, object],
    status: dict[str, object],
    checks: dict[str, object],
    files: list[str],
    allowed_prefixes: tuple[str, ...] = (),
    *,
    expected_repository: str = DEFAULT_REPOSITORY,
    expected_base: str = "main",
) -> SafetyResult:
    reasons: list[str] = []
    if branch in {"main", "master"}:
        reasons.append("working directly on the default branch is blocked")

    if str(pr.get("state") or "open") != "open":
        reasons.append("pull request is not open")

    if bool(pr.get("draft")):
        reasons.append("pull request is still a draft")

    base_ref = _ref_name(pr, "base")
    head_ref = _ref_name(pr, "head")
    base_repo = _repo_name(pr, "base")
    head_repo = _repo_name(pr, "head")

    if base_ref and base_ref != expected_base:
        reasons.append(f"pull request base is {base_ref}, expected {expected_base}")
    if head_ref and branch and branch != head_ref:
        reasons.append(f"working branch {branch} does not match PR head {head_ref}")
    if base_repo and base_repo != expected_repository:
        reasons.append(f"pull request base repository is {base_repo}, expected {expected_repository}")
    if head_repo and head_repo != expected_repository:
        reasons.append(f"pull request head repository is {head_repo}, expected {expected_repository}")
    if head_ref and base_ref and head_ref == base_ref:
        reasons.append("pull request head and base branches must differ")

    mergeable = pr.get("mergeable")
    mergeable_state = str(pr.get("mergeable_state") or "unknown")
    if mergeable is False:
        reasons.append("pull request is not mergeable")
    elif mergeable is None or mergeable_state == "unknown":
        reasons.append("pull request mergeability is unknown")
    elif mergeable_state not in SAFE_MERGEABLE_STATES:
        reasons.append(f"pull request mergeable_state={mergeable_state}")

    combined = str(status.get("state") or "pending")
    if combined in BLOCKING_STATUS_STATES:
        reasons.append(f"CI/status checks are {combined}")

    raw_runs = checks.get("check_runs", [])
    if isinstance(raw_runs, list):
        for run in raw_runs:
            if not isinstance(run, dict):
                continue
            name = str(run.get("name") or "unnamed check")
            run_status = str(run.get("status") or "")
            conclusion = run.get("conclusion")
            if run_status != "completed":
                reasons.append(f"check is not complete: {name} ({run_status or 'unknown'})")
            elif conclusion not in SAFE_CHECK_CONCLUSIONS:
                reasons.append(f"check did not pass: {name} ({conclusion or 'unknown'})")

    if allowed_prefixes:
        unexpected = [path for path in files if not path.startswith(allowed_prefixes)]
        if unexpected:
            reasons.append("unexpected diff: " + ", ".join(unexpected[:8]))

    return SafetyResult(not reasons, tuple(reasons))


# {
# 責務: [ parse_args: pr_safety CLIの引数を解析する ]
# 処理: [ 1: argparserを作る, 2: 引数を解析して返す ]
# 引数: [ argv: コマンドライン引数のlist, pr: PR番号, --repo: 対象repository, --base: 期待するbase branch（既定main）, --allow-prefix: 許可するpath prefix（複数可）, --json: JSON形式で出力する ]
# 戻り値: [ args: 解析結果のNamespace ]
# }
def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stop automated PR handling on unsafe or unknown states.")
    parser.add_argument("pr", type=int)
    parser.add_argument("--repo", default=DEFAULT_REPOSITORY)
    parser.add_argument("--base", default="main")
    parser.add_argument("--allow-prefix", action="append", default=[])
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


# {
# 責務: [ main: PR安全検査CLIを実行する ]
# 処理: [ 1: 引数を解析する, 2: 現在branchと差分を取得する, 3: PR・status・check runをGitHub APIから取得する, 4: evaluateで判定する, 5: 結果を表示し終了codeを返す ]
# 引数: [ argv: コマンドライン引数のlist（Noneならsys.argv[1:]） ]
# 戻り値: [ code: 0は合格、1は停止、2は取得失敗 ]
# エラー: [ RuntimeError・OSError・CalledProcessError: stderrへ表示しcode 2を返す ]
# 副作用: [ git・GitHub APIへ通信する, 環境変数GITHUB_TOKENを読む, 標準出力・標準エラーへ表示する ]
# }
def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    token = os.getenv("GITHUB_TOKEN")
    try:
        branch = current_branch()
        files = changed_files(args.base)
        pr = fetch_pr(args.repo, args.pr, token)
        head = pr.get("head")
        if not isinstance(head, dict) or not head.get("sha"):
            raise RuntimeError("Pull request head SHA is unavailable")
        sha = str(head["sha"])
        status = fetch_combined_status(args.repo, sha, token)
        checks = fetch_check_runs(args.repo, sha, token)
        result = evaluate(
            branch,
            pr,
            status,
            checks,
            files,
            tuple(args.allow_prefix),
            expected_repository=args.repo,
            expected_base=args.base,
        )
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps({"ok": result.ok, "reasons": result.reasons}, ensure_ascii=False))
    elif result.ok:
        print("PR safety: OK")
    else:
        print("PR safety: BLOCKED")
        for reason in result.reasons:
            print(f"- {reason}")
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
