from __future__ import annotations

import argparse
import ast
import json
from dataclasses import asdict, dataclass
from pathlib import Path


# {
# 責務: [ SymbolInfo: 宣言名・種別・行番号を保持する ]
# フィールド: [ name: 宣言名, kind: function または class, line: 宣言行 ]
# }
@dataclass(frozen=True)
class SymbolInfo:
    name: str
    kind: str
    line: int


# {
# 責務: [ FileInfo: 1 fileのimportと宣言一覧を保持する ]
# フィールド: [ path: repository相対path, imports: import先一覧, symbols: SymbolInfo一覧 ]
# }
@dataclass(frozen=True)
class FileInfo:
    path: str
    imports: list[str]
    symbols: list[SymbolInfo]


# {
# 責務: [ collect_imports: ASTのimport先を重複なしの昇順で返す ]
# 処理: [ 1: ast.walkでImportとImportFromを集める, 2: 相対import段数を付けて集合化する, 3: 昇順で返す ]
# 引数: [ tree: 解析済みAST ]
# 戻り値: [ imports: import先名のlist ]
# }
def collect_imports(tree: ast.AST) -> list[str]:
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            imports.add(("." * node.level) + module)
    return sorted(imports)


# {
# 責務: [ collect_symbols: ASTのfunctionとclass宣言を行順に返す ]
# 処理: [ 1: ast.walkで宣言を走査する, 2: SymbolInfoを作る, 3: 行と名前で並べて返す ]
# 引数: [ tree: 解析済みAST ]
# 戻り値: [ symbols: SymbolInfoのlist ]
# }
def collect_symbols(tree: ast.AST) -> list[SymbolInfo]:
    symbols: list[SymbolInfo] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(SymbolInfo(node.name, "function", node.lineno))
        elif isinstance(node, ast.ClassDef):
            symbols.append(SymbolInfo(node.name, "class", node.lineno))
    return sorted(symbols, key=lambda item: (item.line, item.name))


# {
# 責務: [ inspect_file: 1 Python fileを解析してFileInfoを作る ]
# 処理: [ 1: UTF-8で読む, 2: ASTを作る, 3: importと宣言を集める, 4: root基準の相対pathで返す ]
# 引数: [ path: 対象file, root: repository root ]
# 戻り値: [ info: FileInfo、読めない・構文エラーならNone ]
# エラー: [ OSError・UnicodeDecodeError・SyntaxError: Noneを返し例外を外へ出さない ]
# }
def inspect_file(path: Path, root: Path) -> FileInfo | None:
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return None
    return FileInfo(
        path=path.relative_to(root).as_posix(),
        imports=collect_imports(tree),
        symbols=collect_symbols(tree),
    )


# {
# 責務: [ build_repo_map: repositoryのPython fileから地図データを作る ]
# 処理: [ 1: *.pyを昇順に走査する, 2: 除外directoryを飛ばす, 3: inspect_fileの結果を集める, 4: versionとfile数と一覧を返す ]
# 引数: [ root: repository root ]
# 戻り値: [ data: repo map辞書 ]
# }
def build_repo_map(root: Path) -> dict[str, object]:
    files: list[FileInfo] = []
    for path in sorted(root.rglob("*.py")):
        if any(part in {".git", ".venv", "venv", "__pycache__"} for part in path.parts):
            continue
        info = inspect_file(path, root)
        if info is not None:
            files.append(info)
    return {
        "version": 1,
        "file_count": len(files),
        "files": [
            {
                **asdict(info),
                "symbols": [asdict(symbol) for symbol in info.symbols],
            }
            for info in files
        ],
    }


# {
# 責務: [ write_repo_map: repo map辞書をJSON fileへ保存する ]
# 処理: [ 1: 出力先の親directoryを作る, 2: JSONを整形して書く ]
# 引数: [ data: 保存する辞書, output: 出力file path ]
# 戻り値: []
# 副作用: [ 出力fileを作成・上書きする, 親directoryを作成する ]
# }
def write_repo_map(data: dict[str, object], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# {
# 責務: [ main: repo map生成CLIを実行する ]
# 処理: [ 1: 引数を解析する, 2: repo mapを構築する, 3: stdoutへ出すかfileへ保存する, 4: 成功codeを返す ]
# 引数: [ --root: 対象root（既定は.）, --output: 保存先（既定は.codex/repo_map.json）, --stdout: JSONを標準出力へ出す ]
# 戻り値: [ code: 0 ]
# 副作用: [ --stdout指定時以外は出力fileを書く, 標準出力へ結果を表示する ]
# }
def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a compact Python repository map.")
    parser.add_argument("--root", default=".")
    parser.add_argument("--output", default=".codex/repo_map.json")
    parser.add_argument("--stdout", action="store_true")
    args = parser.parse_args()

    data = build_repo_map(Path(args.root).resolve())
    if args.stdout:
        print(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    else:
        write_repo_map(data, Path(args.output))
        print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
