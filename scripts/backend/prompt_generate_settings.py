"""Prompt Generateの処理設定をTkinter非依存のFeatureSettingsとして扱う。"""

from __future__ import annotations

from collections.abc import Mapping

from src.comfyui_support_tools.shared.contracts.feature_settings import FeatureSettings

FEATURE_ID = "generation.prompt_generate"
PRESET_KEYS = (
    "wildcard_root",
    "output_dir",
    "api_url",
    "prompt",
    "negative",
    "width",
    "height",
    "steps",
    "sampler",
    "checkpoint",
    "vae_name",
    "comfy_flow",
)


# {
#   責務: [settings_from_preset: 保存済みpresetの平坦なkeyから次のFeatureSettingsを作る]
#   処理: [各設定keyを保存値で置き換え, 欠けたkeyは現在値を残す]
#   引数: [preset_values: presetから読み込んだ平坦なmapping, current: 現在のFeatureSettings値mapping]
#   戻り値: [FeatureSettings: 読込後の設定値]
# }
def settings_from_preset(
    preset_values: Mapping[str, object], current: Mapping[str, object]
) -> FeatureSettings:
    values = {
        key: preset_values[key] if key in preset_values else current[key] for key in PRESET_KEYS
    }
    return FeatureSettings(FEATURE_ID, values)


# {
#   責務: [preset_values_from_settings: FeatureSettingsを平坦なpreset保存mappingへ変換する]
#   処理: [PRESET_KEYSの順に設定値を取り出し, 通常のdictとして返す]
#   引数: [settings: 保存対象のFeatureSettings]
#   戻り値: [dict: 既存と同じ平坦なkeyのpreset保存値]
# }
def preset_values_from_settings(settings: FeatureSettings) -> dict[str, object]:
    return {key: settings.values[key] for key in PRESET_KEYS}
