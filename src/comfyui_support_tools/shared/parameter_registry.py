"""パラメータ仕様の登録簿と、バックエンドごとの仕様の結び付けを提供する共有モジュール。"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .parameter_spec import (
    CandidateSpec,
    ChoiceSpec,
    FixedSpec,
    IntegerRangeSpec,
    NumericRangeSpec,
    ParameterSpec,
)
from .resolved_parameter_set import ParameterValue, ResolvedParameterSet


# {
#   責務: [_kind_of: パラメータ仕様の型から確定値の種類名を決める]
#   処理: [
#     1: 整数範囲なら integer を返す
#     2: 数値範囲なら number を返す
#     3: 候補・選択肢なら choice を返す
#     4: 固定値は値の型で integer / number / choice を決める
#   ]
#   引数: [spec: 種類を決めるパラメータ仕様]
#   戻り値: [str: integer・number・choiceのいずれか]
#   エラー: [ValueError: 対応していない仕様型の場合]
# }
def _kind_of(spec: ParameterSpec) -> str:
    if isinstance(spec, IntegerRangeSpec):
        return "integer"
    if isinstance(spec, NumericRangeSpec):
        return "number"
    if isinstance(spec, (CandidateSpec, ChoiceSpec)):
        return "choice"
    if isinstance(spec, FixedSpec):
        value = spec.value
        if isinstance(value, bool):
            return "choice"
        if isinstance(value, int):
            return "integer"
        if isinstance(value, float):
            return "number"
        return "choice"
    raise ValueError(f"未対応のパラメータ仕様です: {type(spec).__name__}")


# {
#   責務: [ParameterRegistry: パラメータ仕様を名前で引けるように保持する不変な登録簿を表す]
#   フィールド: [specs: 登録順に並んだパラメータ仕様のタプル（名前は重複しない）]
#   処理: [
#     1: 生成時に各要素がParameterSpecで名前が重複しないことを確認する
#     2: register で新しい登録簿を作り、元の登録簿は変更しない
#     3: 全仕様を解決して ResolvedParameterSet を作る
#   ]
#   エラー: [ValueError: 仕様でない要素、または名前が重複する場合]
# }
@dataclass(frozen=True)
class ParameterRegistry:
    specs: tuple[ParameterSpec, ...] = field(default=())

    # {
    #   責務: [__post_init__: 登録内容が仕様の列で名前が一意であることを検証する]
    #   処理: [1: 各要素がParameterSpecか確認する / 2: 名前の重複が無いか確認する]
    #   引数: [self: 生成直後のParameterRegistry]
    #   戻り値: [None: 整合時は何も返さない]
    #   エラー: [ValueError: 仕様でない要素、または名前が重複する場合]
    # }
    def __post_init__(self) -> None:
        seen: set[str] = set()
        for spec in self.specs:
            if not isinstance(spec, ParameterSpec):
                raise ValueError(f"ParameterSpecではありません: {spec!r}")
            if spec.name in seen:
                raise ValueError(f"パラメータ名が重複しています: {spec.name}")
            seen.add(spec.name)

    # {
    #   責務: [register: 仕様を追加した新しい登録簿を返し、元の登録簿は変更しない]
    #   処理: [1: 同名の仕様が無いか確認する / 2: 末尾に仕様を足した新しい登録簿を作る]
    #   引数: [self: 元の登録簿, spec: 追加するパラメータ仕様]
    #   戻り値: [ParameterRegistry: 仕様を追加した新しい登録簿]
    #   エラー: [ValueError: 同名の仕様が既に登録されている場合]
    # }
    def register(self, spec: ParameterSpec) -> "ParameterRegistry":
        if spec.name in self.names():
            raise ValueError(f"パラメータ名が重複しています: {spec.name}")
        return ParameterRegistry(specs=(*self.specs, spec))

    # {
    #   責務: [get: 指定名のパラメータ仕様を取り出す]
    #   処理: [1: 登録済みの仕様から指定名を探す / 2: 見つからなければKeyErrorにする]
    #   引数: [self: 対象の登録簿, name: 取り出すパラメータ名]
    #   戻り値: [ParameterSpec: 指定名のパラメータ仕様]
    #   エラー: [KeyError: 指定名の仕様が登録されていない場合]
    # }
    def get(self, name: str) -> ParameterSpec:
        for spec in self.specs:
            if spec.name == name:
                return spec
        raise KeyError(name)

    # {
    #   責務: [names: 登録されたパラメータ名を名前順で返す]
    #   処理: [1: 全仕様の名前を集めて昇順に並べる]
    #   引数: [self: 対象の登録簿]
    #   戻り値: [tuple[str, ...]: 名前順のパラメータ名]
    # }
    def names(self) -> tuple[str, ...]:
        return tuple(sorted(spec.name for spec in self.specs))

    # {
    #   責務: [resolve_all: 全仕様を設定mappingから解決し確定パラメータの組を作る]
    #   処理: [
    #     1: 各仕様をresolveで確定値にする
    #     2: specのacceptsが真（設定値が有効に採用された）なら由来をconfiguration、それ以外はdefaultにする
    #     3: 値・種類・由来をParameterValueにまとめて組にする
    #   ]
    #   引数: [self: 対象の登録簿, configuration: 設定mapping]
    #   戻り値: [ResolvedParameterSet: 全仕様の確定値を持つ組]
    #   エラー: [ValueError: 仕様の解決で有効な値を得られない場合]
    # }
    def resolve_all(self, configuration: Mapping[str, Any]) -> ResolvedParameterSet:
        items: dict[str, ParameterValue] = {}
        for spec in self.specs:
            source = "configuration" if spec.accepts(configuration) else "default"
            items[spec.name] = ParameterValue(
                value=spec.resolve(configuration),
                kind=_kind_of(spec),
                source=source,
            )
        return ResolvedParameterSet(items=items)


# {
#   責務: [BackendBinding: バックエンドが使うパラメータ名の集合と名前空間の約束を表す]
#   フィールド: [
#     backend_id: バックエンドの識別子,
#     namespace: バックエンド固有パラメータに付ける名前空間（例: vendor.）,
#     capabilities: バックエンドの機能名の集合,
#     parameter_names: このバックエンドが使うパラメータ名のタプル,
#     core_names: 名前空間を要さない共有（core）パラメータ名の集合
#   ]
#   処理: [1: 登録簿から使用名だけの部分登録簿を作る / 2: 名前空間の規則を満たすか確認する]
# }
@dataclass(frozen=True)
class BackendBinding:
    backend_id: str
    namespace: str
    capabilities: frozenset[str]
    parameter_names: tuple[str, ...]
    core_names: frozenset[str] = frozenset()

    # {
    #   責務: [bind: 本バックエンドが使う仕様だけを含む部分登録簿を作る]
    #   処理: [
    #     1: 各使用名が登録簿にあるか確認する
    #     2: core名でなければ名前空間（namespace + "."）で始まるか確認する
    #     3: 条件を満たす仕様だけで新しい登録簿を作る
    #   ]
    #   引数: [self: バインディング設定, registry: 元となる登録簿]
    #   戻り値: [ParameterRegistry: 使用名の仕様だけを持つ部分登録簿]
    #   エラー: [ValueError: 登録に無い名前、または名前空間外の非core名がある場合]
    # }
    def bind(self, registry: ParameterRegistry) -> ParameterRegistry:
        registered = set(registry.names())
        prefix = f"{self.namespace}."
        for name in self.parameter_names:
            if name not in registered:
                raise ValueError(f"登録簿にないパラメータ名です: {name}")
            if name not in self.core_names and not name.startswith(prefix):
                raise ValueError(f"名前空間外の非core名です: {name}（必要な接頭辞: {prefix}）")
        return ParameterRegistry(specs=tuple(registry.get(name) for name in self.parameter_names))
