from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.ollama_prompt_settings import OllamaPromptSettings


# {
#   責務: [OllamaPromptSettingsTests: Ollama校正タブの設定契約を検証する]
#   フィールド: [なし: 各testで値を作る]
# }
class OllamaPromptSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_preset_keys_are_unchanged: 保存キーが従来のsave_presetと同じことを検証する]
    #   処理: [to_presetの結果キーを従来の3キーと比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_preset_keys_are_unchanged(self):
        settings = OllamaPromptSettings(api_url="u", model="m", source="s")
        self.assertEqual(settings.to_preset(), {"api_url": "u", "model": "m", "source": "s"})

    # {
    #   責務: [test_empty_preset_keeps_current_values: 空のプリセットでは現在値が残ることを検証する]
    #   処理: [空dictからfrom_presetし、api_urlとmodelは現在値、sourceは従来どおり空文字になることを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_empty_preset_keeps_current_values(self):
        current = OllamaPromptSettings(api_url="http://x", model="m1", source="old")
        restored = OllamaPromptSettings.from_preset({}, current)
        self.assertEqual(restored.api_url, "http://x")
        self.assertEqual(restored.model, "m1")
        self.assertEqual(restored.source, "")

    # {
    #   責務: [test_round_trip_restores_all_fields: 保存した値を読み戻すと同じ値になることを検証する]
    #   処理: [to_presetの結果をfrom_presetへ渡し、全フィールドが一致することを比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_round_trip_restores_all_fields(self):
        original = OllamaPromptSettings(api_url="a", model="b", source="c")
        restored = OllamaPromptSettings.from_preset(original.to_preset(), OllamaPromptSettings())
        self.assertEqual(restored, original)
