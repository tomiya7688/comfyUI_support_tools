"""Prompt Generateの処理設定snapshotと平坦なpreset互換を検証する。"""

from __future__ import annotations

import unittest

from scripts.backend.prompt_generate_settings import (
    FEATURE_ID,
    PRESET_KEYS,
    preset_values_from_settings,
    settings_from_preset,
)
from src.comfyui_support_tools.shared.contracts.feature_settings import FeatureSettings


# {
#   責務: [PromptGenerateSettingsTests: Prompt Generate設定の保存互換と読込規則を検証する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
#   処理: [FeatureSettingsのfeature ID, 平坦なpreset key, 欠損keyの現在値維持を確認する]
# }
class PromptGenerateSettingsTests(unittest.TestCase):
    # {
    #   責務: [_current_values: テスト用の現在設定mappingを作る]
    #   処理: [全preset keyに対応する既定値を持つdictを返す]
    #   引数: [self: unittest test case]
    #   戻り値: [dict: 現在設定値]
    # }
    def _current_values(self):
        return {
            "wildcard_root": "/current/wild",
            "output_dir": "/current/out",
            "api_url": "http://current",
            "prompt": "current prompt",
            "negative": "current negative",
            "width": 512,
            "height": 768,
            "steps": 20,
            "sampler": "Euler",
            "checkpoint": "current.safetensors",
            "vae_name": "",
            "comfy_flow": "",
        }

    # {
    #   責務: [test_feature_id_is_stable: 生成Prompt設定の安定したfeature IDを検証する]
    #   処理: [FEATURE_IDが既存のsettings_idと同じ文字列であることを確認する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_feature_id_is_stable(self):
        self.assertEqual(FEATURE_ID, "generation.prompt_generate")

    # {
    #   責務: [test_preset_values_keep_flat_legacy_keys: 保存値が既存の平坦なkeyのままであることを検証する]
    #   処理: [FeatureSettingsからpreset保存値へ変換し, keyが既存順序と一致することを確認する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_preset_values_keep_flat_legacy_keys(self):
        settings = FeatureSettings(FEATURE_ID, self._current_values())
        saved = preset_values_from_settings(settings)
        self.assertEqual(tuple(saved), PRESET_KEYS)
        self.assertEqual(saved["width"], 512)
        self.assertNotIn("feature_id", saved)
        self.assertNotIn("values", saved)

    # {
    #   責務: [test_from_preset_replaces_saved_keys: 保存済みkeyが現在値より優先されることを検証する]
    #   処理: [全keyを持つpresetを読み込み, 各値が保存値へ置き換わることを確認する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_from_preset_replaces_saved_keys(self):
        saved = {key: f"saved-{key}" for key in PRESET_KEYS}
        saved.update({"width": 1024, "height": 1024, "steps": 30})
        loaded = settings_from_preset(saved, self._current_values())
        self.assertEqual(loaded.feature_id, FEATURE_ID)
        self.assertEqual(loaded.values["width"], 1024)
        self.assertEqual(loaded.values["prompt"], "saved-prompt")
        self.assertEqual(loaded.values["comfy_flow"], "saved-comfy_flow")

    # {
    #   責務: [test_missing_keys_keep_current_values: 欠損keyが現在値を維持することを検証する]
    #   処理: [一部keyだけのpresetを読み込み, 欠けたprompt, negative, width等が現在値のまま残ることを確認する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_missing_keys_keep_current_values(self):
        current = self._current_values()
        loaded = settings_from_preset({"sampler": "DPM++ 2M"}, current)
        self.assertEqual(loaded.values["sampler"], "DPM++ 2M")
        self.assertEqual(loaded.values["prompt"], current["prompt"])
        self.assertEqual(loaded.values["negative"], current["negative"])
        self.assertEqual(loaded.values["width"], current["width"])
        self.assertEqual(loaded.values["comfy_flow"], current["comfy_flow"])

    # {
    #   責務: [test_loaded_settings_are_snapshot: 読込後の設定値が元のmappingから独立していることを検証する]
    #   処理: [読込元のpresetと現在値を書き換えた後もFeatureSettingsの値が変わらないことを確認する]
    #   引数: [self: unittest test case]
    #   戻り値: []
    # }
    def test_loaded_settings_are_snapshot(self):
        saved = {"prompt": "before"}
        current = self._current_values()
        loaded = settings_from_preset(saved, current)
        saved["prompt"] = "after"
        current["prompt"] = "changed"
        self.assertEqual(loaded.values["prompt"], "before")
        with self.assertRaises(TypeError):
            loaded.values["prompt"] = "direct"


if __name__ == "__main__":
    unittest.main()
