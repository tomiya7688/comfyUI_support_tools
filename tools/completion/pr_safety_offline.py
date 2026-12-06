"""GitHubから取得済みのPR情報を、pr_safety.py と同じ判定規則で評価する。

TLS検証がcertifiのみに限られる環境（クラウドのサンドボックスなど）で、
`pr_safety.py` がGitHub APIへ接続できない時の代替。判定は pr_safety.evaluate をそのまま使う。
入力はGitHubのJSON応答を保存したファイルで、取得元はPR・コミットステータス・チェックランの3つ。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pr_safety import DEFAULT_REPOSITORY, changed_files, current_branch, evaluate


# {
#   責務: [load_json: 保存済みのGitHub応答JSONを読み込む]
#   処理: [1: ファイルをUTF-8で開く, 2: JSONとして解釈する]
#   引数: [path: 読み込むJSONファイルのパス]
#   戻り値: [dict[str, object]: 読み込んだJSONの辞書]
#   エラー: [OSError: ファイルを読めない場合, ValueError: JSONとして不正な場合]
# }
def load_json(path: str) -> dict[str, object]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} はJSONオブジェクトではありません")
    return data


# {
#   責務: [with_mergeable: PR応答にmergeableが無い時、mergeable_stateからmergeableを導く]
#   処理: [1: mergeableが既にあればそのまま返す, 2: mergeable_stateがcleanならTrueを足す, 3: それ以外は元のまま返す]
#   引数: [pr: GitHubのPR詳細のdict]
#   戻り値: [dict[str, object]: mergeableを補ったPR詳細]
#   補足: [GitHubの定義では clean は競合なしかつ必須チェック通過。既存の値は上書きしない]
# }
def with_mergeable(pr: dict[str, object]) -> dict[str, object]:
    """MCPのPR応答には mergeable が無いため、mergeable_state から導く。

    GitHubの定義では mergeable_state が clean なら、競合が無く必須チェックも通っている。
    mergeable が既にあればそれを優先し、無い時だけ clean を True とみなす。
    """
    if "mergeable" in pr:
        return pr
    state = str(pr.get("mergeable_state") or "")
    if state == "clean":
        return {**pr, "mergeable": True}
    return pr


# {
#   責務: [parse_args: オフライン評価の引数を解釈する]
#   処理: [PR番号、保存済みJSONのパス、基準ブランチ、許可する差分の接頭辞を読む]
#   引数: [argv: コマンドライン引数の一覧]
#   戻り値: [argparse.Namespace: 解釈した引数]
# }
def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="GitHub取得済みJSONでPR安全判定を行う（pr_safety.pyの代替）。"
    )
    parser.add_argument("--pr-json", required=True, help="PR詳細（pull_request_read get）のJSON")
    parser.add_argument(
        "--status-json", required=True, help="コミットステータス（get_status）のJSON"
    )
    parser.add_argument("--checks-json", required=True, help="チェックラン（get_check_runs）のJSON")
    parser.add_argument("--repo", default=DEFAULT_REPOSITORY)
    parser.add_argument("--base", default="main")
    parser.add_argument("--allow-prefix", action="append", default=[])
    return parser.parse_args(argv)


# {
#   責務: [verify_heads: 3つのJSONが同じヘッドSHAを指すことを確認する]
#   処理: [1: PRのhead.shaを基準にする, 2: ステータスのsha、チェックランのhead_shaが無い・違う場合は例外にする]
#   引数: [pr: PR詳細, status: コミットステータス, checks: チェックラン]
#   戻り値: []
#   エラー: [ValueError: SHAが欠けている、または一致しない場合]
#   補足: [古いコミットの成功結果で未確認のヘッドを通さないための照合]
# }
def verify_heads(
    pr: dict[str, object], status: dict[str, object], checks: dict[str, object]
) -> None:
    head = pr.get("head")
    if not isinstance(head, dict) or not head.get("sha"):
        raise ValueError("PRのhead.shaがありません")
    sha = str(head["sha"])
    if str(status.get("sha") or "") != sha:
        raise ValueError(f"ステータスのshaがPRのheadと一致しません: {status.get('sha')}")
    seen: list[str] = []
    if checks.get("head_sha") is not None:
        seen.append(str(checks["head_sha"]))
    runs = checks.get("check_runs")
    if isinstance(runs, list):
        for run in runs:
            if isinstance(run, dict) and run.get("head_sha") is not None:
                seen.append(str(run["head_sha"]))
    if not seen:
        raise ValueError("チェックランのhead_shaがありません（照合できないため判定しない）")
    for value in seen:
        if value != sha:
            raise ValueError(f"チェックランのhead_shaがPRのheadと一致しません: {value}")


# {
#   責務: [main: 保存済みJSONで安全判定を行い、結果を表示する]
#   処理: [1: 入力JSONを読む, 2: 現在のブランチと差分を取る, 3: evaluateで判定する, 4: 結果を表示する]
#   引数: [argv: コマンドライン引数の一覧（省略時はsys.argv）]
#   戻り値: [int: 安全なら0、止めるべきなら1、入力エラーなら2]
#   副作用: [標準出力へ結果を出す]
# }
def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        pr = with_mergeable(load_json(args.pr_json))
        status = load_json(args.status_json)
        checks = load_json(args.checks_json)
        branch = current_branch()
        files = changed_files(args.base)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    try:
        verify_heads(pr, status, checks)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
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
    if result.ok:
        print("PR safety (offline): OK")
        return 0
    print("PR safety (offline): BLOCKED")
    for reason in result.reasons:
        print(f"- {reason}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
