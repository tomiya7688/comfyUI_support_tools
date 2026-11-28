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
