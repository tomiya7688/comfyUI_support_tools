"""確定済み生成パラメータを型情報つきで保持する共有モジュール。"""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

_RESOLUTION_PATTERN = re.compile(r"^([0-9]+)x([0-9]+)\Z")
_SCALAR_TYPES = (str, bool, int, float, type(None))


# {
#   責務: [_check_json_scalar: 単一の値がJSON互換のスカラーか検証する]
#   処理: [1: 型がstr/int/float/bool/Noneのいずれかか調べる / 2: floatが有限値か調べる]
#   引数: [value: 検証対象の値]
#   戻り値: [None: 検証に通った場合は何も返さない]
#   エラー: [ValueError: JSON互換でない値を渡された場合]
# }
def _check_json_scalar(value: object) -> None:
    if not isinstance(value, _SCALAR_TYPES):
        raise ValueError(f"JSON互換でない値です: {type(value).__name__}")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("有限でないfloat値は扱えません")


# {
#   責務: [_normalize_json_value: 値をJSON互換の形へ検証し、リストをタプルへ正規化する]
#   処理: [1: スカラーならそのまま検証する / 2: list・tupleなら要素を検証してtupleにする / 3: それ以外はエラーにする]
#   引数: [value: 検証と正規化を行う値]
#   戻り値: [object: 検証済みで不変な値]
#   エラー: [ValueError: JSON互換でない値を渡された場合]
# }
def _normalize_json_value(value: object) -> object:
    if isinstance(value, (list, tuple)):
        for item in value:
            _check_json_scalar(item)
        return tuple(value)
    _check_json_scalar(value)
    return value


# {
#   責務: [ParameterValue: 1つの確定パラメータの値・種類・由来を表す]
#   フィールド: [value: JSON互換の確定値, kind: 値の種類名, source: 値の由来 default/configuration/migrated]
#   処理: [
#     1: 値がJSON互換であることを検証する
#     2: リストを不変なタプルへ正規化する
#   ]
# }
@dataclass(frozen=True)
class ParameterValue:
    value: Any
    kind: str
    source: str

    # {
    #   責務: [__post_init__: 生成直後に値を検証し不変な形へ正規化する]
    #   処理: [1: valueをJSON互換として検証する / 2: kindとsourceが文字列か検証する / 3: リストをタプルへ置き換える]
    #   引数: [self: 生成直後のParameterValue]
    #   戻り値: [None: 検証結果は例外で示す]
    #   エラー: [ValueError: 値が非互換、またはkind/sourceが文字列でない場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.kind, str):
            raise ValueError("kindは文字列である必要があります")
        if not isinstance(self.source, str):
            raise ValueError("sourceは文字列である必要があります")
        object.__setattr__(self, "value", _normalize_json_value(self.value))

    # {
    #   責務: [to_dict: 値をJSON化できるmappingへ変換する]
    #   処理: [1: タプルをリストへ変換する / 2: value・kind・sourceのmappingを返す]
    #   引数: [self: 対象のParameterValue]
    #   戻り値: [dict: value・kind・sourceを持つmapping]
    # }
    def to_dict(self) -> dict[str, Any]:
        value = list(self.value) if isinstance(self.value, tuple) else self.value
        return {"value": value, "kind": self.kind, "source": self.source}


