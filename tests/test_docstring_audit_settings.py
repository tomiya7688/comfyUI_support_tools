from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.docstring_audit_settings import DocstringAuditSettings


# {
#   責務: [DocstringAuditSettingsTests: docstring検査タブの設定値の既定値を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class DocstringAuditSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_defaults_are_empty_target_and_recursive: 既定値が空の対象とサブフォルダ検査ありであることを検証する]
    #   処理: [引数なしで作った設定値を既定値と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_defaults_are_empty_target_and_recursive(self):
        settings = DocstringAuditSettings()
        self.assertEqual(settings.target, "")
        self.assertEqual(settings.output, "")
        self.assertTrue(settings.recursive)
