"""Record CPython _overlapped provenance and its Python license."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools.build import native_artifact_inventory


# {
# 責務: [ OverlappedRuntimeInventoryTests: CPython の _overlapped 拡張のライセンス紐付けを検証する ]
# フィールド: [ ]
# }
class OverlappedRuntimeInventoryTests(unittest.TestCase):
    # {
    # 責務: [ _collect: 指定の Python の版で台帳を収集する ]
    # 処理: [ 1: 台帳収集の入力を組み立てる, 2: 収集を実行して台帳を返す ]
    # 引数: [ python_version: Python の版 ]
    # 戻り値: [ inventory: 収集した台帳 ]
    # }
    def _collect(self, python_version: str):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        root = Path(temporary_directory.name)
        python_root = root / "python"
        source = python_root / "DLLs" / "_overlapped.pyd"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"overlapped")
        distribution = root / "dist"
        artifact = distribution / "_overlapped.pyd"
        artifact.parent.mkdir(parents=True)
        artifact.write_bytes(b"overlapped")
        toc = root / "COLLECT-00.toc"
        toc.write_text(repr(([("_overlapped.pyd", str(source), "BINARY")],)), encoding="utf-8")
        python_component = {
            "name": "Python",
            "version": python_version,
            "license_files": ["licenses/Python/LICENSE.txt"],
        }
        with patch.object(native_artifact_inventory, "_package_owners", return_value={}):
            return native_artifact_inventory.collect_native_artifact_inventory(
                distribution, toc, [python_component], root / "site-packages", python_root, None
            )[0]

    # {
    # 責務: [ test_links_pinned_extension_to_python_license_and_sources: 固定版の拡張が Python のライセンスと出典に紐付くことを確認する ]
    # 処理: [ 1: 固定版の台帳を収集する, 2: ライセンスと出典への紐付けを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_links_pinned_extension_to_python_license_and_sources(self):
        artifact = self._collect("3.10.11")
        self.assertEqual(artifact["origin_type"], "python-runtime-extension")
        self.assertEqual(artifact["origin_component"], "Python _overlapped")
        self.assertEqual(artifact["origin_version"], "3.10.11")
        self.assertEqual(artifact["license_files"], ["licenses/Python/LICENSE.txt"])
        self.assertEqual(artifact["audit_status"], "origin-and-license-document-linked")
        self.assertIn(
            "https://github.com/python/cpython/blob/v3.10.11/Modules/overlapped.c",
            artifact["source_reference_urls"],
        )

    # {
    # 責務: [ test_links_cpython_31118_extension_to_python_license_and_sources: CPython 3.11.8 の拡張が Python のライセンスと出典に紐付くことを確認する ]
    # 処理: [ 1: 3.11.8 の台帳を収集する, 2: ライセンスと出典への紐付けを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_links_cpython_31118_extension_to_python_license_and_sources(self):
        artifact = self._collect("3.11.18")
        self.assertEqual(artifact["origin_component"], "Python _overlapped")
        self.assertEqual(artifact["origin_version"], "3.11.18")
        self.assertEqual(
            artifact["source_reference_urls"],
            [
                "https://github.com/python/cpython/blob/v3.11.18/Modules/overlapped.c",
                "https://github.com/python/cpython/blob/v3.11.18/PCbuild/_overlapped.vcxproj",
                "https://github.com/python/cpython/blob/v3.11.18/Doc/license.rst",
            ],
        )

    # {
    # 責務: [ test_does_not_apply_pinned_evidence_to_another_runtime_version: 固定の根拠が別の Python の版に適用されないことを確認する ]
    # 処理: [ 1: 別の版の台帳を収集する, 2: 固定の根拠が使われないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_does_not_apply_pinned_evidence_to_another_runtime_version(self):
        artifact = self._collect("3.11.0")
        self.assertEqual(artifact["origin_type"], "python-runtime")
        self.assertEqual(
            artifact["audit_status"], "runtime-origin-found-license-scope-review-required"
        )
        self.assertNotIn("source_reference_urls", artifact)


if __name__ == "__main__":
    unittest.main()
