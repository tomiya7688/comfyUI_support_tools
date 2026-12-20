"""Application-neutral parameter specs: fixed, numeric range, integer range, candidate, choice."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

# 設定mappingに値が無いことを示す内部用の番兵
_MISSING = object()

NumberT = TypeVar("NumberT", int, float)


# {
#   責務: [_lookup_configured: 設定mappingから指定名の値を取り出す]
#   処理: [1: 指定名の値があればそれを返す / 2: 無ければ内部用の番兵を返す]
#   引数: [configuration: 設定mapping, name: 取り出すキー]
#   戻り値: [object: 設定値、または番兵]
# }
def _lookup_configured(configuration: Mapping[str, Any], name: str) -> object:
    return configuration.get(name, _MISSING)


# {
#   責務: [_pick_or_default: 設定値が有効なら採用し、無効または無ければ既定値を返す]
#   処理: [
#     1: 設定値を取り出す
#     2: 設定値が無い、または有効判定で不合格なら既定値を返す
#     3: 有効なら設定値を返す
#   ]
#   引数: [
#     configuration: 設定mapping
#     name: 取り出すキー
#     is_valid: 値が有効かを判定する関数
#     default: 無効または無い時に返す既定値
#   ]
#   戻り値: [object: 採用された値]
# }
def _pick_or_default(
    configuration: Mapping[str, Any],
    name: str,
    is_valid: Callable[[object], bool],
    default: object,
) -> object:
    configured = _lookup_configured(configuration, name)
    if configured is _MISSING or not is_valid(configured):
        return default
    return configured


# {
#   責務: [_pick_or_raise: 設定値が有効な時だけ採用し、それ以外は例外にする]
#   処理: [
#     1: 設定値を取り出す
#     2: 設定値が無い、または有効判定で不合格なら ValueError を送出する
#     3: 有効なら設定値を返す
#   ]
#   引数: [
#     configuration: 設定mapping
#     name: 取り出すキー
#     is_valid: 値が有効かを判定する関数
#     message: 失敗時のエラーメッセージ
#   ]
#   戻り値: [object: 採用された値]
#   エラー: [ValueError: 設定値が無い、または有効でない場合]
# }
def _pick_or_raise(
    configuration: Mapping[str, Any],
    name: str,
    is_valid: Callable[[object], bool],
    message: str,
) -> object:
    configured = _lookup_configured(configuration, name)
    if configured is _MISSING or not is_valid(configured):
        raise ValueError(message)
    return configured


# {
#   責務: [_accepts_configured: 設定値が有り（None以外）かつ有効判定に合格するかを判定する]
#   処理: [
#     1: 設定値を取り出し、無い場合と None の場合は偽を返す
#     2: 設定値が有効判定に合格するかを返す
#   ]
#   引数: [configuration: 設定mapping, name: 取り出すキー, is_valid: 値が有効かを判定する関数]
#   戻り値: [bool: 設定値が採用されうる（有効）ならTrue]
# }
def _accepts_configured(
    configuration: Mapping[str, Any],
    name: str,
    is_valid: Callable[[object], bool],
) -> bool:
    configured = _lookup_configured(configuration, name)
    if configured is _MISSING or configured is None:
        return False
    return is_valid(configured)


# {
#   責務: [_is_real_number: 値がboolを除く実数（int / float）かを判定する]
#   処理: [1: boolを除外する / 2: int または float なら真を返す]
#   引数: [value: 判定する値]
#   戻り値: [bool: 実数ならTrue]
# }
def _is_real_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# {
#   責務: [_is_integer: 値がboolを除く整数かを判定する]
#   処理: [1: boolを除外する / 2: int なら真を返す]
#   引数: [value: 判定する値]
#   戻り値: [bool: 整数ならTrue]
# }
def _is_integer(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# {
#   責務: [ParameterSpec: パラメータ1件の解決と検証の共通契約を表す抽象基底]
#   フィールド: [name: 設定mappingで使うパラメータ名]
#   処理: [
#     1: 設定mappingから確定値を解決する
#     2: 値が仕様に合うか検証する
#   ]
# }
@dataclass(frozen=True)
class ParameterSpec(ABC):
    name: str

    # {
    #   責務: [resolve: 設定mappingからこのパラメータの確定値を求める]
    #   処理: [実装クラスの解決戦略へ委譲する]
    #   引数: [self: parameter spec, configuration: 設定mapping]
    #   戻り値: [Any: 確定値]
    #   エラー: [ValueError: 解決戦略で有効な値を得られない場合]
    # }
    @abstractmethod
    def resolve(self, configuration: Mapping[str, Any]) -> Any:
        raise NotImplementedError

    # {
    #   責務: [validate_value: 値がこの仕様に合うかを検証する]
    #   処理: [実装クラスの検証規則で判定し、不合格なら例外を送出する]
    #   引数: [self: parameter spec, value: 検証する値]
    #   戻り値: [None: 合格時は何も返さない]
    #   エラー: [ValueError: 仕様に合わない値の場合]
    # }
    @abstractmethod
    def validate_value(self, value: object) -> None:
        raise NotImplementedError

    # {
    #   責務: [accepts: 設定mappingの値がこの仕様で採用されるか（既定値への退避ではなく設定由来か）を判定する]
    #   処理: [実装クラスの判定規則へ委譲する（設定値が有り、None以外で、有効判定に合格する場合だけ真）]
    #   引数: [self: parameter spec, configuration: 設定mapping]
    #   戻り値: [bool: 設定値が採用される場合はTrue、既定値になる場合はFalse]
    # }
    @abstractmethod
    def accepts(self, configuration: Mapping[str, Any]) -> bool:
        raise NotImplementedError


# {
#   責務: [FixedSpec: 設定に関係なく常に同じ値を返す固定パラメータを表す]
#   フィールド: [name: パラメータ名, value: 固定値]
#   処理: [1: 設定mappingを見ずに固定値を返す / 2: 固定値との一致だけを検証する]
# }
@dataclass(frozen=True)
class FixedSpec(ParameterSpec):
    value: Any

    # {
    #   責務: [resolve: 固定値を返す]
    #   処理: [1: 設定mappingは参照せず固定値を返す]
    #   引数: [self: fixed spec, configuration: 設定mapping（未使用）]
    #   戻り値: [Any: 固定値]
    # }
    def resolve(self, configuration: Mapping[str, Any]) -> Any:
        return self.value

    # {
    #   責務: [accepts: 固定値は設定由来ではないため常に採用されないと判定する]
    #   処理: [1: 設定mappingは参照せず偽を返す]
    #   引数: [self: fixed spec, configuration: 設定mapping（未使用）]
    #   戻り値: [bool: 常にFalse]
    # }
    def accepts(self, configuration: Mapping[str, Any]) -> bool:
        return False

    # {
    #   責務: [validate_value: 値が固定値と一致するかを検証する]
    #   処理: [1: 固定値と等しければ合格とする / 2: 異なれば ValueError にする]
    #   引数: [self: fixed spec, value: 検証する値]
    #   戻り値: [None: 合格時は何も返さない]
    #   エラー: [ValueError: 固定値と一致しない場合]
    # }
    def validate_value(self, value: object) -> None:
        if value != self.value:
            raise ValueError(f"{self.name} must be {self.value!r}")


# {
#   責務: [NumericRangeSpec: 数値の範囲内で設定値を採用し、無ければ既定値を返す仕様を表す]
#   フィールド: [name: パラメータ名, minimum: 下限（含む）, maximum: 上限（含む）, default: 既定値]
#   処理: [
#     1: 生成時に下限が上限以下であることと既定値が範囲内であることを確認する
#     2: resolveで設定値が範囲内の数値ならそれを、無効なら既定値を返す
#   ]
#   エラー: [ValueError: 下限が上限より大きい、または既定値が範囲外の場合]
# }
@dataclass(frozen=True)
class NumericRangeSpec(ParameterSpec, Generic[NumberT]):
    minimum: NumberT
    maximum: NumberT
    default: NumberT

    # {
    #   責務: [__post_init__: 生成直後に範囲定義の整合性を検証する]
    #   処理: [1: 下限と上限の大小を確認する / 2: 既定値を検証する]
    #   引数: [self: range spec]
    #   戻り値: [None: 整合時は何も返さない]
    #   エラー: [ValueError: 下限が上限より大きい、または既定値が無効な場合]
    # }
    def __post_init__(self) -> None:
        if not self._accepts_type(self.minimum) or not self._accepts_type(self.maximum):
            raise ValueError(f"{self.name} bounds must be valid numbers")
        if self.minimum > self.maximum:
            raise ValueError(f"{self.name} minimum must be <= maximum")
        self.validate_value(self.default)

    # {
    #   責務: [_accepts_type: 値の型が本仕様で許される数値型かを判定する]
    #   処理: [1: 実数型（bool除外）なら真を返す]
    #   引数: [self: range spec, value: 判定する値]
    #   戻り値: [bool: 型が許されるならTrue]
    # }
    def _accepts_type(self, value: object) -> bool:
        return _is_real_number(value)

    # {
    #   責務: [_is_valid: 値が型と範囲の両方を満たすかを判定する]
    #   処理: [1: 型が許されるか確認する / 2: 下限以上上限以下かを確認する]
    #   引数: [self: range spec, value: 判定する値]
    #   戻り値: [bool: 有効ならTrue]
    # }
    def _is_valid(self, value: object) -> bool:
        return self._accepts_type(value) and self.minimum <= value <= self.maximum

    # {
    #   責務: [resolve: 設定値を範囲内で採用し、無効または無ければ既定値を返す]
    #   処理: [1: 設定値が有効なら採用する / 2: 無効または無ければ既定値を返す]
    #   引数: [self: range spec, configuration: 設定mapping]
    #   戻り値: [NumberT: 確定した数値]
    # }
    def resolve(self, configuration: Mapping[str, Any]) -> NumberT:
        return _pick_or_default(configuration, self.name, self._is_valid, self.default)

    # {
    #   責務: [accepts: 設定値が型と範囲の両方に合い採用されるかを判定する]
    #   処理: [1: 設定値が有り None 以外かつ有効なら真を返す / 2: それ以外は偽を返す]
    #   引数: [self: range spec, configuration: 設定mapping]
    #   戻り値: [bool: 設定値が採用される場合はTrue]
    # }
    def accepts(self, configuration: Mapping[str, Any]) -> bool:
        return _accepts_configured(configuration, self.name, self._is_valid)

    # {
    #   責務: [validate_value: 値が型と範囲の両方に合うかを検証する]
    #   処理: [1: 有効なら何もしない / 2: 無効なら ValueError にする]
    #   引数: [self: range spec, value: 検証する値]
    #   戻り値: [None: 合格時は何も返さない]
    #   エラー: [ValueError: 型が不正、または範囲外の場合]
    # }
    def validate_value(self, value: object) -> None:
        if not self._is_valid(value):
            raise ValueError(f"{self.name} must be in [{self.minimum}, {self.maximum}]: {value!r}")


# {
#   責務: [IntegerRangeSpec: 整数だけを範囲内で扱う数値範囲仕様を表す]
#   フィールド: [name: パラメータ名, minimum: 下限（含む）, maximum: 上限（含む）, default: 既定の整数値]
#   処理: [1: float や bool を拒否する / 2: 範囲内の整数だけを採用する]
#   エラー: [ValueError: 下限が上限より大きい、既定値が整数でない、または範囲外の場合]
# }
@dataclass(frozen=True)
class IntegerRangeSpec(NumericRangeSpec[int]):
    # {
    #   責務: [_accepts_type: 値がbool以外の整数かを判定する]
    #   処理: [1: boolを除外し、intなら真を返す]
    #   引数: [self: integer range spec, value: 判定する値]
    #   戻り値: [bool: 整数ならTrue]
    # }
    def _accepts_type(self, value: object) -> bool:
        return _is_integer(value)


# {
#   責務: [CandidateSpec: 候補集合の中から設定値を選び、外れた値を拒否する仕様を表す]
#   フィールド: [name: パラメータ名, candidates: 許される候補値の tuple]
#   処理: [
#     1: 生成時に候補が空でなく重複が無いことを確認する
#     2: resolveで設定値が候補に含まれていればそれを返す
#     3: 含まれなければ ValueError にする
#   ]
#   エラー: [ValueError: 候補が空・重複あり、または設定値が候補外の場合]
# }
@dataclass(frozen=True)
class CandidateSpec(ParameterSpec):
    candidates: tuple

    # {
    #   責務: [__post_init__: 候補定義の整合性を検証する]
    #   処理: [1: 候補が空でないか確認する / 2: 候補に重複が無いか確認する]
    #   引数: [self: candidate spec]
    #   戻り値: [None: 整合時は何も返さない]
    #   エラー: [ValueError: 候補が空、または重複がある場合]
    # }
    def __post_init__(self) -> None:
        if len(self.candidates) == 0:
            raise ValueError(f"{self.name} candidates must not be empty")
        # 候補が hash 不可能な値（list 等）でも扱えるよう、set ではなく線形比較で重複を調べる
        for index, candidate in enumerate(self.candidates):
            if any(candidate == earlier for earlier in self.candidates[:index]):
                raise ValueError(f"{self.name} candidates must not contain duplicates")

    # {
    #   責務: [_is_candidate: 値が候補のいずれかと型も含めて一致するかを判定する]
    #   処理: [1: 候補ごとに型が同じで値も等しいものがあるか確認する（boolと整数の混同を防ぐ）]
    #   引数: [self: candidate spec, value: 判定する値]
    #   戻り値: [bool: 型と値が一致する候補があればTrue]
    # }
    def _is_candidate(self, value: object) -> bool:
        return any(
            type(value) is type(candidate) and value == candidate for candidate in self.candidates
        )

    # {
    #   責務: [resolve: 設定値が候補に含まれる時だけそれを返す]
    #   処理: [1: 設定値が型も含めて候補と一致すれば返す / 2: 候補外・型不一致・無ければ ValueError にする]
    #   引数: [self: candidate spec, configuration: 設定mapping]
    #   戻り値: [Any: 候補の中から選ばれた値]
    #   エラー: [ValueError: 設定値が無い、または候補に含まれない場合]
    # }
    def resolve(self, configuration: Mapping[str, Any]) -> Any:
        return _pick_or_raise(
            configuration,
            self.name,
            self._is_candidate,
            f"{self.name} must be one of {self.candidates!r}",
        )

    # {
    #   責務: [accepts: 設定値が候補のいずれかと一致し採用されるかを判定する]
    #   処理: [1: 設定値が有り None 以外かつ候補に一致すれば真を返す / 2: それ以外は偽を返す]
    #   引数: [self: candidate spec, configuration: 設定mapping]
    #   戻り値: [bool: 設定値が採用される場合はTrue]
    # }
    def accepts(self, configuration: Mapping[str, Any]) -> bool:
        return _accepts_configured(configuration, self.name, self._is_candidate)

    # {
    #   責務: [validate_value: 値が候補に含まれるかを検証する]
    #   処理: [1: 候補に含まれれば合格 / 2: 含まれなければ ValueError にする]
    #   引数: [self: candidate spec, value: 検証する値]
    #   戻り値: [None: 合格時は何も返さない]
    #   エラー: [ValueError: 候補に含まれない場合]
    # }
    def validate_value(self, value: object) -> None:
        if not self._is_candidate(value):
            raise ValueError(f"{self.name} must be one of {self.candidates!r}: {value!r}")


# {
#   責務: [ChoiceSpec: 文字列の選択肢から設定値を採用し、無ければ既定値を返す仕様を表す]
#   フィールド: [name: パラメータ名, choices: 許される文字列の tuple, default: 既定の選択肢]
#   処理: [
#     1: 生成時に選択肢が文字列のみで空でなく、既定値が選択肢に含まれることを確認する
#     2: resolveで設定値が選択肢に含まれればそれを、無ければ既定値を返す
#   ]
#   エラー: [ValueError: 選択肢が不正、または既定値が選択肢外の場合]
# }
@dataclass(frozen=True)
class ChoiceSpec(ParameterSpec):
    choices: tuple
    default: str

    # {
    #   責務: [__post_init__: 選択肢定義と既定値の整合性を検証する]
    #   処理: [1: 選択肢が空でなく全て文字列か確認する / 2: 既定値が選択肢に含まれるか確認する]
    #   引数: [self: choice spec]
    #   戻り値: [None: 整合時は何も返さない]
    #   エラー: [ValueError: 選択肢が不正、または既定値が選択肢外の場合]
    # }
    def __post_init__(self) -> None:
        if len(self.choices) == 0 or not all(isinstance(item, str) for item in self.choices):
            raise ValueError(f"{self.name} choices must be a non-empty tuple of strings")
        if self.default not in self.choices:
            raise ValueError(f"{self.name} default must be one of {self.choices!r}")

    # {
    #   責務: [_is_choice: 値が文字列の選択肢に含まれるかを判定する]
    #   処理: [1: 文字列型か確認する / 2: 選択肢に含まれるか確認する]
    #   引数: [self: choice spec, value: 判定する値]
    #   戻り値: [bool: 選択肢に含まれるならTrue]
    # }
    def _is_choice(self, value: object) -> bool:
        return isinstance(value, str) and value in self.choices

    # {
    #   責務: [resolve: 設定値が選択肢に含まれれば採用し、無ければ既定値を返す]
    #   処理: [1: 設定値が有効なら採用する / 2: 無効または無ければ既定値を返す]
    #   引数: [self: choice spec, configuration: 設定mapping]
    #   戻り値: [str: 確定した選択肢]
    # }
    def resolve(self, configuration: Mapping[str, Any]) -> str:
        return _pick_or_default(configuration, self.name, self._is_choice, self.default)

    # {
    #   責務: [accepts: 設定値が文字列の選択肢に含まれ採用されるかを判定する]
    #   処理: [1: 設定値が有り None 以外かつ選択肢に含まれれば真を返す / 2: それ以外は偽を返す]
    #   引数: [self: choice spec, configuration: 設定mapping]
    #   戻り値: [bool: 設定値が採用される場合はTrue]
    # }
    def accepts(self, configuration: Mapping[str, Any]) -> bool:
        return _accepts_configured(configuration, self.name, self._is_choice)

    # {
    #   責務: [validate_value: 値が文字列の選択肢に含まれるかを検証する]
    #   処理: [1: 選択肢に含まれれば合格 / 2: 含まれなければ ValueError にする]
    #   引数: [self: choice spec, value: 検証する値]
    #   戻り値: [None: 合格時は何も返さない]
    #   エラー: [ValueError: 選択肢に含まれない場合]
    # }
    def validate_value(self, value: object) -> None:
        if not self._is_choice(value):
            raise ValueError(f"{self.name} must be one of {self.choices!r}: {value!r}")
