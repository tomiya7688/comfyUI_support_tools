from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.tag_replacer_settings import TagReplacerSettings


# {
#   責務: [TagReplacerSettingsTests: タグ置換タブ設定のプリセットキー互換と既定値補完を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class TagReplacerSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_to_preset_keeps_original_keys: 保存キーが従来のプリセットと同じであることを検証する]
    #   処理: [既定値の設定をto_presetへ通し、キー集合を比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_keeps_original_keys(self):
        self.assertEqual(
            set(TagReplacerSettings().to_preset()),
            {"input_dir", "output_dir", "recursive", "overwrite", "rules"},
        )

    # {
    #   責務: [test_from_preset_empty_keeps_current: 空のプリセットでは規則以外の現在値が残ることを検証する]
    #   処理: [現在値を持つ設定と空dictからfrom_presetし、規則以外の項目が現在値と一致することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_empty_keeps_current(self):
        current = TagReplacerSettings(
            input_dir="in",
            output_dir="out",
            recursive=False,
            overwrite=True,
            rules=({"source": "a", "mode": "direct", "replacement": "b"},),
        )
        restored = TagReplacerSettings.from_preset({}, current)
        self.assertEqual(
            (restored.input_dir, restored.output_dir, restored.recursive, restored.overwrite),
            ("in", "out", False, True),
        )

    # {
    #   責務: [test_from_preset_missing_rules_is_empty: 規則キーがない場合は空の列になることを検証する]
    #   処理: [規則を持つ現在値に対し、規則キーのないプリセットを読み込んで空の列になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_missing_rules_is_empty(self):
        current = TagReplacerSettings(
            rules=({"source": "a", "mode": "direct", "replacement": "b"},)
        )
        self.assertEqual(TagReplacerSettings.from_preset({"input_dir": "x"}, current).rules, ())

    # {
    #   責務: [test_rules_round_trip_as_list: 規則が保存時にdictの列へ戻ることを検証する]
    #   処理: [規則を持つ設定をto_presetし、list形式のdictとして出力されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_rules_round_trip_as_list(self):
        rule = {"source": "a", "mode": "direct", "replacement": "b"}
        self.assertEqual(TagReplacerSettings(rules=(rule,)).to_preset()["rules"], [rule])


if __name__ == "__main__":
    unittest.main()
