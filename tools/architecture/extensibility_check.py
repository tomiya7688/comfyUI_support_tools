from __future__ import annotations

import argparse
import ast
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

# 検査対象の既定ディレクトリ（legacy の scripts/ 配下の .py を見る）
SCAN_DIRECTORY = "scripts"
# UI層として扱う接頭辞（XQG201 の対象）
UI_LAYER_PREFIX = "scripts/tabs/"
# モジュール直下の固定リストとみなす最小の文字列要素数（XQG101）
CENTRAL_LIST_MIN_ITEMS = 6
# 中央の文字列分岐とみなす最小の分岐数（XQG102）
CENTRAL_BRANCH_MIN_ARMS = 3
# ファイルの責務監査トリガーとなる行数（XQG301）
FILE_AUDIT_LINES = 1000
# クラスの責務監査トリガーとなる行数（XQG302）
CLASS_AUDIT_LINES = 500
# 外部処理の呼出し名の接頭辞（XQG201。UI層では新規に増やさない）
EXTERNAL_CALL_PREFIXES = ("subprocess.", "requests.", "urllib.request.", "shutil.")
# 外部処理の呼出し名の完全一致（XQG201）
EXTERNAL_CALLS = frozenset({"os.system", "os.popen", "os.remove", "os.unlink", "os.rename"})
# httpx の HTTP 操作名（httpx.URL 等の通信しない呼出しは含めない）（XQG201）
HTTPX_METHODS = frozenset({"get", "post", "put", "patch", "delete", "request", "stream", "send"})
# 文字列要素を数える集合型の呼出し（frozenset({...}) 等を中身の固定リストとして扱う）
COLLECTION_WRAPPERS = frozenset({"frozenset", "set", "tuple", "list", "dict"})
# 行数による責務監査の規則ID（監査結果として返すが、baseline 比較の失敗にはしない）
AUDIT_RULES = frozenset({"XQG301", "XQG302"})
# 規則ID ごとの説明（報告の見出しに使う）
RULE_TEXT = {
    "XQG000": "構文エラーのため検査できない",
    "XQG101": "モジュール直下の固定リストへ要素を列挙している（registryの登録へ分ける）",
    "XQG102": "文字列の分岐を if/elif で列挙している（追加のたびに中央分岐を編集する）",
    "XQG201": "UI層（scripts/tabs）で外部処理（subprocess・通信・ファイル変更）を直接行っている",
    "XQG301": "ファイルが責務監査の行数を超えている（新責務の追加は分割レビュー対象）",
    "XQG302": "クラスが責務監査の行数を超えている（新責務の追加は分割レビュー対象）",
}


# {
# 責務: [ Finding: 検査で見つかった違反1件を表す ]
# フィールド: [ path: 対象ファイル, line: 行, rule: 規則ID, message: 内容 ]
# }
@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str
    message: str


# {
# 責務: [ _name: AST式をdotted名へ変換する ]
# 処理: [ 1: Name・Attributeを連結する, 2: 扱えない式は空文字を返す ]
# 引数: [ node: AST式 ]
# 戻り値: [ name: dotted名（扱えない場合は空文字） ]
# }
def _name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _name(node.value)
        return f"{base}.{node.attr}" if base else ""
    return ""


# {
# 責務: [ _string_item_count: 固定リスト値の文字列要素数を数える ]
# 処理: [ 1: 集合型の呼出しを中身へ展開する, 2: dictのキーと値、list・tuple・setの要素を数える ]
# 引数: [ node: 代入の右辺式 ]
# 戻り値: [ count: 文字列リテラルの要素数 ]
# }
def _string_item_count(node: ast.AST) -> int:
    if (
        isinstance(node, ast.Call)
        and _name(node.func) in COLLECTION_WRAPPERS
        and len(node.args) == 1
    ):
        return _string_item_count(node.args[0])
    if isinstance(node, ast.Dict):
        items: list[ast.AST] = [key for key in node.keys if key is not None] + list(node.values)
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        items = list(node.elts)
    else:
        return 0
    return sum(
        1 for item in items if isinstance(item, ast.Constant) and isinstance(item.value, str)
    )


# {
# 責務: [ _central_list_findings: モジュール直下の固定リストを検出する ]
# 処理: [ 1: 直下の代入文を見る, 2: 文字列要素が閾値以上の値を違反にする ]
# 引数: [ path: 対象ファイル, tree: 解析済みAST ]
# 戻り値: [ findings: XQG101 の違反一覧 ]
# }
def _central_list_findings(path: str, tree: ast.Module) -> list[Finding]:
    findings: list[Finding] = []
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets, value = statement.targets, statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            targets, value = [statement.target], statement.value
        else:
            continue
        names = [_name(target) for target in targets]
        if "__all__" in names or value is None:
            continue
        count = _string_item_count(value)
        if count >= CENTRAL_LIST_MIN_ITEMS:
            label = ", ".join(name or "?" for name in names)
            findings.append(
                Finding(
                    path,
                    statement.lineno,
                    "XQG101",
                    f"{label}: 文字列{count}件の固定リスト",
                )
            )
    return findings


