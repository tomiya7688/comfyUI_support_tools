"""Post Processor の manifest（版・出所・ライセンス・設定スキーマ）を検証する純粋モデル。

標準Processorと外部Processorが同じ形式で宣言できるように、Adapter宣言に
処理器名・版・出所・ライセンス・設定項目（型と既定値）を加える。
外部実行、ファイルI/O、HTTP通信は行わない。
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from comfyui_support_tools.shared.post_processor_adapter_contract import (
    AdapterContractError,
    PostProcessorAdapterSpec,
    spec_from_mapping,
)

# 処理器名として許可する形式（先頭は英数字かアンダースコア、全体で1〜64文字）
_NAME_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-]{0,63}")
# 設定項目の型として許可する名前
SETTING_TYPES: tuple[str, ...] = ("int", "float", "str", "bool")


# {
#   責務: [SettingSpec: 設定項目1件（名前・型・既定値）を不変の値として表す]
#   フィールド: [
#     name: 設定名（空でない文字列）,
#     type: 型名（int / float / str / bool）,
#     has_default: 既定値の有無,
#     default: 既定値（has_default が True の時だけ使う）
#   ]
#   処理: [生成直後に名前・型・既定値の型が正しいか確認する]
#   補足: [既定値がない設定は呼び出し時に必ず指定が必要になる]
# }
@dataclass(frozen=True)
class SettingSpec:
    name: str
    type: str
    has_default: bool = False
    default: Any = None

    # {
    #   責務: [__post_init__: 設定項目の宣言が契約に合うか確認する]
    #   処理: [1: 名前が空でない文字列か確認する, 2: 型名が許可済みか確認する, 3: 既定値がある場合は型に合うか確認する]
    #   引数: []
    #   戻り値: []
    #   エラー: [AdapterContractError: 名前・型・既定値が契約に合わない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise AdapterContractError("設定名は空でない文字列で指定してください")
        if self.type not in SETTING_TYPES:
            raise AdapterContractError(f"設定 {self.name!r} の型が未対応です: {self.type!r}")
        if self.has_default:
            _check_setting_value(self, self.default)


# {
#   責務: [ProcessorManifest: 処理器1件の宣言（名前・版・出所・ライセンス・契約・設定）を不変の値として表す]
#   フィールド: [
#     name: 処理器名,
#     version: 版の文字列,
#     source: 出所（配布元や作者表記）,
#     license: ライセンス名,
#     spec: Adapter宣言（種別・入出力型・タイムアウト）,
#     settings: 設定項目の列
#   ]
#   処理: [生成時に各項目を検証し、設定名の重複を拒否する]
#   補足: [版・出所・ライセンスは空を拒否し、登録後に一覧で確認できるようにする]
# }
@dataclass(frozen=True)
class ProcessorManifest:
    name: str
    version: str
    source: str
    license: str
    spec: PostProcessorAdapterSpec
    settings: tuple[SettingSpec, ...] = ()

    # {
    #   責務: [__post_init__: manifest の項目が契約に合うか確認する]
    #   処理: [1: 処理器名の形式を確認する, 2: 版・出所・ライセンスが空でないか確認する, 3: 設定名の重複がないか確認する]
    #   引数: []
    #   戻り値: []
    #   エラー: [AdapterContractError: 名前・メタデータ・設定名の検証に失敗した場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or _NAME_PATTERN.fullmatch(self.name) is None:
            raise AdapterContractError(f"処理器名の形式が不正です: {self.name!r}")
        for field_name in ("version", "source", "license"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise AdapterContractError(f"{field_name} は空でない文字列で指定してください")
        names = [item.name for item in self.settings]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise AdapterContractError(f"設定名が重複しています: {duplicates}")
        object.__setattr__(self, "settings", tuple(self.settings))

    # {
    #   責務: [resolve_settings: 呼び出し時の設定値を検証し、既定値を補った完全な設定を作る]
    #   処理: [1: 未知の設定名を拒否する, 2: 指定された値の型を確認する, 3: 未指定の項目に既定値を補う, 4: 既定値のない未指定項目を拒否する]
    #   引数: [values: 呼び出し側が渡した設定の辞書]
    #   戻り値: [resolved: 検証済みで既定値を補った設定の辞書]
    #   エラー: [AdapterContractError: 未知の設定名、型違い、必須項目の欠落]
    # }
    def resolve_settings(self, values: Mapping[str, object]) -> dict[str, object]:
        known = {item.name: item for item in self.settings}
        unknown = sorted(str(key) for key in values if key not in known)
        if unknown:
            raise AdapterContractError(f"未知の設定名です: {unknown}")
        resolved: dict[str, object] = {}
        for item in self.settings:
            if item.name in values:
                _check_setting_value(item, values[item.name])
                resolved[item.name] = values[item.name]
            elif item.has_default:
                resolved[item.name] = item.default
            else:
                raise AdapterContractError(f"必須の設定がありません: {item.name!r}")
        return resolved

    # {
    #   責務: [to_description: 処理器の宣言を能力発見用の辞書にする]
    #   処理: [1: 名前・メタデータ・契約を辞書に写す, 2: 設定項目を名前・型・既定値の辞書の列にする]
    #   引数: []
    #   戻り値: [description: JSONへ変換できる宣言の辞書]
    # }
    def to_description(self) -> dict[str, object]:
        settings = []
        for item in self.settings:
            entry: dict[str, object] = {"name": item.name, "type": item.type}
            if item.has_default:
                entry["default"] = item.default
            settings.append(entry)
        return {
            "name": self.name,
            "version": self.version,
            "source": self.source,
            "license": self.license,
            "kind": self.spec.kind,
            "input_type": self.spec.input_type,
            "output_type": self.spec.output_type,
            "timeout_seconds": self.spec.timeout_seconds,
            "settings": settings,
        }


# {
#   責務: [manifest_from_mapping: 設定辞書（JSON manifest の内容）から検証済み manifest を作る]
#   処理: [1: 処理器名・メタデータを取り出す, 2: Adapter契約の項目を spec_from_mapping で検証する, 3: settings の各項目を SettingSpec にする]
#   引数: [values: name, version, source, license, kind, input_type, output_type, timeout_seconds, settings を持つ辞書]
#   戻り値: [manifest: 検証済みの処理器宣言]
#   エラー: [AdapterContractError: 必須項目の欠落や契約違反]
# }
def manifest_from_mapping(values: Mapping[str, object]) -> ProcessorManifest:
    required = ("name", "version", "source", "license")
    missing = [key for key in required if key not in values]
    if missing:
        raise AdapterContractError(f"manifest に必須項目がありません: {', '.join(missing)}")
    spec = spec_from_mapping(values)
    raw_settings = values.get("settings", ())
    if isinstance(raw_settings, (str, bytes)) or not isinstance(raw_settings, (list, tuple)):
        raise AdapterContractError("settings は項目の配列で指定してください")
    settings = tuple(_setting_from_mapping(entry) for entry in raw_settings)
    return ProcessorManifest(
        name=values["name"],  # type: ignore[arg-type]
        version=values["version"],  # type: ignore[arg-type]
        source=values["source"],  # type: ignore[arg-type]
        license=values["license"],  # type: ignore[arg-type]
        spec=spec,
        settings=settings,
    )


# {
#   責務: [_setting_from_mapping: 設定項目1件の辞書を SettingSpec にする]
#   処理: [1: 辞書か確認する, 2: name と type を取り出す, 3: default があれば既定値として扱う]
#   引数: [entry: name・type・任意の default を持つ辞書]
#   戻り値: [item: 検証済みの設定項目]
#   エラー: [AdapterContractError: 辞書でない、または項目が契約に合わない場合]
# }
def _setting_from_mapping(entry: object) -> SettingSpec:
    if not isinstance(entry, Mapping):
        raise AdapterContractError("設定項目は辞書で指定してください")
    if "name" not in entry or "type" not in entry:
        raise AdapterContractError("設定項目には name と type が必要です")
    if "default" in entry:
        return SettingSpec(
            name=entry["name"], type=entry["type"], has_default=True, default=entry["default"]
        )
    return SettingSpec(name=entry["name"], type=entry["type"])


# {
#   責務: [_check_setting_value: 設定値が項目の型に合うか確認する]
#   処理: [1: bool を int と区別して型を判定する, 2: int・float・str・bool のいずれかに合うか確認する, 3: float は有限な値だけを受け付ける]
#   引数: [item: 設定項目, value: 検査する値]
#   戻り値: []
#   エラー: [AdapterContractError: 型が合わない、または float に変換できない・有限でない場合]
# }
def _check_setting_value(item: SettingSpec, value: object) -> None:
    kind = item.type
    if kind == "bool":
        ok = isinstance(value, bool)
    elif kind == "int":
        ok = isinstance(value, int) and not isinstance(value, bool)
    elif kind == "str":
        ok = isinstance(value, str)
    else:
        # float 型は int も受け付けるが、bool・NaN・無限大・巨大整数は拒否する
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        if ok:
            try:
                ok = math.isfinite(float(value))
            except OverflowError:
                ok = False
    if not ok:
        raise AdapterContractError(f"設定 {item.name!r} は {kind} で指定してください: {value!r}")
