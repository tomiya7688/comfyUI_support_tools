from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

FEATURE_OPTION_SCHEMA_VERSION = 1


# {
#   責務: [FeatureOption: optional機能の有効/無効をGUI非依存で表し, 上書き順序を解決する]
#   フィールド: [feature_id: 安定した機能ID, default_enabled: 既定値(既存出力を変える機能はFalse), global_value: 保存済みグローバル設定, application_override: アプリ/プロジェクト単位の上書き, per_run_override: 実行単位の上書き, schema_version: 永続化schema版]
#   処理: [per_run_override, application_override, global_value, default_enabledの順で最初に決まった値を採用する]
#   補足: [None は未指定を表す。GUIとCLIは同じresolve()結果を使う]
# }
@dataclass(frozen=True)
class FeatureOption:
    feature_id: str
    default_enabled: bool = False
    global_value: bool | None = None
    application_override: bool | None = None
    per_run_override: bool | None = None
    schema_version: int = FEATURE_OPTION_SCHEMA_VERSION

    # {
    #   責務: [__post_init__: 識別子と各値の型を検証する]
    #   処理: [空ID, bool/None以外の値を拒否する]
    #   引数: [self: FeatureOption instance]
    #   戻り値: []
    #   エラー: [ValueError: IDが空、または値がbool/None以外の場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.feature_id, str) or not self.feature_id.strip():
            raise ValueError("feature_id must be non-empty text")
        if not isinstance(self.default_enabled, bool):
            raise ValueError("default_enabled must be bool")
        for name in ("global_value", "application_override", "per_run_override"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, bool):
                raise ValueError(f"{name} must be bool or None")

    # {
    #   責務: [resolve: 上書き順序に従って機能の有効/無効を1つに決める]
    #   処理: [per_run, application, global, defaultの順に最初のNone以外を返す]
    #   引数: [self: FeatureOption instance]
    #   戻り値: [bool: 有効ならTrue]
    # }
    def resolve(self) -> bool:
        for value in (self.per_run_override, self.application_override, self.global_value):
            if value is not None:
                return value
        return self.default_enabled

    # {
    #   責務: [to_dict: presetへ保存できるJSON互換mappingへ変換する]
    #   処理: [実行単位の上書きは保存せず, 他の項目とschema_versionを返す]
    #   引数: [self: FeatureOption instance]
    #   戻り値: [dict: 永続化用mapping]
    #   補足: [per_run_overrideはその実行だけの値なのでpresetへ残さない]
    # }
    def to_dict(self) -> dict[str, object]:
        return {
            "feature_id": self.feature_id,
            "default_enabled": self.default_enabled,
            "global_value": self.global_value,
            "application_override": self.application_override,
            "schema_version": self.schema_version,
        }

    # {
    #   責務: [from_dict: 旧preset/欠損fieldを許容してFeatureOptionを復元する]
    #   処理: [欠損fieldを機能既定値で補完し, schema_versionを現行版へ移行する]
    #   引数: [data: 保存済みmapping, default_enabled: 欠損時に使う機能既定値]
    #   戻り値: [FeatureOption: 復元した設定]
    #   エラー: [ValueError: dataがmappingでない、またはfeature_idが無い場合]
    # }
    @classmethod
    def from_dict(cls, data: Mapping[str, object], default_enabled: bool = False) -> FeatureOption:
        if not isinstance(data, Mapping):
            raise ValueError("data must be a mapping")
        stored_default = data.get("default_enabled", default_enabled)
        return cls(
            feature_id=data.get("feature_id"),  # type: ignore[arg-type]
            default_enabled=stored_default,  # type: ignore[arg-type]
            global_value=data.get("global_value"),  # type: ignore[arg-type]
            application_override=data.get("application_override"),  # type: ignore[arg-type]
            per_run_override=None,
            schema_version=FEATURE_OPTION_SCHEMA_VERSION,
        )


# {
#   責務: [serialize_feature_options: 機能オプション群をpreset保存用のJSON互換listへ変換する]
#   処理: [feature_id順に並べ、各FeatureOptionをto_dictで辞書化する]
#   引数: [options: feature_idからFeatureOptionへのmapping]
#   戻り値: [list[dict]: 保存用の機能オプションlist]
#   補足: [per-run上書きはFeatureOption.to_dictで除外される]
# }
def serialize_feature_options(options: Mapping[str, FeatureOption]) -> list[dict[str, object]]:
    return [options[feature_id].to_dict() for feature_id in sorted(options)]


# {
#   責務: [deserialize_feature_options: 保存済みの機能オプションを現行の既定値と合わせて復元する]
#   処理: [1: 現行の全機能を既定値で用意する, 2: 保存済みentryがあれば既定値を補って上書きする, 3: 現行に無いfeature_idは無視する]
#   引数: [data: 保存済みlist(欠損・旧presetでは未指定), defaults: feature_idから現行の既定有効値へのmapping]
#   戻り値: [dict[str, FeatureOption]: 現行の全機能を含む復元結果]
#   エラー: [ValueError: 保存済みentryがmappingでない、またはfeature_idや値が不正な場合]
#   補足: [旧presetで機能が未保存の時は既定値になる。未知の機能は将来version由来の可能性があるため無視する]
# }
def deserialize_feature_options(
    data: object, defaults: Mapping[str, bool]
) -> dict[str, FeatureOption]:
    result = {
        feature_id: FeatureOption(feature_id, default_enabled=default)
        for feature_id, default in defaults.items()
    }
    if data is None:
        return result
    if not isinstance(data, list):
        raise ValueError("feature options must be a list")
    for entry in data:
        if not isinstance(entry, Mapping):
            raise ValueError("feature option entry must be a mapping")
        feature_id = entry.get("feature_id")
        if feature_id not in defaults:
            continue
        result[feature_id] = FeatureOption.from_dict(entry, default_enabled=defaults[feature_id])
    return result


# {
#   責務: [resolve_feature_options: 機能オプション群の有効/無効を1つのmappingに解決する]
#   処理: [各FeatureOptionのresolveを呼び、feature_idごとの結果を返す]
#   引数: [options: feature_idからFeatureOptionへのmapping]
#   戻り値: [dict[str, bool]: feature_idから有効フラグへのmapping]
#   補足: [GUIとCLIは同じ解決結果を使う。Tk変数は参照しない]
# }
def resolve_feature_options(options: Mapping[str, FeatureOption]) -> dict[str, bool]:
    return {feature_id: option.resolve() for feature_id, option in options.items()}
