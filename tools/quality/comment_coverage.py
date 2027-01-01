"""JSON-like Comment Outs の適用状況（coverage）を集計する検査ツール。

実行: python -m tools.quality.comment_coverage [--path-prefix PREFIX] [--list] [--fail-on-unapplied]
適用範囲と判定基準は doc/コメント適用範囲.md を正本とする。
"""

from __future__ import annotations

import argparse
import ast
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from tools.quality.quality_gate import _comment_block_before, _declaration_start

# 適用対象外のpath接頭辞（外部checkout・vendor・生成物・配布物）。判定根拠は設計書の適用範囲節を参照
EXCLUDED_PREFIXES = (
    "external/",
    "licenses/",
    "doc/generated/",
    "vendor/",
    "third_party/",
    "build/",
    "dist/",
)
# 宣言種別の表示名
KIND_CLASS = "class"
KIND_METHOD = "method"
KIND_FUNCTION = "function"


# {
# 責務: [ DeclarationCoverage: 1宣言のcomment適用結果を保持する ]
# フィールド: [ path: file path, line: 宣言開始行, name: 宣言名, kind: 宣言種別, missing: 不足項目 ]
# 処理: [ 1: 不足項目が空なら適用済みと判定する ]
# }
@dataclass(frozen=True)
class DeclarationCoverage:
    path: str
    line: int
    name: str
    kind: str
    missing: tuple[str, ...]

    # {
    # 責務: [ applied: 宣言commentが規約を満たすか返す ]
    # 処理: [ 1: 不足項目の有無を返す ]
    # 引数: []
    # 戻り値: [ applied: 適用済みならtrue ]
    # }
    @property
    def applied(self) -> bool:
        return not self.missing


# {
# 責務: [ FileCoverage: 1 fileの解析結果を保持する ]
# フィールド: [ path: file path, declarations: 宣言結果, error: 判定不能の理由（なければNone） ]
# 処理: [ 1: errorが無ければ宣言結果を集計対象とする ]
# }
@dataclass(frozen=True)
class FileCoverage:
    path: str
    declarations: tuple[DeclarationCoverage, ...]
    error: str | None


# {
# 責務: [ CoverageSummary: 全体と配下directoryごとの集計を保持する ]
# フィールド: [ files: 対象file数, declarations: 宣言総数, applied: 適用数, unapplied: 未適用数, indeterminate: 判定不能file数, by_directory: directory別(総数, 適用数) ]
# 処理: [ 1: 集計結果を保持する ]
# }
@dataclass(frozen=True)
class CoverageSummary:
    files: int
    declarations: int
    applied: int
    unapplied: int
    indeterminate: int
    by_directory: dict[str, tuple[int, int]]


# {
# 責務: [ _in_scope: pathが適用対象か判定する ]
# 処理: [ 1: Python fileか確認する, 2: 除外接頭辞を確認する, 3: 指定接頭辞に一致するか確認する ]
# 引数: [ path: git上の相対path, path_prefixes: 絞り込み接頭辞（空なら全件） ]
# 戻り値: [ in_scope: 対象ならtrue ]
# }
def _in_scope(path: str, path_prefixes: tuple[str, ...]) -> bool:
    normalized = Path(path).as_posix()
    if not normalized.endswith(".py") or normalized.startswith(EXCLUDED_PREFIXES):
        return False
    return not path_prefixes or normalized.startswith(path_prefixes)


