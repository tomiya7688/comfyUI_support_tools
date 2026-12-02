from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
# スター import の対象。名前が `_` で始まる定義は `import *` で取り込まれない。
STAR_SOURCES = ("context", "services")


# {
#   責務: [_private_top_level_names: モジュール直下で定義された `_` 始まりの名前を集める]
#   処理: [1: ASTを解析する, 2: 関数・クラス・代入の名前から `_` 始まりのものを返す]
#   引数: [path: 解析するPythonファイル]
#   戻り値: [set[str]: `_` で始まるモジュール直下の名前]
# }
def _private_top_level_names(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return {name for name in names if name.startswith("_") and not name.startswith("__")}


# {
#   責務: [_locally_bound_names: ファイル内で定義または明示importされた名前を集める]
#   処理: [1: 関数・クラス・代入・importの束縛名を集める, 2: 集合で返す]
#   引数: [tree: 解析済みのAST]
#   戻り値: [set[str]: ファイル内で束縛されている名前]
# }
def _locally_bound_names(tree: ast.AST) -> set[str]:
    bound: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound.add(node.id)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            bound.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
    return bound


# {
#   責務: [StarImportPrivateNamesTest: スター import で取り込まれない `_` 始まりの名前の明示importを検査する]
#   フィールド: [なし]
#   処理: [scripts配下を解析し、未importの名前があれば失敗させる]
# }
class StarImportPrivateNamesTest(unittest.TestCase):
    # {
    #   責務: [test_private_names_from_star_imports_are_imported_explicitly: スター import 元の `_` 始まりの名前が明示importされているか検査する]
    #   処理: [1: context と services の `_` 始まりの名前を集める, 2: scripts配下で未束縛のまま使われている名前を探す, 3: 見つかれば一覧で失敗する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 問題があればAssertionError]
    #   補足: [`from x import *` は `_` 始まりの名前を取り込まない。使う側で明示importしないと、実行時に NameError になる]
    # }
    def test_private_names_from_star_imports_are_imported_explicitly(self):
        private_names: set[str] = set()
        for source in STAR_SOURCES:
            private_names |= _private_top_level_names(SCRIPTS / f"{source}.py")
        problems: list[str] = []
        for path in sorted(SCRIPTS.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            if not any(
                isinstance(node, ast.ImportFrom)
                and node.module in STAR_SOURCES
                and any(alias.name == "*" for alias in node.names)
                for node in ast.walk(tree)
            ):
                continue
            bound = _locally_bound_names(tree)
            used = {
                node.id
                for node in ast.walk(tree)
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
            }
            for name in sorted((used & private_names) - bound):
                problems.append(f"{path.relative_to(ROOT)}: {name}")
        self.assertEqual(problems, [], "明示importされていない `_` 始まりの名前があります")


if __name__ == "__main__":
    unittest.main()
