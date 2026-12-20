"""確定済み生成パラメータとRun Manifestのsettingsを相互変換する共有アダプタ。"""

from collections.abc import Mapping
from typing import Any

from src.comfyui_support_tools.shared.resolved_parameter_set import ResolvedParameterSet

_SETTINGS_KEY = "resolved_parameters"


# {
#   責務: [_sorted_mapping: 直下のキーを名前順に並べ替えた新しいdictを作る]
#   処理: [1: mappingのキーを文字列順に並べる / 2: 並べ替えた新しいdictを返す]
#   引数: [data: 並べ替え対象のmapping（値は変更しない）]
#   戻り値: [dict: キーが名前順のdict]
# }
def _sorted_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    return {key: data[key] for key in sorted(data.keys())}


# {
#   責務: [to_manifest_settings: 確定パラメータ集合をRun Manifestのsettings dictへ変換する]
#   処理: [
#     1: 引数がResolvedParameterSetか検証する
#     2: to_dictで直列化し、各エントリと全体のキーを名前順に並べる
#     3: resolved_parametersキーの下に入れたdictを新しく返す（入力は変更しない）
#   ]
#   引数: [parameters: 変換元の確定パラメータ集合]
#   戻り値: [dict: {"resolved_parameters": 名前順のJSON互換mapping} の形のsettings]
#   エラー: [ValueError: parametersがResolvedParameterSetではない場合]
# }
def to_manifest_settings(parameters: ResolvedParameterSet) -> dict:
    if not isinstance(parameters, ResolvedParameterSet):
        raise ValueError("parametersはResolvedParameterSetである必要があります")
    serialized = parameters.to_dict()
    ordered = {name: _sorted_mapping(entry) for name, entry in serialized.items()}
    return {_SETTINGS_KEY: _sorted_mapping(ordered)}


# {
#   責務: [from_manifest_settings: Run Manifestのsettingsから確定パラメータ集合を復元する]
#   処理: [
#     1: settingsがmappingで、resolved_parametersキーを持つか検証する
#     2: resolved_parametersの値がmappingか検証する
#     3: ResolvedParameterSet.from_dictで復元して返す
#   ]
#   引数: [settings: to_manifest_settingsが作ったsettings mapping]
#   戻り値: [ResolvedParameterSet: 復元された確定パラメータ集合]
#   エラー: [ValueError: キーが無い、値がmappingでない、または復元時の構造が不正な場合]
# }
def from_manifest_settings(settings: Mapping) -> ResolvedParameterSet:
    if not isinstance(settings, Mapping):
        raise ValueError("settingsはmappingである必要があります")
    if _SETTINGS_KEY not in settings:
        raise ValueError(f"settingsに{_SETTINGS_KEY}キーがありません")
    data = settings[_SETTINGS_KEY]
    if not isinstance(data, Mapping):
        raise ValueError(f"{_SETTINGS_KEY}はmappingである必要があります")
    return ResolvedParameterSet.from_dict(data)