# {
#   責務: [ResolvedParameterSet: 1枚分の確定パラメータを名前順の不変な組として保持する]
#   フィールド: [items: 名前順に並んだ(名前, ParameterValue)の組のタプル]
#   処理: [
#     1: 渡されたmappingまたは組の列を名前順のタプルへ正規化する
#     2: 名前・値の型を検証する
#     3: 参照・直列化・復元の操作を提供する
#   ]
# }
@dataclass(frozen=True)
class ResolvedParameterSet:
    items: tuple[tuple[str, ParameterValue], ...]

    # {
    #   責務: [__post_init__: mappingまたは組の列を名前順の不変なタプルへ正規化する]
    #   処理: [1: mappingなら組の列へ変換する / 2: 名前と値の型を検証する / 3: 組の列では名前の重複を拒否する / 4: 名前順に並べてタプルへ置き換える]
    #   引数: [self: 生成直後のResolvedParameterSet]
    #   戻り値: [None: 正規化結果を自身のitemsへ格納する]
    #   エラー: [ValueError: 名前が文字列でない、値がParameterValueでない、または名前が重複する場合]
    # }
    def __post_init__(self) -> None:
        pairs = list(self.items.items()) if isinstance(self.items, Mapping) else list(self.items)
        for name, parameter in pairs:
            if not isinstance(name, str):
                raise ValueError("パラメータ名は文字列である必要があります")
            if not isinstance(parameter, ParameterValue):
                raise ValueError(f"ParameterValueではありません: {name}")
        seen: set[str] = set()
        for name, _ in pairs:
            if name in seen:
                raise ValueError(f"パラメータ名が重複しています: {name}")
            seen.add(name)
        object.__setattr__(self, "items", tuple(sorted(pairs, key=lambda pair: pair[0])))

    # {
    #   責務: [get: 指定名のパラメータを取り出す]
    #   処理: [1: 名前順の組から指定名を探す / 2: 見つからなければKeyErrorにする]
    #   引数: [self: 対象の組, name: 取り出すパラメータ名]
    #   戻り値: [ParameterValue: 指定名の確定値]
    #   エラー: [KeyError: 指定名のパラメータが存在しない場合]
    # }
    def get(self, name: str) -> ParameterValue:
        for key, parameter in self.items:
            if key == name:
                return parameter
        raise KeyError(name)

    # {
    #   責務: [names: 含まれるパラメータ名を名前順で返す]
    #   処理: [1: 名前順の組から名前だけを抜き出す]
    #   引数: [self: 対象の組]
    #   戻り値: [tuple[str, ...]: 名前順のパラメータ名]
    # }
    def names(self) -> tuple[str, ...]:
        return tuple(key for key, _ in self.items)

    # {
    #   責務: [to_dict: 組全体をJSON化できるmappingへ変換する]
    #   処理: [1: 各ParameterValueをto_dictで変換する / 2: 名前をキーにしたmappingを返す]
    #   引数: [self: 対象の組]
    #   戻り値: [dict: {名前: {"value", "kind", "source"}} の形のmapping]
    # }
    def to_dict(self) -> dict[str, dict[str, Any]]:
        return {name: parameter.to_dict() for name, parameter in self.items}

    # {
    #   責務: [from_dict: to_dictの形式の入力から組を復元し、構造を検証する]
    #   処理: [
    #     1: 入力がmappingか検証する
    #     2: 各エントリがvalue・kind・sourceだけを持つか検証する
    #     3: kind・sourceを文字列として、valueをJSON互換として検証し組を作る
    #   ]
    #   引数: [data: to_dictと同じ形のmapping]
    #   戻り値: [ResolvedParameterSet: 復元された組]
    #   エラー: [ValueError: 入力の構造や型が不正な場合]
    # }
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ResolvedParameterSet":
        if not isinstance(data, Mapping):
            raise ValueError("入力はmappingである必要があります")
        pairs: dict[str, ParameterValue] = {}
        for name, entry in data.items():
            if not isinstance(name, str):
                raise ValueError("パラメータ名は文字列である必要があります")
            if not isinstance(entry, Mapping):
                raise ValueError(f"エントリはmappingである必要があります: {name}")
            if set(entry.keys()) != {"value", "kind", "source"}:
                raise ValueError(f"value・kind・sourceのみを持つ必要があります: {name}")
            try:
                pairs[name] = ParameterValue(
                    value=entry["value"], kind=entry["kind"], source=entry["source"]
                )
            except ValueError as error:
                raise ValueError(f"{name}: {error}") from error
        return cls(items=pairs)


# {
#   責務: [_legacy_parameter: legacy設定の1キーを種類判定つきのParameterValueへ変換する]
#   処理: [
#     1: 既知キーなら想定型を検証して種類を決める
#     2: 未知キーは文字列のみstringとして受け入れる
#     3: sourceをmigratedにしてParameterValueを作る
#   ]
#   引数: [name: legacy設定のキー, value: legacy設定の値]
#   戻り値: [ParameterValue: 種類がmigratedのパラメータ]
#   エラー: [ValueError: 値の型または形式が想定と合わない場合]
# }
def _legacy_parameter(name: str, value: object) -> ParameterValue:
    if name == "cfg":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("cfgは数値である必要があります")
        return ParameterValue(value=value, kind="number", source="migrated")
    if name == "steps":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("stepsは整数である必要があります")
        return ParameterValue(value=value, kind="integer", source="migrated")
    if name == "resolution":
        if isinstance(value, str):
            if not _RESOLUTION_PATTERN.match(value):
                raise ValueError("resolutionは'WxH'形式である必要があります")
            return ParameterValue(value=value, kind="resolution", source="migrated")
        if isinstance(value, (list, tuple)) and len(value) == 2:
            if all(isinstance(item, int) and not isinstance(item, bool) for item in value):
                return ParameterValue(value=tuple(value), kind="resolution", source="migrated")
        raise ValueError("resolutionは'WxH'文字列または整数2要素である必要があります")
    if name == "sampler":
        if not isinstance(value, str):
            raise ValueError("samplerは文字列である必要があります")
        return ParameterValue(value=value, kind="choice", source="migrated")
    if not isinstance(value, str):
        raise ValueError(f"未知のキーは文字列のみ受け入れます: {name}")
    return ParameterValue(value=value, kind="string", source="migrated")


# {
#   責務: [from_legacy_settings: 旧#8設定のmappingを確定パラメータの組へ変換する]
#   処理: [
#     1: 各キーをcfg・steps・resolution・sampler・未知キーの順に判定する
#     2: 値を検証してsourceをmigratedとして組に入れる
#   ]
#   引数: [legacy: cfg・steps・resolution・samplerの任意の部分集合を持つmapping]
#   戻り値: [ResolvedParameterSet: 全エントリのsourceがmigratedの組]
#   エラー: [ValueError: キーが文字列でない、値が不正、または未知キーの値が文字列でない場合]
# }
def from_legacy_settings(legacy: Mapping[str, Any]) -> ResolvedParameterSet:
    pairs: dict[str, ParameterValue] = {}
    for name, value in legacy.items():
        if not isinstance(name, str):
            raise ValueError("設定キーは文字列である必要があります")
        pairs[name] = _legacy_parameter(name, value)
    return ResolvedParameterSet(items=pairs)
