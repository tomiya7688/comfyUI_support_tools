"""Generate a lightweight Mermaid class diagram from Python source."""

from __future__ import annotations

import ast
import os
from pathlib import Path


# {
# 責務: [ ClassCollector: ASTからclass名・基底class・メソッド名を収集する ]
# フィールド: [ classes: (class名, 基底class名のlist, メソッド名のlist)のlist ]
# 処理: [ 1: ClassDefを訪問して基底とメソッドを集める, 2: 入れ子のclass定義も訪問する ]
# }
class ClassCollector(ast.NodeVisitor):
    # {
    # 責務: [ __init__: 収集結果を空の状態で用意する ]
    # 処理: [ 1: classesを空のlistにする ]
    # 引数: []
    # 戻り値: []
    # }
    def __init__(self) -> None:
        self.classes: list[tuple[str, list[str], list[str]]] = []

    # {
    # 責務: [ visit_ClassDef: classを収集し入れ子の定義も訪問する ]
    # 処理: [ 1: 基底名を解決する, 2: 関数定義のメソッド名を集める, 3: 結果へ追加する, 4: 中の定義を訪問する ]
    # 引数: [ node: ClassDef node ]
    # 戻り値: []
    # }
    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        bases = [self._name(base) for base in node.bases if self._name(base)]
        methods = [
            item.name
            for item in node.body
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        self.classes.append((node.name, bases, methods))
        self.generic_visit(node)

    # {
    # 責務: [ _name: 基底や属性のAST nodeをdotted nameへ変換する ]
    # 処理: [ 1: Nameならidを返す, 2: Attributeなら属性の鎖を辿って連結する, 3: 変換できなければ空文字を返す ]
    # 引数: [ node: AST node ]
    # 戻り値: [ name: dotted name、無ければ空文字 ]
    # }
    @staticmethod
    def _name(node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            parts: list[str] = []
            current: ast.AST | None = node
            while isinstance(current, ast.Attribute):
                parts.append(current.attr)
                current = current.value
            if isinstance(current, ast.Name):
                parts.append(current.id)
                return ".".join(reversed(parts))
        return ""


# {
#   責務: [should_skip_directory: class diagram生成で仮想環境とcache directoryを除外する]
#   処理: [1: directory名を正規化する, 2: Python環境またはcacheに一致するか返す]
#   引数: [name: directory name]
#   戻り値: [should_skip: traversalから除外する場合true]
# }
def should_skip_directory(name: str) -> bool:
    normalized = name.casefold()
    return (
        normalized == "__pycache__"
        or normalized == "venv"
        or normalized.startswith((".venv", "venv-", "venv.", "venv_"))
    )


# {
#   責務: [is_virtual_environment: directoryがPython仮想環境か判定する]
#   処理: [1: 名前規則を確認する, 2: pyvenv.cfgの存在を確認する]
#   引数: [directory: 確認するdirectory]
#   戻り値: [is_venv: 仮想環境ならtrue]
# }
def is_virtual_environment(directory: Path) -> bool:
    return should_skip_directory(directory.name) or (directory / "pyvenv.cfg").is_file()


# {
#   責務: [iter_python_files: class diagram対象のproject-owned Python fileを列挙する]
#   処理: [1: source treeを走査する, 2: venv/cache directoryをpruneする, 3: Python fileを並べて返す]
#   引数: [root: source treeのroot directory]
#   戻り値: [python_files: source tree内のPython file一覧]
# }
def iter_python_files(root: Path) -> list[Path]:
    if is_virtual_environment(root):
        return []
    python_files: list[Path] = []
    for directory, child_directories, filenames in os.walk(root):
        child_directories[:] = [
            name for name in child_directories if not is_virtual_environment(Path(directory) / name)
        ]
        python_files.extend(
            Path(directory) / filename for filename in filenames if filename.endswith(".py")
        )
    return sorted(python_files)


# {
# 責務: [ render_class_diagram: source rootのclassをMermaid classDiagramの文字列にする ]
# 処理: [ 1: 存在するsource rootのPython fileを走査する, 2: 構文エラーや文字化けfileを飛ばす, 3: classと基底関係を行へ変換する, 4: 重複しない継承関係を加える, 5: 改行終わりの文字列を返す ]
# 引数: [ source_roots: source directoryのlist ]
# 戻り値: [ diagram: Mermaid classDiagram文字列 ]
# 副作用: [ source fileを読む（書き込みは無い） ]
# }
def render_class_diagram(source_roots: list[Path]) -> str:
    lines = ["classDiagram"]
    seen_relations: set[tuple[str, str]] = set()

    for source_root in source_roots:
        if not source_root.exists():
            continue
        for path in iter_python_files(source_root):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            except (SyntaxError, UnicodeDecodeError):
                continue

            collector = ClassCollector()
            collector.visit(tree)
            for class_name, bases, methods in collector.classes:
                lines.append(f"    class {class_name} {{")
                for method in methods:
                    lines.append(f"        +{method}()")
                lines.append("    }")
                for base in bases:
                    relation = (base, class_name)
                    if relation not in seen_relations:
                        seen_relations.add(relation)
                        lines.append(f"    {base} <|-- {class_name}")

    return "\n".join(lines) + "\n"
