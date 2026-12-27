from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass

# 外部Post Processor Adapterの種別。外部実行は行わず、宣言の検証だけに使う
ADAPTER_KINDS: tuple[str, ...] = ("plugin", "exe", "http")
# 入出力の型名として許可する文字列の形式（fullmatchで全体一致を確認する。末尾改行は許可しない）
_TYPE_NAME_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
# タイムアウト秒の上限。これを超える宣言は誤設定として拒否する
MAX_TIMEOUT_SECONDS = 3600.0


# {
#   責務: [AdapterContractError: Adapter宣言が契約に合わないことを表す]
#   フィールド: []
#   処理: [ValueErrorを継承し、呼び出し元が不正な宣言を一括で捕捉できるようにする]
#   補足: [実行時の失敗ではなく、登録前の宣言検証の失敗だけを表す]
# }
class AdapterContractError(ValueError):
    pass


# {
#   責務: [PostProcessorAdapterSpec: 外部Post Processor Adapterの宣言を実行非依存で表す]
#   フィールド: [
#     kind: 種別（plugin / exe / http）,
#     input_type: 入力の型名,
#     output_type: 出力の型名,
#     timeout_seconds: 処理のタイムアウト秒
#   ]
#   処理: [宣言値の検証を通ったものだけを保持する]
#   補足: [外部実行・HTTP通信・プロセス起動は行わない]
# }
@dataclass(frozen=True)
class PostProcessorAdapterSpec:
    kind: str
    input_type: str
    output_type: str
    timeout_seconds: float


# {
#   責務: [validate_adapter_spec: Adapter宣言の各値を検証し、不変の宣言を作る]
#   処理: [1: 種別が許可済みか確認する, 2: 入出力の型名の形式を確認する, 3: タイムアウト秒が有限で正の上限内か確認する, 4: 検証済みの宣言を作る]
#   引数: [kind: 種別, input_type: 入力の型名, output_type: 出力の型名, timeout_seconds: タイムアウト秒]
#   戻り値: [spec: 検証済みのAdapter宣言]
#   エラー: [AdapterContractError: 種別外、型名の形式不正、タイムアウト不正の場合]
# }
def validate_adapter_spec(
    kind: str,
    input_type: str,
    output_type: str,
    timeout_seconds: float,
) -> PostProcessorAdapterSpec:
    if not isinstance(kind, str) or kind not in ADAPTER_KINDS:
        raise AdapterContractError(f"未対応のAdapter種別です: {kind!r}")
    _check_type_name("input_type", input_type)
    _check_type_name("output_type", output_type)
    _check_timeout(timeout_seconds)
    return PostProcessorAdapterSpec(
        kind=kind,
        input_type=input_type,
        output_type=output_type,
        timeout_seconds=float(timeout_seconds),
    )


# {
#   責務: [spec_from_mapping: 設定辞書からAdapter宣言を作り、検証する]
#   処理: [1: 必須キーの有無を確認する, 2: validate_adapter_specへ値を渡す]
#   引数: [values: kind, input_type, output_type, timeout_secondsを持つ辞書]
#   戻り値: [spec: 検証済みのAdapter宣言]
#   エラー: [AdapterContractError: 必須キーが無い場合、または値が契約に合わない場合]
# }
def spec_from_mapping(values: Mapping[str, object]) -> PostProcessorAdapterSpec:
    required = ("kind", "input_type", "output_type", "timeout_seconds")
    missing = [key for key in required if key not in values]
    if missing:
        raise AdapterContractError(f"Adapter宣言に必須キーがありません: {', '.join(missing)}")
    return validate_adapter_spec(
        kind=values["kind"],  # type: ignore[arg-type]
        input_type=values["input_type"],  # type: ignore[arg-type]
        output_type=values["output_type"],  # type: ignore[arg-type]
        timeout_seconds=values["timeout_seconds"],  # type: ignore[arg-type]
    )


# {
#   責務: [_check_type_name: 入出力の型名が許可された形式か確認する]
#   処理: [1: 文字列か確認する, 2: 空でないか確認する, 3: 許可パターンに全体一致するか確認する（末尾改行は不一致）]
#   引数: [field: エラー表示に使う項目名, value: 検査する型名]
#   戻り値: []
#   エラー: [AdapterContractError: 型名として不正な場合]
# }
def _check_type_name(field: str, value: object) -> None:
    if not isinstance(value, str) or not value:
        raise AdapterContractError(f"{field} は空でない文字列で指定してください")
    if _TYPE_NAME_PATTERN.fullmatch(value) is None:
        raise AdapterContractError(f"{field} の形式が不正です: {value!r}")


# {
#   責務: [_check_timeout: タイムアウト秒が有限で正の上限内か確認する]
#   処理: [1: 数値（bool以外）か確認する, 2: 浮動小数に変換し、桁あふれを拒否する, 3: 有限かつ正か確認する, 4: 上限以下か確認する]
#   引数: [timeout_seconds: 検査するタイムアウト秒]
#   戻り値: []
#   エラー: [AdapterContractError: 数値でない、浮動小数にできない巨大値、NaN・無限大、0以下、上限超過の場合]
# }
def _check_timeout(timeout_seconds: object) -> None:
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)):
        raise AdapterContractError("timeout_seconds は数値で指定してください")
    try:
        value = float(timeout_seconds)
    except OverflowError as exc:
        # 巨大な整数は浮動小数にできないため、契約違反の宣言エラーに変換する
        raise AdapterContractError(f"timeout_seconds が大きすぎます: {timeout_seconds!r}") from exc
    if not math.isfinite(value) or value <= 0:
        raise AdapterContractError(
            f"timeout_seconds は有限で正の値にしてください: {timeout_seconds!r}"
        )
    if value > MAX_TIMEOUT_SECONDS:
        raise AdapterContractError(f"timeout_seconds は {MAX_TIMEOUT_SECONDS} 秒以下にしてください")
