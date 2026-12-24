"""CLI shell の機械可読な結果envelope（成功/失敗の構造）を作る純粋関数群。"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

# 引数の誤り・未知のコマンド（終了コード2）
ERROR_INVALID_ARGUMENT = "INVALID_ARGUMENT"
ERROR_UNKNOWN_COMMAND = "UNKNOWN_COMMAND"
# バックエンド不在・内部失敗（終了コード1）
ERROR_BACKEND_UNAVAILABLE = "BACKEND_UNAVAILABLE"
ERROR_INTERNAL = "INTERNAL_ERROR"

_USAGE_ERROR_CODES = frozenset({ERROR_INVALID_ARGUMENT, ERROR_UNKNOWN_COMMAND})


# {
# 責務: [ CliError: CLI shell 内で発生する、コードとメッセージを持つ失敗を表す例外 ]
# フィールド: [ code: エラーコード, message: 利用者向けの説明 ]
# 処理: [ 1: 例外メッセージとしてmessageを保持する, 2: codeを属性として保持する ]
# 引数: [ code: エラーコード, message: 利用者向けの説明 ]
# 戻り値: [ なし ]
# }
class CliError(Exception):
    # {
    # 責務: [ __init__: コードとメッセージを保持する ]
    # 処理: [ 1: 例外メッセージへmessageを渡す, 2: codeとmessageを属性へ保持する ]
    # 引数: [ code: エラーコード, message: 利用者向けの説明 ]
    # 戻り値: [ None ]
    # }
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        # エラーコード（ERROR_* のいずれか）
        self.code = code
        # 利用者向けの説明
        self.message = message


# {
# 責務: [ build_success: 成功時の機械可読な結果envelopeを作る ]
# 処理: [ 1: ok=trueと呼び出したコマンド名を設定する, 2: data・warnings・artifactsを配列/値として入れる ]
# 引数: [ command: コマンド名, data: 結果データ, warnings: 警告文字列の列, artifacts: 生成物の参照の列 ]
# 戻り値: [ envelope: ok/command/data/warnings/artifactsを持つdict ]
# }
def build_success(
    command: str,
    data: Any = None,
    warnings: Iterable[str] = (),
    artifacts: Iterable[Any] = (),
) -> dict[str, Any]:
    return {
        "ok": True,
        "command": command,
        "data": data,
        "warnings": list(warnings),
        "artifacts": list(artifacts),
    }


# {
# 責務: [ build_failure: 失敗時の機械可読な結果envelopeを作る ]
# 処理: [ 1: ok=falseと呼び出したコマンド名を設定する, 2: error に code と message を入れる, 3: 警告があれば含める ]
# 引数: [ command: コマンド名（不明な時は空文字）, code: エラーコード, message: 利用者向けの説明, warnings: 警告文字列の列 ]
# 戻り値: [ envelope: ok/command/error/warningsを持つdict ]
# 補足: [ 失敗時は data と artifacts を含めない。agentは error.code で分岐する ]
# }
def build_failure(
    command: str,
    code: str,
    message: str,
    warnings: Iterable[str] = (),
) -> dict[str, Any]:
    return {
        "ok": False,
        "command": command,
        "error": {"code": code, "message": message},
        "warnings": list(warnings),
    }


# {
# 責務: [ envelope_from_error: CliErrorを失敗envelopeへ変換する ]
# 処理: [ 1: CliErrorのcodeとmessageを取り出す, 2: build_failureで失敗envelopeを作る ]
# 引数: [ command: コマンド名, error: 発生した CliError ]
# 戻り値: [ envelope: 失敗envelope ]
# }
def envelope_from_error(command: str, error: CliError) -> dict[str, Any]:
    return build_failure(command, error.code, error.message)


# {
# 責務: [ to_json_text: envelopeを1行のJSON文字列にする（stdoutへ単独で出せる形） ]
# 処理: [ 1: 日本語を\\uエスケープせずにUTF-8の文字として出す, 2: キーを安定した順序で並べる ]
# 引数: [ envelope: build_* が作った結果dict ]
# 戻り値: [ text: JSON文字列（改行なし） ]
# エラー: [ TypeError: JSONにできない値が含まれる時 ]
# }
def to_json_text(envelope: Mapping[str, Any]) -> str:
    return json.dumps(envelope, ensure_ascii=False, sort_keys=True)


# {
# 責務: [ exit_code_for: envelopeの内容から終了コードを決める ]
# 処理: [ 1: okがtrueなら0を返す, 2: 引数・未知コマンドのエラーなら2を返す, 3: それ以外の失敗は1を返す ]
# 引数: [ envelope: build_* が作った結果dict ]
# 戻り値: [ code: 終了コード（0/1/2） ]
# }
def exit_code_for(envelope: Mapping[str, Any]) -> int:
    if envelope.get("ok") is True:
        return 0
    error = envelope.get("error")
    if isinstance(error, Mapping) and error.get("code") in _USAGE_ERROR_CODES:
        return 2
    return 1