# {
# 責務: [ tracked_python_files: 適用対象のtracked Python fileを列挙する ]
# 処理: [ 1: git ls-filesを実行する, 2: 対象範囲へ絞り込む, 3: 昇順で返す ]
# 引数: [ root: repository root, path_prefixes: 絞り込み接頭辞 ]
# 戻り値: [ files: 対象file一覧 ]
# }
def tracked_python_files(root: Path, path_prefixes: tuple[str, ...] = ()) -> tuple[str, ...]:
    result = subprocess.run(
        ["git", "ls-files", "*.py"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return tuple(
        sorted(path for path in result.stdout.splitlines() if _in_scope(path, path_prefixes))
    )


# {
# 責務: [ _declarations: source内のclass/function/methodを宣言順に列挙する ]
# 処理: [ 1: 全nodeを走査する, 2: class直下の関数をmethodとして区別する, 3: 行順に並べる ]
# 引数: [ tree: 解析済みAST ]
# 戻り値: [ declarations: (node, 種別) の一覧 ]
# }
def _declarations(tree: ast.AST) -> list[tuple[ast.AST, str]]:
    method_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            method_ids.update(
                id(item)
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            )
    found: list[tuple[ast.AST, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            found.append((node, KIND_CLASS))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.append((node, KIND_METHOD if id(node) in method_ids else KIND_FUNCTION))
    return sorted(found, key=lambda item: (item[0].lineno, item[0].col_offset))


# {
# 責務: [ _missing_items: 宣言commentに不足している必須項目を列挙する ]
# 処理: [ 1: 直前comment blockを取得する, 2: 区切り記号を確認する, 3: 種別ごとの必須keyを確認する ]
# 引数: [ lines: source行, node: class/function/method node, kind: 宣言種別 ]
# 戻り値: [ missing: 不足項目（空なら適用済み） ]
# }
def _missing_items(lines: list[str], node: ast.AST, kind: str) -> tuple[str, ...]:
    block = _comment_block_before(lines, _declaration_start(node))
    missing: list[str] = []
    if "# {" not in block:
        missing.append("# {")
    if "# }" not in block:
        missing.append("# }")
    if "責務:" not in block:
        missing.append("責務:")
    required = ("フィールド:",) if kind == KIND_CLASS else ("処理:", "引数:", "戻り値:")
    missing.extend(key for key in required if key not in block)
    return tuple(missing)


# {
# 責務: [ scan_source: 1 fileのsourceから宣言ごとのcomment適用状況を求める ]
# 処理: [ 1: 構文解析する, 2: 宣言を列挙する, 3: 各宣言の不足項目を求める ]
# 引数: [ path: file path, source: source text ]
# 戻り値: [ result: file解析結果（構文エラー時は判定不能） ]
# }
def scan_source(path: str, source: str) -> FileCoverage:
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        return FileCoverage(path, (), f"SyntaxError: line {exc.lineno}")
    lines = source.splitlines()
    declarations = tuple(
        DeclarationCoverage(
            path=path,
            line=_declaration_start(node),
            name=node.name,
            kind=kind,
            missing=_missing_items(lines, node, kind),
        )
        for node, kind in _declarations(tree)
    )
    return FileCoverage(path, declarations, None)


# {
# 責務: [ scan_file: repository内の1 fileを読み込んで解析する ]
# 処理: [ 1: UTF-8で読む, 2: 読込失敗を判定不能として返す, 3: scan_sourceへ渡す ]
# 引数: [ root: repository root, path: git相対path ]
# 戻り値: [ result: file解析結果 ]
# }
def scan_file(root: Path, path: str) -> FileCoverage:
    try:
        source = (root / path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return FileCoverage(path, (), f"read error: {type(exc).__name__}")
    return scan_source(path, source)


# {
# 責務: [ summarize: file解析結果を全体と配下directoryごとに集計する ]
# 処理: [ 1: 判定不能fileを数える, 2: 宣言を適用・未適用に分ける, 3: 先頭directoryごとに加算する ]
# 引数: [ results: file解析結果一覧 ]
# 戻り値: [ summary: 集計結果 ]
# }
def summarize(results: list[FileCoverage]) -> CoverageSummary:
    by_directory: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    declarations = applied = indeterminate = 0
    for result in results:
        if result.error is not None:
            indeterminate += 1
            continue
        directory = Path(result.path).parts[0] if len(Path(result.path).parts) > 1 else "(root)"
        for item in result.declarations:
            declarations += 1
            by_directory[directory][0] += 1
            if item.applied:
                applied += 1
                by_directory[directory][1] += 1
    return CoverageSummary(
        files=len(results),
        declarations=declarations,
        applied=applied,
        unapplied=declarations - applied,
        indeterminate=indeterminate,
        by_directory={key: (value[0], value[1]) for key, value in sorted(by_directory.items())},
    )


# {
# 責務: [ _format_report: 集計と未適用一覧を表示文字列にする ]
# 処理: [ 1: directory別表を作る, 2: 判定不能fileを列挙する, 3: 指定時に未適用宣言を列挙する, 4: SUMMARY行を末尾に付ける ]
# 引数: [ summary: 集計結果, results: file解析結果一覧, show_list: 未適用一覧の表示指定 ]
# 戻り値: [ text: 表示文字列 ]
# }
def _format_report(summary: CoverageSummary, results: list[FileCoverage], show_list: bool) -> str:
    lines = ["directory: declarations / applied / unapplied"]
    for directory, (total, done) in summary.by_directory.items():
        lines.append(f"  {directory}: {total} / {done} / {total - done}")
    for result in results:
        if result.error is not None:
            lines.append(f"[INDETERMINATE] {result.path}: {result.error}")
    if show_list:
        for result in results:
            for item in result.declarations:
                if not item.applied:
                    lines.append(
                        f"[UNAPPLIED] {item.path}:{item.line} {item.kind} {item.name}"
                        f" missing={','.join(item.missing)}"
                    )
    lines.append(
        f"SUMMARY: files={summary.files} declarations={summary.declarations}"
        f" applied={summary.applied} unapplied={summary.unapplied}"
        f" indeterminate={summary.indeterminate}"
    )
    return "\n".join(lines)


# {
# 責務: [ main: JSON-like comment適用状況を集計し、表示と終了codeを決める ]
# 処理: [ 1: 対象fileを列挙する, 2: 各fileを解析する, 3: 集計して表示する, 4: 強制指定時に未適用・判定不能で失敗させる ]
# 引数: [ argv: command line引数 ]
# 戻り値: [ code: process終了code ]
# }
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JSON-like Comment Outs coverage checker.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument(
        "--path-prefix",
        action="append",
        default=[],
        help="対象を絞るpath接頭辞（複数指定可）。例: src/",
    )
    parser.add_argument("--list", action="store_true", help="未適用宣言を1件ずつ表示する")
    parser.add_argument(
        "--fail-on-unapplied",
        action="store_true",
        help="未適用または判定不能が1件でもあれば終了codeを1にする（full enforcement用）",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    targets = tracked_python_files(root, tuple(args.path_prefix))
    results = [scan_file(root, path) for path in targets]
    summary = summarize(results)
    print(_format_report(summary, results, args.list))
    if args.fail_on_unapplied and (summary.unapplied or summary.indeterminate):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
