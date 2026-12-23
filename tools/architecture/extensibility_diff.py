from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict

from extensibility_check import Finding

# 差分の行で判定する禁止規則（XQG000 は対象ファイルに含まれるだけで失敗にする）
BLOCKING_LINE_RULES = frozenset({"XQG101", "XQG102", "XQG201"})
# 対象ファイルに触れた時に分割レビューを要求する規則（XQG301）
AUDIT_FILE_RULE = "XQG301"
# unified diff の hunk 見出し（旧・新の開始行と行数。行数の省略時は1）
HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


# {
# 責務: [ parse_added_lines: unified diff から追加された行番号を抽出する ]
# 処理: [ 1: hunk見出しで旧新の残り行数を設定する, 2: hunk内の+行を新ファイルの行番号として集める, 3: hunk外の+++行で対象パスを切り替える ]
# 引数: [ diff_text: git diff 相当の unified diff 全文（外部コマンドは起動しない）]
# 戻り値: [ added: 対象パス（b/ 接頭辞を除いた相対パス）から追加行番号の集合への対応 ]
# }
def parse_added_lines(diff_text: str) -> dict[str, set[int]]:
    added: dict[str, set[int]] = {}
    current: str | None = None
    new_line = 0
    remaining_old = 0
    remaining_new = 0
    for raw in diff_text.splitlines():
        # hunk の内側では、追加行の内容が +++ や --- に見えても見出しとして扱わない
        if remaining_old > 0 or remaining_new > 0:
            if raw.startswith("+"):
                if current is not None:
                    added[current].add(new_line)
                new_line += 1
                remaining_new -= 1
            elif raw.startswith("-"):
                remaining_old -= 1
            elif raw.startswith("\\"):
                continue
            else:
                new_line += 1
                remaining_old -= 1
                remaining_new -= 1
            continue
        match = HUNK_HEADER.match(raw)
        if match:
            new_line = int(match.group(3))
            remaining_old = int(match.group(2) or 1)
            remaining_new = int(match.group(4) or 1)
            continue
        if raw.startswith("+++ "):
            target = raw[4:].strip()
            if target == "/dev/null":
                current = None
            else:
                current = target[2:] if target.startswith("b/") else target
                added.setdefault(current, set())
    return added


# {
# 責務: [ evaluate_diff: 差分で追加された行に関係する違反と監査対象を選ぶ ]
# 処理: [ 1: 追加行上の禁止規則違反を差し戻し対象にする, 2: 対象ファイルに触れた大きいファイルを監査対象にする, 3: 差分に無いファイルの違反は除外する ]
# 引数: [ found: 全体検査の違反一覧, added: parse_added_lines の結果 ]
# 戻り値: [ result: (差し戻し対象, 分割レビュー対象) の組 ]
# }
def evaluate_diff(
    found: list[Finding], added: dict[str, set[int]]
) -> tuple[list[Finding], list[Finding]]:
    blocking: list[Finding] = []
    audit: list[Finding] = []
    for item in found:
        lines = added.get(item.path, set())
        if item.rule == "XQG000" and item.path in added:
            blocking.append(item)
        elif item.rule in BLOCKING_LINE_RULES and item.line in lines:
            blocking.append(item)
        elif item.rule == AUDIT_FILE_RULE and lines:
            audit.append(item)
    return blocking, audit


# {
# 責務: [ build_diff_report: 差分評価の結果を機械可読な報告構造へまとめる ]
# 処理: [ 1: 差し戻し対象と監査対象を辞書へ変換する, 2: 規則ごとの差し戻し件数を数える, 3: 差し戻しが無ければ合格とする ]
# 引数: [ blocking: 差し戻し対象, audit: 分割レビュー対象 ]
# 戻り値: [ report: ok・blocking_count・audit_count・counts_by_rule・blocking・audit を持つ辞書 ]
# }
def build_diff_report(blocking: list[Finding], audit: list[Finding]) -> dict[str, object]:
    return {
        "ok": not blocking,
        "blocking_count": len(blocking),
        "audit_count": len(audit),
        "counts_by_rule": dict(sorted(Counter(item.rule for item in blocking).items())),
        "blocking": [asdict(item) for item in blocking],
        "audit": [asdict(item) for item in audit],
    }
