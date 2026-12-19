"""生成パラメータのSpec・Registry・strategy・validatorを定義する。"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

# 扱えるパラメータ型の一覧
VALUE_TYPES = ("number", "integer", "text", "resolution")
# Specが許可できるstrategy名の一覧
STRATEGY_NAMES = ("fixed", "range", "candidate")


# {
#   責務: [ParameterSpec: 生成パラメータ1件の名前・型・範囲・既定値・所属backendを宣言する]
#   フィールド: [
#     name: 設定キー名,
#     value_type: number / integer / text / resolution のいずれか,
#     minimum: 下限（number / integer で必須）,
#     maximum: 上限（number / integer で必須）,
#     default: 設定が無い時に使う固定値（Noneなら無し）,
#     optional: 設定が無く既定値も無い時に解決対象から外すか,
#     backend: backend固有パラメータの識別子（共通ならNone）,
#     strategies: 許可するstrategy名の並び
#   ]
#   処理: [
#     1: 型とstrategy名を検証する
#     2: number / integer の範囲が指定されているか検証する
#     3: backend固有なら識別子付きのキーを返す
#   ]
# }
@dataclass(frozen=True)
class ParameterSpec:
    name: str
    value_type: str
    minimum: float | int | None = None
    maximum: float | int | None = None
    default: Any = None
    optional: bool = False
    backend: str | None = None
    strategies: tuple[str, ...] = STRATEGY_NAMES

    # {
    #   責務: [__post_init__: 宣言内容の整合性を生成時に検証する]
    #   処理: [
    #     1: 名前が空でないか確認する
    #     2: value_typeが既知の型か確認する
    #     3: strategiesが既知のstrategy名だけか確認する
    #     4: number / integer なら範囲が両方そろっているか確認する
    #   ]
    #   引数: [self: 検証対象のspec]
    #   戻り値: [None: 検証に成功した場合は何も返さない]
    #   エラー: [
    #     ValueError: 名前・型・strategy・範囲のいずれかが不正な場合
    #   ]
    # }
    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("parameter name must be non-empty text")
        if self.value_type not in VALUE_TYPES:
            raise ValueError(f"{self.name} value_type must be one of: {', '.join(VALUE_TYPES)}")
        if not self.strategies or any(item not in STRATEGY_NAMES for item in self.strategies):
            raise ValueError(
                f"{self.name} strategies must be chosen from: {', '.join(STRATEGY_NAMES)}"
            )
        if self.value_type in ("number", "integer") and (
            self.minimum is None or self.maximum is None
        ):
            raise ValueError(f"{self.name} requires minimum and maximum")

    # {
    #   責務: [key: Registryとresolved結果で使う一意なキーを返す]
    #   処理: [
    #     1: 共通パラメータなら名前をそのまま返す
    #     2: backend固有パラメータなら backend.name の形で返す
    #   ]
    #   引数: [self: 対象のspec]
    #   戻り値: [str: 一意なキー]
    # }
    @property
    def key(self) -> str:
        return self.name if self.backend is None else f"{self.backend}.{self.name}"

    # {
    #   責務: [with_default: 既定値を差し替えた同じ内容のspecを作る]
    #   処理: [1: 既存の宣言を複製する / 2: defaultだけ差し替える]
    #   引数: [self: 元のspec, default: 新しい既定値]
    #   戻り値: [ParameterSpec: 既定値を変えたspec]
    # }
    def with_default(self, default: Any) -> ParameterSpec:
        return replace(self, default=default)


# {
#   責務: [ParameterRegistry: パラメータspecを一意なキーで保持し、解決順に返す]
#   フィールド: [specs: キーからspecへの登録済みmapping]
#   処理: [
#     1: specの重複キーを拒否して登録する
#     2: 登録順のspecを返す
#     3: 既存specに追加したRegistryを新しく作る
#   ]
# }
class ParameterRegistry:
    # {
    #   責務: [__init__: 初期specを順に登録したRegistryを作る]
    #   処理: [1: specを先頭から1件ずつ登録する / 2: 重複があればValueErrorで拒否する]
    #   引数: [self: 作成中のRegistry, specs: 初期登録するspec列]
    #   戻り値: [None: 初期化のみ行う]
    #   エラー: [ValueError: 同じキーのspecが含まれる場合]
    # }
    def __init__(self, specs: Iterable[ParameterSpec] = ()) -> None:
        self._specs: dict[str, ParameterSpec] = {}
        for spec in specs:
            self._add(spec)

    # {
    #   責務: [_add: 1件のspecを重複なしでRegistryへ追加する]
    #   処理: [1: キーの重複を確認する / 2: 重複が無ければ登録する]
    #   引数: [self: Registry, spec: 追加するspec]
    #   戻り値: [None: 登録のみ行う]
    #   エラー: [ValueError: 同じキーが既に登録されている場合]
    # }
    def _add(self, spec: ParameterSpec) -> None:
        if spec.key in self._specs:
            raise ValueError(f"duplicate parameter key: {spec.key}")
        self._specs[spec.key] = spec

    # {
    #   責務: [specs: 登録済みspecを登録順に返す]
    #   処理: [1: 登録順のspec一覧をtupleにする]
    #   引数: [self: Registry]
    #   戻り値: [tuple[ParameterSpec, ...]: 登録済みspec]
    # }
    def specs(self) -> tuple[ParameterSpec, ...]:
        return tuple(self._specs.values())

    # {
    #   責務: [extended: 既存specを保ったまま追加specを載せた新しいRegistryを作る]
    #   処理: [
    #     1: 既存specを同じ順で並べる
    #     2: 追加specを末尾へ並べる
    #     3: 重複があれば新しいRegistryの生成で拒否する
    #   ]
    #   引数: [self: 元のRegistry, specs: 追加するspec]
    #   戻り値: [ParameterRegistry: 追加後の新しいRegistry]
    # }
    def extended(self, *specs: ParameterSpec) -> ParameterRegistry:
        return ParameterRegistry([*self.specs(), *specs])


# {
#   責務: [default_parameter_registry: 既存のcfg / steps / resolution / samplerの共通Registryを作る]
#   処理: [1: 既存の宣言どおりの4項目を登録したRegistryを作る]
#   引数: [なし: 固定の既定specを使う]
#   戻り値: [ParameterRegistry: 共通の既定Registry]
# }
def default_parameter_registry() -> ParameterRegistry:
    return ParameterRegistry(
        [
            ParameterSpec("cfg", "number", 0.0, 50.0),
            ParameterSpec("steps", "integer", 1, 150),
            ParameterSpec("resolution", "resolution", strategies=("fixed", "candidate")),
            ParameterSpec("sampler", "text", strategies=("fixed", "candidate")),
        ]
    )


# {
#   責務: [candidate_values: candidate設定から空でないlistを取り出す]
#   処理: [
#     1: valuesがlist相当か確認する
#     2: 空でないことを確認する
#     3: 候補の並びを返す
#   ]
#   引数: [config: candidate設定のmapping, name: エラー表示用のパラメータ名]
#   戻り値: [Sequence[Any]: 候補値の並び]
#   エラー: [ValueError: 候補が空、またはlist相当でない場合]
# }
def candidate_values(config: Mapping[str, Any], name: str) -> Sequence[Any]:
    values = config.get("values")
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence) or not values:
        raise ValueError(f"{name} candidates must be a non-empty list")
    return values


# {
#   責務: [validate_resolution: 解像度候補のwidth / heightを検証する]
#   処理: [
#     1: widthとheightがmapping内にあるか確認する
#     2: 各寸法が8の倍数で64〜4096か確認する
#     3: 検証済みのwidth / heightを返す
#   ]
#   引数: [value: width / heightを持つmapping]
#   戻り値: [dict[str, int]: 検証済みの解像度]
#   エラー: [ValueError: 形式または寸法が不正な場合]
# }
def validate_resolution(value: Any) -> dict[str, int]:
    if not isinstance(value, Mapping):
        raise ValueError("resolution value must contain width and height")
    return {
        "width": _dimension(value.get("width"), "width"),
        "height": _dimension(value.get("height"), "height"),
    }


# {
#   責務: [_dimension: 1つの寸法値が8の倍数で範囲内か検証する]
#   処理: [1: 整数であることを確認する / 2: 64〜4096かつ8の倍数か確認する]
#   引数: [value: 検証する寸法, name: エラー表示用の名前]
#   戻り値: [int: 検証済みの寸法]
#   エラー: [ValueError: 寸法が不正な場合]
# }
def _dimension(value: Any, name: str) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 64 <= value <= 4096
        or value % 8
    ):
        raise ValueError(f"{name} must be a multiple of 8 between 64 and 4096")
    return value


# {
#   責務: [validate_options: 候補・範囲の宣言をspecの型に合わせて検証する]
#   処理: [
#     1: 設定がmappingでなければ何もしない（後段で型エラーにする）
#     2: 型ごとの範囲・候補検証を行う
#   ]
#   引数: [spec: 対象のspec, config: 1件分の設定mapping]
#   戻り値: [None: 問題が無ければ何も返さない]
#   エラー: [ValueError: 範囲や候補が不正な場合]
# }
def validate_options(spec: ParameterSpec, config: Any) -> None:
    if not isinstance(config, Mapping):
        return
    if spec.value_type == "number":
        _validate_number_options(spec, config)
    elif spec.value_type == "integer":
        _validate_integer_options(spec, config)
    elif spec.value_type == "text" and config.get("mode") == "candidate":
        for candidate in candidate_values(config, spec.name):
            if not isinstance(candidate, str) or not candidate.strip():
                raise ValueError(f"{spec.name} candidates must contain non-empty text")
    elif spec.value_type == "resolution" and config.get("mode") == "candidate":
        for candidate in candidate_values(config, spec.name):
            validate_resolution(candidate)


# {
#   責務: [_validate_number_options: number型の範囲と候補を検証する]
#   処理: [
#     1: rangeなら両端を検証し、下限が上限を超えないか確認する
#     2: candidateなら各候補を検証する
#   ]
#   引数: [spec: number型のspec, config: 設定mapping]
#   戻り値: [None: 問題が無ければ何も返さない]
#   エラー: [ValueError: 範囲や候補が不正な場合]
# }
def _validate_number_options(spec: ParameterSpec, config: Mapping[str, Any]) -> None:
    if config.get("mode") == "range":
        options = (config.get("min"), config.get("max"))
        _validate_numeric_values(options, spec)
        if options[0] > options[1]:
            raise ValueError(f"{spec.name} range minimum exceeds maximum")
    if config.get("mode") == "candidate":
        for value in candidate_values(config, spec.name):
            _validate_numeric_values((value,), spec)


# {
#   責務: [_validate_numeric_values: number型の値が有限かつ範囲内か検証する]
#   処理: [
#     1: 値がbool以外の数値か確認する
#     2: 有限値か確認する
#     3: spec範囲に入るか確認する
#   ]
#   引数: [values: 検証する値の並び, spec: 範囲を持つspec]
#   戻り値: [None: 問題が無ければ何も返さない]
#   エラー: [ValueError: 数値・有限性・範囲のいずれかが不正な場合]
# }
def _validate_numeric_values(values: Sequence[Any], spec: ParameterSpec) -> None:
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{spec.name} range values must be finite numbers")
        try:
            finite = math.isfinite(value)
        except OverflowError:
            finite = False
        if not finite or not spec.minimum <= value <= spec.maximum:
            raise ValueError(
                f"{spec.name} values must be finite numbers between {spec.minimum} and {spec.maximum}"
            )


# {
#   責務: [_validate_integer_options: integer型の範囲と候補を検証する]
#   処理: [
#     1: rangeなら両端が整数で範囲内か確認し、下限が上限を超えないか確認する
#     2: candidateなら各候補が範囲内の整数か確認する
#   ]
#   引数: [spec: integer型のspec, config: 設定mapping]
#   戻り値: [None: 問題が無ければ何も返さない]
#   エラー: [ValueError: 範囲や候補が不正な場合]
# }
def _validate_integer_options(spec: ParameterSpec, config: Mapping[str, Any]) -> None:
    if config.get("mode") == "range":
        options = (config.get("min"), config.get("max"))
        for value in options:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{spec.name} range endpoints must be integers")
        if (
            not spec.minimum <= options[0] <= spec.maximum
            or not spec.minimum <= options[1] <= spec.maximum
        ):
            raise ValueError(
                f"{spec.name} range endpoints must be between {spec.minimum} and {spec.maximum}"
            )
        if options[0] > options[1]:
            raise ValueError(f"{spec.name} range minimum exceeds maximum")
    if config.get("mode") == "candidate":
        for value in candidate_values(config, spec.name):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not spec.minimum <= value <= spec.maximum
            ):
                raise ValueError(
                    f"{spec.name} candidates must be integers between {spec.minimum} and {spec.maximum}"
                )


# {
#   責務: [select_scalar: 設定のmodeに対応するstrategyで1つの値を選ぶ]
#   処理: [
#     1: 設定がmappingか確認する
#     2: modeがspecで許可されたstrategyか確認する
#     3: fixed / range / candidate のstrategyで値を選ぶ
#   ]
#   引数: [
#     spec: 対象のspec,
#     config: 1件分の設定mapping,
#     rng: 乱数源（random.Random互換）
#   ]
#   戻り値: [Any: strategyが選んだ未検証の値]
#   エラー: [ValueError: 設定の形式が不正、またはmodeが許可されていない場合]
# }
def select_scalar(spec: ParameterSpec, config: Any, rng: Any) -> Any:
    if not isinstance(config, Mapping):
        raise ValueError(f"{spec.name} configuration must be an object")
    mode = config.get("mode")
    if mode not in spec.strategies:
        raise ValueError(f"{spec.name} mode must be one of: {', '.join(spec.strategies)}")
    if mode == "fixed":
        return config.get("value")
    if mode == "range":
        return _select_range(spec, config, rng)
    return rng.choice(candidate_values(config, spec.name))


# {
#   責務: [_select_range: 範囲設定から乱数で1つの値を選ぶ]
#   処理: [
#     1: 両端がbool以外か確認する
#     2: 両端が整数なら整数の乱数、それ以外なら実数の乱数を使う
#     3: 下限が上限を超えないか確認する
#   ]
#   引数: [spec: 対象のspec, config: range設定, rng: 乱数源]
#   戻り値: [Any: 範囲内で選んだ値]
#   エラー: [ValueError: 両端が不正、または下限が上限を超える場合]
# }
def _select_range(spec: ParameterSpec, config: Mapping[str, Any], rng: Any) -> Any:
    lower = config.get("min")
    upper = config.get("max")
    if isinstance(lower, bool) or isinstance(upper, bool):
        raise ValueError(f"{spec.name} range endpoints are invalid")
    if isinstance(lower, int) and isinstance(upper, int):
        if lower > upper:
            raise ValueError(f"{spec.name} range minimum exceeds maximum")
        return rng.randint(lower, upper)
    if not all(isinstance(item, (int, float)) and math.isfinite(item) for item in (lower, upper)):
        raise ValueError(f"{spec.name} range endpoints must be finite numbers")
    if lower > upper:
        raise ValueError(f"{spec.name} range minimum exceeds maximum")
    return rng.uniform(float(lower), float(upper))
