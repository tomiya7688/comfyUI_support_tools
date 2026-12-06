from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.tag_deleter_settings import TagDeleterSettings


# {
#   責務: [TagDeleterSettingsTests: タグ削除設定のプリセットキー互換を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class TagDeleterSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_keys_are_unchanged: 保存キーが従来のsave_presetと同じことを検証する]
    #   処理: [to_presetの結果を従来のdictと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_keys_are_unchanged(self):
        settings = TagDeleterSettings(delete_tag_path="d", prompt_target_path="p")
        self.assertEqual(settings.to_preset(), {"delete_tag_path": "d", "prompt_target_path": "p"})

    # {
    #   責務: [test_empty_preset_keeps_current: 空のプリセットで現在値が残ることを検証する]
    #   処理: [from_presetに空dictを渡し、currentと同じ値になるか比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_preset_keeps_current(self):
        current = TagDeleterSettings(delete_tag_path="d", prompt_target_path="p")
        self.assertEqual(TagDeleterSettings.from_preset({}, current), current)