# {
# 責務: [ _is_string_arm: if の条件が文字列の一致比較かを判定する ]
# 処理: [ 1: == の文字列比較を見る, 2: in の文字列の並びを見る ]
# 引数: [ test: if の条件式 ]
# 戻り値: [ is_arm: 文字列の分岐として数えるならtrue ]
# }
def _is_string_arm(test: ast.AST) -> bool:
    if not isinstance(test, ast.Compare) or len(test.ops) != 1:
        return False
    operator, comparator = test.ops[0], test.comparators[0]
    if isinstance(operator, ast.Eq):
        return any(
            isinstance(side, ast.Constant) and isinstance(side.value, str)
            for side in (test.left, comparator)
        )
    if isinstance(operator, ast.In) and isinstance(comparator, (ast.Tuple, ast.List, ast.Set)):
        return any(
            isinstance(item, ast.Constant) and isinstance(item.value, str)
            for item in comparator.elts
        )
    return False


# {
# 責務: [ _central_branch_findings: 文字列の if/elif 分岐の列挙を検出する ]
# 処理: [ 1: elif 連鎖の先頭だけを見る, 2: 文字列の分岐数が閾値以上の連鎖を違反にする ]
# 引数: [ path: 対象ファイル, tree: 解析済みAST ]
# 戻り値: [ findings: XQG102 の違反一覧 ]
# }
def _central_branch_findings(path: str, tree: ast.Module) -> list[Finding]:
    elif_nodes: set[int] = set()
    for node in ast.walk(tree):
        # 連鎖の追跡（下記）と同じく、else が1文の時だけ elif の続きとして抑制する
        if isinstance(node, ast.If) and len(node.orelse) == 1:
            if isinstance(node.orelse[0], ast.If):
                elif_nodes.add(id(node.orelse[0]))
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.If) or id(node) in elif_nodes:
            continue
        arms = 0
        current: ast.If | None = node
        while current is not None:
            arms += 1 if _is_string_arm(current.test) else 0
            nxt = current.orelse[0] if len(current.orelse) == 1 else None
            current = nxt if isinstance(nxt, ast.If) else None
        if arms >= CENTRAL_BRANCH_MIN_ARMS:
            findings.append(Finding(path, node.lineno, "XQG102", f"文字列の分岐{arms}件の中央分岐"))
    return findings


# {
# 責務: [ _is_external_call: 呼出し名が外部処理（実行・通信・ファイル変更）か判定する ]
# 処理: [ 1: 接頭辞と完全一致を見る, 2: httpx の HTTP 操作名を見る ]
# 引数: [ name: dotted呼出し名 ]
# 戻り値: [ is_external: 外部処理ならtrue ]
# }
def _is_external_call(name: str) -> bool:
    if name.startswith(EXTERNAL_CALL_PREFIXES) or name in EXTERNAL_CALLS:
        return True
    head, _, method = name.rpartition(".")
    return head == "httpx" and method in HTTPX_METHODS


# {
# 責務: [ _ui_external_findings: UI層の外部処理の直接呼出しを検出する ]
# 処理: [ 1: 全呼出しを列挙する, 2: 外部処理の呼出しを違反にする ]
# 引数: [ path: 対象ファイル, tree: 解析済みAST ]
# 戻り値: [ findings: XQG201 の違反一覧 ]
# }
def _ui_external_findings(path: str, tree: ast.Module) -> list[Finding]:
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = _name(node.func)
            if _is_external_call(name):
                findings.append(Finding(path, node.lineno, "XQG201", f"UI層で {name} を直接呼出し"))
    return findings


