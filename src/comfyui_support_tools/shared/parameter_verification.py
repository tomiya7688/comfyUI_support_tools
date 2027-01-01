"""パラメータの解決順と、確定値の組の検証を提供する純粋な共有モジュール。"""

from collections.abc import Mapping
from typing import Any

from .parameter_registry import ParameterRegistry, _kind_of
from .parameter_spec import CandidateSpec, FixedSpec, ParameterSpec
from .resolved_parameter_set import ResolvedParameterSet

# 確定値として認める由来。configuration は設定由来、default は既定値、migrated は旧設定からの移行。
_ALLOWED_SOURCES = frozenset({"default", "configuration", "migrated"})


# {
#   責務: [_normalize_spec_value: 仕様側の値をResolvedParameterSetと同じくリストをタプルへ正規化する]
#   処理: [1: list・tupleなら要素を再帰的に正規化してtupleにする / 2: それ以外はそのまま返す]
#   引数: [value: 正規化する仕様側の値]
#   戻り値: [object: 正規化後の値]
# }
def _normalize_spec_value(value: object) -> object:
    if isinstance(value, (list, tuple)):
        return tuple(_normalize_spec_value(item) for item in value)
    return value


# {
#   責務: [_validate_normalized: 正規化後の確定値を、仕様の候補・固定値と正規化して比べて検証する]
#   処理: [
#     1: 候補仕様なら候補を正規化し、型と値が一致する候補があるか確認する
#     2: 固定値仕様なら固定値を正規化して値と一致するか確認する
#     3: それ以外は仕様の validate_value に委ねる
#   ]
#   引数: [spec: 検証の基準になるパラメータ仕様, value: 正規化済みの確定値]
#   戻り値: [None: 合格時は何も返さない]
#   エラー: [ValueError: 候補に含まれない、または固定値と一致しない場合]
# }
def _validate_normalized(spec: ParameterSpec, value: object) -> None:
    if isinstance(spec, CandidateSpec):
        candidates = [_normalize_spec_value(candidate) for candidate in spec.candidates]
        if not any(
            type(value) is type(candidate) and value == candidate for candidate in candidates
        ):
            raise ValueError(f"{spec.name} must be one of {candidates!r}: {value!r}")
        return
    if isinstance(spec, FixedSpec):
        fixed = _normalize_spec_value(spec.value)
        if value != fixed:
            raise ValueError(f"{spec.name} must be {fixed!r}")
        return
    spec.validate_value(value)


# {
#   責務: [resolution_order: パラメータを解決する順序を登録順で返す]
#   処理: [1: 登録簿の仕様を登録された順に並べる / 2: 仕様の名前だけの列にして返す]
#   引数: [registry: 対象のパラメータ登録簿]
#   戻り値: [tuple[str, ...]: 登録順のパラメータ名]
# }
def resolution_order(registry: ParameterRegistry) -> tuple[str, ...]:
    return tuple(spec.name for spec in registry.specs)


# {
#   責務: [verify_resolved_set: 確定値の組が登録簿と一致し、各値が仕様に合うことを検証する]
#   処理: [
#     1: 登録簿の名前と確定値の名前を比べ、不足と余分を拒否する
#     2: 各確定値の種類が仕様から決まる種類と一致するか確認する
#     3: 由来が許可された値か確認する
#     4: 値を正規化後の表現（リストはタプル）で仕様と比べて検証する
#   ]
#   引数: [registry: 期待する仕様の登録簿, resolved: 検証する確定値の組]
#   戻り値: [None: 整合していれば何も返さない]
#   エラー: [ValueError: 不足・余分な名前、種類・由来の不一致、または値が仕様に合わない場合]
# }
def verify_resolved_set(registry: ParameterRegistry, resolved: ResolvedParameterSet) -> None:
    expected = set(registry.names())
    actual = set(resolved.names())
    missing = sorted(expected - actual)
    if missing:
        raise ValueError(f"確定値が不足しています: {missing}")
    extra = sorted(actual - expected)
    if extra:
        raise ValueError(f"登録されていない確定値があります: {extra}")
    for spec in registry.specs:
        parameter = resolved.get(spec.name)
        kind = _kind_of(spec)
        if parameter.kind != kind:
            raise ValueError(f"{spec.name} の種類が一致しません: {parameter.kind} != {kind}")
        if parameter.source not in _ALLOWED_SOURCES:
            raise ValueError(f"{spec.name} の由来が未対応です: {parameter.source}")
        try:
            _validate_normalized(spec, parameter.value)
        except ValueError as error:
            raise ValueError(f"{spec.name} の確定値が無効です: {error}") from error


# {
#   責務: [resolve_verified: 登録簿で解決し、その結果を検証してから返す]
#   処理: [1: registry.resolve_all で確定値の組を作る / 2: verify_resolved_set で検証する / 3: 検証済みの組を返す]
#   引数: [registry: パラメータ登録簿, configuration: 設定mapping]
#   戻り値: [ResolvedParameterSet: 検証を通った確定値の組]
#   エラー: [ValueError: 仕様の解決または確定値の検証で失敗した場合]
# }
def resolve_verified(
    registry: ParameterRegistry, configuration: Mapping[str, Any]
) -> ResolvedParameterSet:
    resolved = registry.resolve_all(configuration)
    verify_resolved_set(registry, resolved)
    return resolved
