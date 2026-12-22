"""データ（mapping）からパラメータ仕様を作るスキーマ駆動の純粋な変換モジュール。

種類ごとの必須項目と生成関数は SpecKind の表で与える。新しい種類は表へ1件足すだけで扱え、
本モジュールの検証・変換の本体は変更しない。
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from .parameter_registry import ParameterRegistry
from .parameter_spec import (
    CandidateSpec,
    ChoiceSpec,
    FixedSpec,
    IntegerRangeSpec,
    NumericRangeSpec,
    ParameterSpec,
)

# 仕様データで常に必要な共通キー
_COMMON_KEYS = frozenset({"kind", "name"})


# {
#   責務: [_require_mapping: 仕様データが mapping であることを確認する]
#   処理: [1: mapping でなければ ValueError にする / 2: 同じ mapping を返す]
#   引数: [data: 検査する仕様データ]
#   戻り値: [Mapping[str, Any]: 検査済みの仕様データ]
#   エラー: [ValueError: mapping でない場合]
# }
def _require_mapping(data: object) -> Mapping[str, Any]:
    if not isinstance(data, Mapping):
        raise ValueError(f"パラメータ仕様データは mapping である必要があります: {data!r}")
    return data


# {
#   責務: [_require_name: 仕様データの名前が空でない文字列かを確認して返す]
#   処理: [1: name が文字列で空でないか確認する / 2: 問題が無ければ名前を返す]
#   引数: [data: 検査する仕様データ]
#   戻り値: [str: パラメータ名]
#   エラー: [ValueError: name が無い、文字列でない、または空の場合]
# }
def _require_name(data: Mapping[str, Any]) -> str:
    name = data.get("name")
    if not isinstance(name, str) or name == "":
        raise ValueError(f"パラメータ名は空でない文字列である必要があります: {name!r}")
    return name


# {
#   責務: [_check_keys: 仕様データのキー集合が種類の必須項目と過不足なく一致するかを確認する]
#   処理: [
#     1: 必須項目が欠けていないか確認する
#     2: 共通キーと必須項目以外の余分なキーが無いか確認する
#   ]
#   引数: [data: 検査する仕様データ, required: 種類ごとの必須項目の集合]
#   戻り値: [None: 整合時は何も返さない]
#   エラー: [ValueError: 必須項目の欠落、または未知のキーがある場合]
# }
def _check_keys(data: Mapping[str, Any], required: frozenset[str]) -> None:
    name = _require_name(data)
    missing = sorted((_COMMON_KEYS | required) - set(data.keys()))
    if missing:
        raise ValueError(f"{name} に必須項目がありません: {missing}")
    unknown = sorted(set(data.keys()) - (_COMMON_KEYS | required))
    if unknown:
        raise ValueError(f"{name} に未知の項目があります: {unknown}")


# {
#   責務: [_as_tuple: 候補・選択肢の列を、文字列や mapping を除いた tuple にする]
#   処理: [1: list または tuple 以外は拒否する（文字列の分解を防ぐ） / 2: tuple に変換して返す]
#   引数: [name: パラメータ名（エラー表示用）, field: 項目名, value: 変換する値]
#   戻り値: [tuple: 変換後の要素列]
#   エラー: [ValueError: list または tuple でない場合]
# }
def _as_tuple(name: str, field: str, value: object) -> tuple:
    if not isinstance(value, (list, tuple)):
        raise ValueError(f"{name} の {field} は list または tuple である必要があります")
    return tuple(value)


# {
#   責務: [_build_fixed: 固定値の仕様を作る]
#   処理: [1: 値をそのまま FixedSpec に渡して生成する]
#   引数: [name: パラメータ名, data: 検査済みの仕様データ]
#   戻り値: [ParameterSpec: 固定値の仕様]
# }
def _build_fixed(name: str, data: Mapping[str, Any]) -> ParameterSpec:
    return FixedSpec(name=name, value=data["value"])


# {
#   責務: [_build_number_range: 数値範囲の仕様を作る]
#   処理: [1: 下限・上限・既定値を NumericRangeSpec に渡して生成する（整合性検証は仕様側）]
#   引数: [name: パラメータ名, data: 検査済みの仕様データ]
#   戻り値: [ParameterSpec: 数値範囲の仕様]
# }
def _build_number_range(name: str, data: Mapping[str, Any]) -> ParameterSpec:
    return NumericRangeSpec(
        name=name,
        minimum=data["minimum"],
        maximum=data["maximum"],
        default=data["default"],
    )


# {
#   責務: [_build_integer_range: 整数範囲の仕様を作る]
#   処理: [1: 下限・上限・既定値を IntegerRangeSpec に渡して生成する（整数以外は仕様側で拒否）]
#   引数: [name: パラメータ名, data: 検査済みの仕様データ]
#   戻り値: [ParameterSpec: 整数範囲の仕様]
# }
def _build_integer_range(name: str, data: Mapping[str, Any]) -> ParameterSpec:
    return IntegerRangeSpec(
        name=name,
        minimum=data["minimum"],
        maximum=data["maximum"],
        default=data["default"],
    )


# {
#   責務: [_build_candidate: 候補集合の仕様を作る]
#   処理: [1: 候補列を tuple にする / 2: CandidateSpec に渡して生成する（空・重複は仕様側で拒否）]
#   引数: [name: パラメータ名, data: 検査済みの仕様データ]
#   戻り値: [ParameterSpec: 候補集合の仕様]
#   エラー: [ValueError: candidates が list または tuple でない場合]
# }
def _build_candidate(name: str, data: Mapping[str, Any]) -> ParameterSpec:
    return CandidateSpec(name=name, candidates=_as_tuple(name, "candidates", data["candidates"]))


# {
#   責務: [_build_choice: 文字列の選択肢の仕様を作る]
#   処理: [1: 選択肢列を tuple にする / 2: ChoiceSpec に渡して生成する（既定値の整合性は仕様側）]
#   引数: [name: パラメータ名, data: 検査済みの仕様データ]
#   戻り値: [ParameterSpec: 選択肢の仕様]
#   エラー: [ValueError: choices が list または tuple でない場合]
# }
def _build_choice(name: str, data: Mapping[str, Any]) -> ParameterSpec:
    return ChoiceSpec(
        name=name,
        choices=_as_tuple(name, "choices", data["choices"]),
        default=data["default"],
    )


# {
#   責務: [SpecKind: 仕様データの1種類について必須項目と生成関数を束ねる]
#   フィールド: [
#     required: 共通キー以外に必要な項目名の集合,
#     build: 検査済みの仕様データからParameterSpecを作る関数
#   ]
#   処理: [1: 必須項目で仕様データを検査する / 2: build で仕様を生成する]
# }
@dataclass(frozen=True)
class SpecKind:
    required: frozenset[str]
    build: Callable[[str, Mapping[str, Any]], ParameterSpec]


# 標準で扱う仕様の種類。読み取り専用の表として公開する（追加は呼び出し側で新しい表を作る）
DEFAULT_SPEC_KINDS: Mapping[str, SpecKind] = MappingProxyType(
    {
        "fixed": SpecKind(required=frozenset({"value"}), build=_build_fixed),
        "number_range": SpecKind(
            required=frozenset({"minimum", "maximum", "default"}),
            build=_build_number_range,
        ),
        "integer_range": SpecKind(
            required=frozenset({"minimum", "maximum", "default"}),
            build=_build_integer_range,
        ),
        "candidate": SpecKind(required=frozenset({"candidates"}), build=_build_candidate),
        "choice": SpecKind(required=frozenset({"choices", "default"}), build=_build_choice),
    }
)


# {
#   責務: [build_spec: 1件の仕様データを種類の表に従って検証し、ParameterSpecへ変換する]
#   処理: [
#     1: 仕様データが mapping で、名前が空でない文字列か確認する
#     2: kind が表にあるか確認する
#     3: 必須項目の欠落と未知の項目が無いか確認する
#     4: 種類の生成関数で ParameterSpec を作る（値の整合性は仕様側で検証する）
#   ]
#   引数: [data: 1件の仕様データ, kinds: 種類名から SpecKind への表]
#   戻り値: [ParameterSpec: 検証済みのパラメータ仕様]
#   エラー: [ValueError: 形式が不正、種類が未知、項目の過不足、または値が仕様に合わない場合]
# }
def build_spec(
    data: Mapping[str, Any],
    kinds: Mapping[str, SpecKind] = DEFAULT_SPEC_KINDS,
) -> ParameterSpec:
    checked = _require_mapping(data)
    name = _require_name(checked)
    kind_name = checked.get("kind")
    if not isinstance(kind_name, str) or kind_name not in kinds:
        raise ValueError(f"{name} の kind が未知です: {kind_name!r}")
    kind = kinds[kind_name]
    _check_keys(checked, kind.required)
    return kind.build(name, checked)


# {
#   責務: [registry_from_data: 仕様データの列から名前が一意な登録簿を作る]
#   処理: [
#     1: 仕様データの列が list または tuple か確認する
#     2: 各要素を build_spec で仕様にして登録簿へ順に登録する（同名は register で拒否）
#   ]
#   引数: [items: 仕様データの列, kinds: 種類名から SpecKind への表]
#   戻り値: [ParameterRegistry: 登録順に仕様を持つ登録簿]
#   エラー: [ValueError: 列の形式が不正、要素が不正、またはパラメータ名が重複する場合]
# }
def registry_from_data(
    items: Sequence[Mapping[str, Any]],
    kinds: Mapping[str, SpecKind] = DEFAULT_SPEC_KINDS,
) -> ParameterRegistry:
    if not isinstance(items, (list, tuple)):
        raise ValueError("パラメータ仕様の列は list または tuple である必要があります")
    registry = ParameterRegistry()
    for item in items:
        registry = registry.register(build_spec(item, kinds))
    return registry
