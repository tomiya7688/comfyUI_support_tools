from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.check_braces_settings import CheckBracesSettings
from comfyui_support_tools.shared.contracts.duplicate_line_delete_settings import (
    DuplicateLineDeleteSettings,
)
from comfyui_support_tools.shared.contracts.static_spec_settings import StaticSpecSettings
from comfyui_support_tools.shared.contracts.tag_splitter_settings import TagSplitterSettings
from comfyui_support_tools.shared.contracts.text_merger_settings import TextMergerSettings


# {
#   責務: [TabSettingsContractTests: タブ設定のプリセットキー互換と既定値補完を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class TabSettingsContractTests(unittest.TestCase):
    # {
    #   責務: [test_static_spec_keys_are_unchanged: 静的仕様書タブの保存キーが従来と同じことを検証する]
    #   処理: [to_presetの結果を従来のsave_presetのdictと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_static_spec_keys_are_unchanged(self):
        settings = StaticSpecSettings(target="t", output="o", recursive=False)
        self.assertEqual(settings.to_preset(), {"target": "t", "output": "o", "recursive": False})

    # {
    #   責務: [test_text_merger_keys_are_unchanged: タグ結合タブの保存キーが従来と同じことを検証する]
    #   処理: [to_presetの結果を従来のsave_presetのdictと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_text_merger_keys_are_unchanged(self):
        settings = TextMergerSettings(folder="f", output="o", deduplicate=False)
        self.assertEqual(settings.to_preset(), {"folder": "f", "output": "o", "deduplicate": False})

    # {
    #   責務: [test_tag_splitter_keys_are_unchanged: タグ分割タブの保存キーが従来と同じことを検証する]
    #   処理: [to_presetの結果を従来のsave_presetのdictと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_tag_splitter_keys_are_unchanged(self):
        settings = TagSplitterSettings(input_dir="i", output_dir="o", recursive=True)
        self.assertEqual(
            settings.to_preset(), {"input_dir": "i", "output_dir": "o", "recursive": True}
        )

    # {
    #   責務: [test_missing_keys_fall_back_to_current: 欠けたキーが現在値で補われることを検証する]
    #   処理: [空のプリセットから復元し、現在値が残ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_missing_keys_fall_back_to_current(self):
        current = StaticSpecSettings(target="cur", output="out", recursive=False)
        restored = StaticSpecSettings.from_preset({}, current)
        self.assertEqual(restored, current)

    # {
    #   責務: [test_text_merger_deduplicate_defaults_true: 旧実装どおりdeduplicateの欠損時にTrueを使うことを検証する]
    #   処理: [deduplicateを含まないプリセットから復元し、Trueになることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_text_merger_deduplicate_defaults_true(self):
        current = TextMergerSettings(folder="f", output="o", deduplicate=False)
        self.assertTrue(TextMergerSettings.from_preset({}, current).deduplicate)

    # {
    #   責務: [test_single_key_settings_roundtrip: 1項目の設定が保存と復元で変わらないことを検証する]
    #   処理: [to_presetしてfrom_presetに渡し、同じ値になることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_single_key_settings_roundtrip(self):
        for settings in (DuplicateLineDeleteSettings("a.txt"), CheckBracesSettings("dir")):
            restored = type(settings).from_preset(settings.to_preset(), type(settings)())
            self.assertEqual(restored, settings)


if __name__ == "__main__":
    unittest.main()