# {
# 責務: [ _size_findings: ファイルとクラスの行数による責務監査の対象を検出する ]
# 処理: [ 1: ファイル全体の行数を見る, 2: クラスの行数を見る ]
# 引数: [ path: 対象ファイル, source: ソース全文, tree: 解析済みAST ]
# 戻り値: [ findings: XQG301・XQG302 の違反一覧 ]
# }
def _size_findings(path: str, source: str, tree: ast.Module) -> list[Finding]:
    findings: list[Finding] = []
    file_lines = len(source.splitlines())
    if file_lines > FILE_AUDIT_LINES:
        findings.append(Finding(path, 1, "XQG301", f"ファイル {file_lines} 行"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            size = (node.end_lineno or node.lineno) - node.lineno + 1
            if size > CLASS_AUDIT_LINES:
                findings.append(
                    Finding(path, node.lineno, "XQG302", f"クラス {node.name} が {size} 行")
                )
    return findings


# {
# 責務: [ scan_source: 1つのPythonソースを検査して違反一覧を返す ]
# 処理: [ 1: 構文解析する, 2: 各規則の検出を実行する, 3: 行番号順に並べる ]
# 引数: [ path: scripts/ からの相対パス（/区切り）, source: ソース全文 ]
# 戻り値: [ findings: 見つかった違反の一覧 ]
# }
def scan_source(path: str, source: str) -> list[Finding]:
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as error:
        return [Finding(path, error.lineno or 1, "XQG000", f"構文エラー: {error.msg}")]
    findings = _central_list_findings(path, tree) + _central_branch_findings(path, tree)
    if path.startswith(UI_LAYER_PREFIX):
        findings += _ui_external_findings(path, tree)
    findings += _size_findings(path, source, tree)
    return sorted(findings, key=lambda item: (item.line, item.rule))


# {
# 責務: [ load_baseline: 既存違反の許容数と理由を読む ]
# 処理: [ 1: baseline JSONを読む, 2: (path, rule) ごとの許容数と理由へ変換する ]
# 引数: [ path: baseline JSON のパス ]
# 戻り値: [ result: (path, rule) から (許容数, 理由) への対応 ]
# }
def load_baseline(path: Path) -> dict[tuple[str, str], tuple[int, str]]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    result: dict[tuple[str, str], tuple[int, str]] = {}
    for item in data.get("allow", []):
        result[(item["path"], item["rule"])] = (int(item["max_count"]), item["reason"])
    return result


# {
# 責務: [ compare_baseline: 検出数と baseline を比べて差し戻し事項を作る ]
# 処理: [ 1: 監査規則（XQG301・XQG302）を比較から除外する, 2: 許容数を超えた組を違反にする, 3: 理由の無い許容を違反にする, 4: 減った許容を更新対象にする ]
# 引数: [ found: 検出違反, baseline: 許容数と理由 ]
# 戻り値: [ errors: 失敗として報告する文字列の一覧 ]
# }
def compare_baseline(
    found: list[Finding], baseline: dict[tuple[str, str], tuple[int, str]]
) -> list[str]:
    # 監査規則は分割レビューのトリガーであり失敗にしないため、検出と baseline の両方から外す
    counts = Counter((item.path, item.rule) for item in found if item.rule not in AUDIT_RULES)
    errors: list[str] = []
    for key, count in sorted(counts.items()):
        allowed, reason = baseline.get(key, (0, ""))
        if count > allowed:
            errors.append(f"{key[0]} {key[1]}: {count} violation(s), baseline allows {allowed}")
        elif allowed and not reason.strip():
            errors.append(f"{key[0]} {key[1]}: baseline reason is required")
    for key, (allowed, _) in sorted(baseline.items()):
        if key[1] in AUDIT_RULES:
            continue
        count = counts.get(key, 0)
        if count < allowed:
            errors.append(f"{key[0]} {key[1]}: baseline can be reduced from {allowed} to {count}")
    return errors


# {
# 責務: [ scan_repository: scripts/ 配下を検査し baseline と比べる ]
# 処理: [ 1: baselineを読む, 2: .py を検査する, 3: baseline と比べる ]
# 引数: [ root: リポジトリのルート, baseline_path: baseline JSON（省略時は既定の場所）]
# 戻り値: [ result: (違反一覧（XQG301・XQG302の監査結果を含む）, 失敗一覧（監査規則は含まない）) ]
# }
def scan_repository(
    root: Path, baseline_path: Path | None = None
) -> tuple[list[Finding], list[str]]:
    baseline = load_baseline(
        baseline_path or root / "tools/architecture/extensibility_baseline.json"
    )
    found: list[Finding] = []
    for path in sorted((root / SCAN_DIRECTORY).rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        found.extend(scan_source(rel, path.read_text(encoding="utf-8")))
    return found, compare_baseline(found, baseline)


# {
# 責務: [ build_report: 検査結果を機械可読な報告構造へまとめる ]
# 処理: [ 1: 違反の一覧を辞書へ変換する, 2: 規則ごとの件数を数える, 3: 合否を決める ]
# 引数: [ found: 検出違反, errors: 失敗一覧 ]
# 戻り値: [ report: ok・counts_by_rule・findings・errors を持つ辞書 ]
# }
def build_report(found: list[Finding], errors: list[str]) -> dict[str, object]:
    return {
        "ok": not errors,
        "finding_count": len(found),
        "counts_by_rule": dict(sorted(Counter(item.rule for item in found).items())),
        "findings": [asdict(item) for item in found],
        "errors": errors,
    }


# {
# 責務: [ main: コマンドライン入口で検査結果を表示し終了コードを返す ]
# 処理: [ 1: 引数を読む, 2: 検査する, 3: テキストまたはJSONで表示する ]
# 引数: [ argv: 引数一覧（省略時は sys.argv）]
# 戻り値: [ exit_code: 合格0・失敗1 ]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Detect extensibility forbidden patterns (stage 1, not wired into CI)."
    )
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--json", action="store_true", help="機械可読なJSON報告を出す")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    baseline = args.baseline.resolve() if args.baseline else None
    found, errors = scan_repository(root, baseline)
    if args.json:
        print(json.dumps(build_report(found, errors), ensure_ascii=False, indent=2))
        return 0 if not errors else 1
    for item in found:
        print(f"[{item.rule}] {item.path}:{item.line}: {item.message}")
    for error in errors:
        print(f"FAIL: {error}")
    if errors:
        return 1
    print(f"PASS: extensibility check ({len(found)} baselined finding(s), no new findings)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
