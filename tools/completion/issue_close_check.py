"""Issue本文の受け入れ条件から、Issueを閉じてよいかを判定する。

本文の `- [ ]` / `- [x]` 行を数え、理由タグの無い未チェックが1件でもあれば CLOSE_BLOCKED とする。
未チェックがすべて理由タグ付き（[blocked:GPU] 等）なら PARTIAL として閉じずに一覧を出す。
全件チェック済みなら CLOSE_OK とする。判定の中身は文字列だけを受け取る純粋関数で行い、
本文の取得（gh api）と表示は外側に置く。
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = "tomiya7688/comfyUI_support_tools"
VERDICT_OK = "CLOSE_OK"
VERDICT_PARTIAL = "PARTIAL"
VERDICT_BLOCKED = "CLOSE_BLOCKED"
# 判定ごとの終了コード。CLOSE_OK のみ 0 で、閉じられない理由を区別する。
EXIT_CODES: dict[str, int] = {VERDICT_OK: 0, VERDICT_BLOCKED: 1, VERDICT_PARTIAL: 2}

# 受け入れ条件のチェックボックス行（- [ ] / - [x]）。インデントは許可する。
_CHECKBOX_PATTERN = re.compile(r"^\s*-\s*\[([ xX])\]\s*(.*?)\s*$")
# 未達の理由タグ。この3種類のみ有効とし、それ以外の [blocked:…] は理由として扱わない。
_REASON_PATTERN = re.compile(r"\[blocked:(GPU|REAL_ENV|DECISION)\]")


# {
#   責務: [CheckboxLine: 受け入れ条件の1行（チェック状態・本文・理由タグ）を保持する]
#   フィールド: [
#     checked: チェック済みかどうか
#     text: チェックボックス以降の本文
#     reason: 付いている理由タグ（GPU / REAL_ENV / DECISION）。無ければNone
#   ]
# }
@dataclass(frozen=True)
class CheckboxLine:
    checked: bool
    text: str
    reason: str | None


# {
#   責務: [CloseVerdict: Issueを閉じてよいかの判定結果と件数を保持する]
#   フィールド: [
#     total: チェックボックスの全件数
#     checked: チェック済みの件数
#     unchecked: 未チェックの件数
#     tagged: 理由タグ付きの未チェックの件数
#     verdict: CLOSE_OK / PARTIAL / CLOSE_BLOCKED のいずれか
#     note: 判定の理由を表す短い説明
#     unmet: 未チェックの行の一覧
#   ]
# }
@dataclass(frozen=True)
class CloseVerdict:
    total: int
    checked: int
    unchecked: int
    tagged: int
    verdict: str
    note: str
    unmet: tuple[CheckboxLine, ...]


# {
#   責務: [parse_checkboxes: 本文からチェックボックス行を順に取り出す]
#   処理: [
#     1: 本文を行ごとに分ける,
#     2: チェックボックス形式に一致する行を選ぶ,
#     3: チェック状態と本文と理由タグを CheckboxLine にまとめる
#   ]
#   引数: [body: Issue本文の文字列]
#   戻り値: [list[CheckboxLine]: 本文に現れた順のチェックボックス行の一覧]
# }
def parse_checkboxes(body: str) -> list[CheckboxLine]:
    lines: list[CheckboxLine] = []
    for raw in body.splitlines():
        match = _CHECKBOX_PATTERN.match(raw)
        if match is None:
            continue
        mark, text = match.group(1), match.group(2)
        reason_match = _REASON_PATTERN.search(text)
        reason = reason_match.group(1) if reason_match else None
        lines.append(CheckboxLine(checked=mark != " ", text=text, reason=reason))
    return lines


# {
#   責務: [judge_body: 本文の受け入れ条件からIssueを閉じてよいかを判定する]
#   処理: [
#     1: チェックボックス行を取り出す,
#     2: 件数を数える,
#     3: 判定不能（0件）または理由なしの未達があれば CLOSE_BLOCKED とする,
#     4: 理由タグ付きの未達だけが残れば PARTIAL とする,
#     5: それ以外は全件チェック済みとして CLOSE_OK とする
#   ]
#   引数: [body: Issue本文の文字列]
#   戻り値: [CloseVerdict: 判定・件数・未達の行の一覧]
# }
def judge_body(body: str) -> CloseVerdict:
    lines = parse_checkboxes(body)
    unmet = tuple(line for line in lines if not line.checked)
    total = len(lines)
    checked = total - len(unmet)
    tagged = sum(1 for line in unmet if line.reason is not None)
    untagged = len(unmet) - tagged

    if total == 0:
        verdict, note = VERDICT_BLOCKED, "チェックボックスが無く判定不能です"
    elif untagged > 0:
        verdict, note = VERDICT_BLOCKED, "理由タグの無い未達があります"
    elif tagged > 0:
        verdict, note = VERDICT_PARTIAL, "理由付きの未達があるため閉じません"
    else:
        verdict, note = VERDICT_OK, "全件チェック済みです"

    return CloseVerdict(
        total=total,
        checked=checked,
        unchecked=len(unmet),
        tagged=tagged,
        verdict=verdict,
        note=note,
        unmet=unmet,
    )


# {
#   責務: [render_verdict: 判定結果を件数・判定行・未達の一覧の文字列にする]
#   処理: [
#     1: 件数の行を作る,
#     2: 判定行を作る,
#     3: 未達の行を理由タグの有無付きで並べる
#   ]
#   引数: [result: judge_body の判定結果]
#   戻り値: [str: 表示用の複数行文字列]
# }
def render_verdict(result: CloseVerdict) -> str:
    out = [
        f"件数: 全件={result.total} チェック済み={result.checked} "
        f"未チェック={result.unchecked} 理由タグ付き={result.tagged}",
        f"判定: {result.verdict}（{result.note}）",
    ]
    if result.unmet:
        out.append("未達の行:")
        for line in result.unmet:
            tag = f"[blocked:{line.reason}]" if line.reason else "理由タグなし"
            out.append(f"  - {tag} {line.text}")
    return "\n".join(out)


# {
#   責務: [fetch_issue_body: gh api でIssue本文を取得する]
#   処理: [
#     1: gh api で対象リポジトリのIssue本文のみを要求する,
#     2: 終了コードが0以外なら失敗として例外にする,
#     3: 取得した本文を返す
#   ]
#   引数: [issue_number: 対象Issueの番号]
#   戻り値: [str: Issue本文]
#   エラー: [RuntimeError: gh api が失敗した場合, OSError: gh を起動できない場合]
# }
def fetch_issue_body(issue_number: int) -> str:
    completed = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{REPOSITORY}/issues/{issue_number}",
            "--jq",
            ".body",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "gh api が失敗しました")
    return completed.stdout


# {
#   責務: [read_body_file: 指定されたファイルからIssue本文を読む]
#   処理: [1: UTF-8で本文ファイルを読み込む]
#   引数: [path: 本文を書いたファイルのパス]
#   戻り値: [str: ファイルの内容]
#   エラー: [OSError: ファイルを読めない場合]
# }
def read_body_file(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


# {
#   責務: [_positive_int: 正の整数のIssue番号を検証する]
#   処理: [1: 整数に変換する, 2: 1以上でなければ引数エラーにする]
#   引数: [value: コマンドラインの文字列]
#   戻り値: [int: 1以上の整数]
#   エラー: [argparse.ArgumentTypeError: 整数でない、または1未満の場合]
# }
def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"整数ではありません: {value}") from exc
    if number < 1:
        raise argparse.ArgumentTypeError(f"1以上の番号を指定してください: {value}")
    return number


# {
#   責務: [parse_args: 判定ツールのコマンドライン引数を解釈する]
#   処理: [1: Issue番号と任意の本文ファイルを読む]
#   引数: [argv: コマンドライン引数の一覧]
#   戻り値: [argparse.Namespace: 解釈した引数（issue, body_file）]
# }
def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Issueを閉じてよいかを受け入れ条件から判定する")
    parser.add_argument("issue", type=_positive_int, help="対象Issueの番号")
    parser.add_argument(
        "--body-file",
        default=None,
        help="本文を読むファイル。省略時は gh api で取得する",
    )
    return parser.parse_args(argv)


# {
#   責務: [main: 本文の取得・判定・表示を行い、判定に応じた終了コードを返す]
#   処理: [
#     1: 引数を解釈する,
#     2: 本文ファイルまたは gh api から本文を得る,
#     3: judge_body で判定する,
#     4: 結果を表示する,
#     5: 判定に応じた終了コードを返す
#   ]
#   引数: [argv: コマンドライン引数の一覧。Noneなら sys.argv を使う]
#   戻り値: [int: CLOSE_OK=0, CLOSE_BLOCKED・取得失敗=1, PARTIAL=2]
# }
def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.body_file is not None:
            body = read_body_file(args.body_file)
        else:
            body = fetch_issue_body(args.issue)
    except (OSError, RuntimeError) as exc:
        print(f"本文を取得できません: {exc}", file=sys.stderr)
        return EXIT_CODES[VERDICT_BLOCKED]
    result = judge_body(body)
    print(render_verdict(result))
    return EXIT_CODES[result.verdict]


if __name__ == "__main__":
    raise SystemExit(main())
