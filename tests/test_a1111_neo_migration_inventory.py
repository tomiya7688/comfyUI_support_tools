"""Tests that the A1111-to-Neo migration inventory covers every A1111 endpoint used in code."""

import re
import unittest
from pathlib import Path

from scripts.backend.a1111_backend_catalog import A1111BackendCatalog

_REPO_ROOT = Path(__file__).resolve().parents[1]
_JA_DOC = _REPO_ROOT / "doc" / "a1111_neo_migration.md"
_EN_DOC = _REPO_ROOT / "doc" / "en" / "a1111_neo_migration.md"
_SOURCE_PATHS = (
    *sorted((_REPO_ROOT / "scripts" / "backend").glob("*.py")),
    _REPO_ROOT
    / "src"
    / "comfyui_support_tools"
    / "applications"
    / "sequence"
    / "data"
    / "processing"
    / "a1111_generate_command.py",
)
_ENDPOINT_PATTERN = re.compile(r"/sdapi/v1/([a-z0-9-]+)")


# {
#   責務: [collect_code_endpoints: ソースに現れるA1111 endpoint名を集める]
#   処理: [1: 対象ソースを読む, 2: /sdapi/v1/<name> の<name>を集合へ入れる]
#   引数: []
#   戻り値: [set[str]: ソース中のA1111 endpoint名]
# }
def _collect_code_endpoints() -> set[str]:
    names: set[str] = set()
    for path in _SOURCE_PATHS:
        names.update(_ENDPOINT_PATTERN.findall(path.read_text(encoding="utf-8")))
    return names


# {
#   責務: [catalog_endpoint_names: A1111 catalogが候補取得に使うendpoint名を返す]
#   処理: [A1111BackendCatalog._ENDPOINTS の名前部分を取り出す]
#   引数: []
#   戻り値: [set[str]: 候補取得のendpoint名]
# }
def _catalog_endpoint_names() -> set[str]:
    return {endpoint for _key, endpoint, _fields in A1111BackendCatalog._ENDPOINTS}


# {
#   責務: [A1111MigrationInventoryTests: 移行文書のA1111 endpoint一覧がコードと一致することを検証する]
#   フィールド: []
#   処理: [コードのendpointを集め、日英の移行文書に載っているかを確認する]
# }
class A1111MigrationInventoryTests(unittest.TestCase):
    # {
    #   責務: [test_code_endpoints_are_documented: コードのA1111 endpointが日英の文書に全て載ることを検証する]
    #   処理: [1: ソースと候補catalogのendpoint名を集める, 2: 日英の文書それぞれに /sdapi/v1/<name> が含まれるか確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_code_endpoints_are_documented(self):
        expected = _collect_code_endpoints() | _catalog_endpoint_names()
        self.assertGreater(len(expected), 5)
        for doc_path in (_JA_DOC, _EN_DOC):
            text = doc_path.read_text(encoding="utf-8")
            for name in sorted(expected):
                with self.subTest(doc=doc_path.name, endpoint=name):
                    self.assertIn(f"/sdapi/v1/{name}", text)

    # {
    #   責務: [test_docs_list_same_endpoints: 日英の文書が同じendpoint集合を載せることを検証する]
    #   処理: [1: 日英それぞれの文書からendpoint名を抽出する, 2: 集合が一致することを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_docs_list_same_endpoints(self):
        ja = set(_ENDPOINT_PATTERN.findall(_JA_DOC.read_text(encoding="utf-8")))
        en = set(_ENDPOINT_PATTERN.findall(_EN_DOC.read_text(encoding="utf-8")))
        self.assertEqual(ja, en)


if __name__ == "__main__":
    unittest.main()
