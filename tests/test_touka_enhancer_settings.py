from __future__ import annotations

import unittest

from comfyui_support_tools.shared.contracts.touka_enhancer_settings import ToukaEnhancerSettings

# 従来のscripts/tabs/touka_enhancer.pyが保存していたキー順（_preset_values / save_settingsの辞書順）
ORIGINAL_PRESET_KEYS = [
    "mode",
    "profile",
    "object_preset",
    "surface_preset",
    "cpu_cores",
    "preview_seconds",
    "preview_start_seconds",
    "roi",
    "input_path",
    "output_path",
    "reference_path",
    "surface_reference_path",
    "evaluation_path",
    "dataset_preset_name",
    "denoise_references",
]

# 従来のTk変数の初期値（StringVar()は空文字、BooleanVar(value=False)はFalse）
ORIGINAL_TK_DEFAULTS = {
    "mode": "image",
    "profile": "balanced",
    "object_preset": "汎用",
    "surface_preset": "自動推定",
    "cpu_cores": "",
    "preview_seconds": "5",
    "preview_start_seconds": "0",
    "roi": "",
    "input_path": "",
    "output_path": "",
    "reference_path": "",
    "surface_reference_path": "",
    "evaluation_path": "",
    "dataset_preset_name": "",
    "denoise_references": False,
}


# {
#   責務: [ToukaEnhancerSettingsTests: 東華エンハンサー設定のキー互換・既定値・復元規則を検証する]
#   フィールド: [なし: 各testで入力を作る]
# }
class ToukaEnhancerSettingsTests(unittest.TestCase):
    # {
    #   責務: [test_to_preset_keeps_original_keys_and_order: 保存キーと順序が従来と一致することを検証する]
    #   処理: [既定値の設定をto_presetへ通し、キー列を従来の列と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_keeps_original_keys_and_order(self):
        self.assertEqual(list(ToukaEnhancerSettings().to_preset()), ORIGINAL_PRESET_KEYS)

    # {
    #   責務: [test_defaults_match_original_tk_defaults: 既定値が従来のTk変数の初期値と一致することを検証する]
    #   処理: [既定値の設定をto_presetへ通し、従来の初期値の辞書と比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_defaults_match_original_tk_defaults(self):
        self.assertEqual(ToukaEnhancerSettings().to_preset(), ORIGINAL_TK_DEFAULTS)

    # {
    #   責務: [test_to_preset_keeps_value_types: 保存値の型が従来のTk変数のget()と一致することを検証する]
    #   処理: [denoise_referencesだけがboolで、他は文字列であることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_to_preset_keeps_value_types(self):
        preset = ToukaEnhancerSettings().to_preset()
        self.assertIs(type(preset["denoise_references"]), bool)
        for key in ORIGINAL_PRESET_KEYS:
            if key != "denoise_references":
                self.assertIs(type(preset[key]), str, key)

    # {
    #   責務: [test_from_preset_empty_keeps_current: 空のプリセットでは現在値がすべて残ることを検証する]
    #   処理: [空dictとカスタム現在値からfrom_presetし、現在値と一致することを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_empty_keeps_current(self):
        current = ToukaEnhancerSettings(mode="video", roi="1,2,3", denoise_references=True)
        self.assertEqual(ToukaEnhancerSettings.from_preset({}, current), current)

    # {
    #   責務: [test_from_preset_ignores_non_str_bool: 文字列と真偽値以外の値は無視して現在値を残すことを検証する]
    #   処理: [数値・None・リストを含むプリセットを復元し、該当キーが現在値のままであることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_ignores_non_str_bool(self):
        current = ToukaEnhancerSettings(cpu_cores="4", denoise_references=True)
        restored = ToukaEnhancerSettings.from_preset(
            {"cpu_cores": 8, "denoise_references": None, "profile": ["x"]}, current
        )
        self.assertEqual(restored.cpu_cores, "4")
        self.assertTrue(restored.denoise_references)
        self.assertEqual(restored.profile, current.profile)

    # {
    #   責務: [test_from_preset_applies_str_and_bool: 文字列と真偽値の値が復元されることを検証する]
    #   処理: [保存済みdictを復元し、各キーの値が反映されることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_from_preset_applies_str_and_bool(self):
        restored = ToukaEnhancerSettings.from_preset(
            {"mode": "video", "input_path": "C:/in", "denoise_references": True},
            ToukaEnhancerSettings(),
        )
        self.assertEqual(restored.mode, "video")
        self.assertEqual(restored.input_path, "C:/in")
        self.assertIs(restored.denoise_references, True)
        self.assertEqual(restored.profile, "balanced")

    # {
    #   責務: [test_round_trip_is_stable: 保存したプリセットを復元すると同じ設定になることを検証する]
    #   処理: [任意の設定をto_presetし、from_presetで復元して比較する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_round_trip_is_stable(self):
        original = ToukaEnhancerSettings(
            mode="video",
            profile="fast",
            cpu_cores="6",
            roi="0,0,10,10",
            denoise_references=True,
        )
        restored = ToukaEnhancerSettings.from_preset(original.to_preset(), ToukaEnhancerSettings())
        self.assertEqual(restored, original)

    # {
    #   責務: [test_dataclass_is_frozen: 設定値が生成後に書き換えられないことを検証する]
    #   処理: [フィールドへ代入を試み、FrozenInstanceErrorが出ることを確認する]
    #   引数: [self: テストcase]
    #   戻り値: []
    # }
    def test_dataclass_is_frozen(self):
        from dataclasses import FrozenInstanceError

        with self.assertRaises(FrozenInstanceError):
            ToukaEnhancerSettings().mode = "video"


if __name__ == "__main__":
    unittest.main()
