"""Hard-case 純粋ロジックの入力検証ヘルパー。

外部I/Oを行わず、値の型・範囲だけを検証する。検証に失敗した場合は ValueError を送出する。
"""

from __future__ import annotations

import math


# {
#   責務: [require_text: 空でない文字列か検証する]
#   処理: [
#     1: 値が文字列か確認する
#     2: 前後の空白を除いて空でないか確認する
#   ]
#   引数: [name: エラー表示用の項目名, value: 検証する値]
#   戻り値: [value: 検証済みの文字列]
#   エラー: [ValueError: 文字列でない、または空の場合]
# }
def require_text(name: str, value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} は空でない文字列で指定してください")
    return value


# {
#   責務: [require_finite_number: 有限の実数（boolを除く）か検証する]
#   処理: [
#     1: boolでなく int または float か確認する
#     2: NaN と無限大を除外する
#   ]
#   引数: [name: エラー表示用の項目名, value: 検証する値]
#   戻り値: [value: float化した値]
#   エラー: [ValueError: 数値でない、boolである、または有限でない場合]
# }
def require_finite_number(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not math.isfinite(value):
        raise ValueError(f"{name} は有限の数値で指定してください")
    return float(value)


# {
#   責務: [require_unit_interval: 0以上1以下の有限数か検証する]
#   処理: [
#     1: 有限の数値か確認する
#     2: 0以上1以下か確認する
#   ]
#   引数: [name: エラー表示用の項目名, value: 検証する値]
#   戻り値: [value: float化した値]
#   エラー: [ValueError: 数値でない、または範囲外の場合]
# }
def require_unit_interval(name: str, value: object) -> float:
    number = require_finite_number(name, value)
    if not 0.0 <= number <= 1.0:
        raise ValueError(f"{name} は 0 以上 1 以下で指定してください")
    return number


# {
#   責務: [require_non_negative: 0以上の有限数か検証する]
#   処理: [
#     1: 有限の数値か確認する
#     2: 0以上か確認する
#   ]
#   引数: [name: エラー表示用の項目名, value: 検証する値]
#   戻り値: [value: float化した値]
#   エラー: [ValueError: 数値でない、または負の場合]
# }
def require_non_negative(name: str, value: object) -> float:
    number = require_finite_number(name, value)
    if number < 0.0:
        raise ValueError(f"{name} は 0 以上で指定してください")
    return number


# {
#   責務: [require_int_at_least: 下限以上の整数（boolを除く）か検証する]
#   処理: [
#     1: boolでなく int か確認する
#     2: 下限以上か確認する
#   ]
#   引数: [name: エラー表示用の項目名, value: 検証する値, minimum: 許容する最小値]
#   戻り値: [value: 検証済みの整数]
#   エラー: [ValueError: 整数でない、または下限未満の場合]
# }
def require_int_at_least(name: str, value: object, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} は整数で指定してください")
    if value < minimum:
        raise ValueError(f"{name} は {minimum} 以上で指定してください")
    return value
