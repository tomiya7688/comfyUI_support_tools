"""モデル版情報の比較による更新判定（純粋関数のみ、I/Oとネットワーク取得は含まない）。"""

from __future__ import annotations

import re
from enum import Enum

# 版文字列として認める形式: 任意の先頭「v」と、ドットで区切った10進整数の並び（例: "1.2", "v2.0.1"）
_VERSION_PATTERN = re.compile(r"v?[0-9]+(?:\.[0-9]+)*")


# {
#   責務: [
#     ModelUpdateStatus: モデル更新判定の結果種別を表す
#   ]
#   フィールド: [
#     UPDATE_AVAILABLE: 配布元の版がローカルより新しい
#     UP_TO_DATE: 同一版、またはローカルの方が新しい（更新なし）
#     UNKNOWN: 版を比較できない（未指定・空・解釈不能な値）
#   ]
# }
class ModelUpdateStatus(str, Enum):
    """更新判定の結果を表す列挙。"""

    UPDATE_AVAILABLE = "update_available"
    UP_TO_DATE = "up_to_date"
    UNKNOWN = "unknown"


# {
#   責務: [
#     parse_model_version: 版文字列を比較可能な整数の並びへ変換する
#   ]
#   処理: [
#     1: 引数が文字列か確認し、前後の空白を取り除く
#     2: 先頭の「v」を許容しつつ、ドット区切り整数の形式か検査する
#     3: 各区間を整数へ変換し、末尾の0を取り除いて正規化する
#   ]
#   引数: [
#     version: 比較対象の版文字列（None や非文字列も受け付ける）
#   ]
#   戻り値: [
#     parts: 正規化した整数の並び。解釈できない場合は None
#   ]
# }
def parse_model_version(version: object) -> tuple[int, ...] | None:
    # 文字列以外（None、数値、リストなど）は版として扱わない
    if not isinstance(version, str):
        return None
    text = version.strip()
    if not text or _VERSION_PATTERN.fullmatch(text) is None:
        return None
    digits = text[1:] if text.startswith("v") else text
    parts = [int(segment) for segment in digits.split(".")]
    # 末尾の0は「1.2」と「1.2.0」を同一版として扱うために取り除く
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


# {
#   責務: [
#     judge_model_update: ローカルの版と配布元の版を比較し、更新の有無を判定する
#   ]
#   処理: [
#     1: 両方の版文字列を parse_model_version で解釈する
#     2: どちらかが解釈できない場合は UNKNOWN を返す
#     3: 配布元の版がローカルより大きい場合は UPDATE_AVAILABLE を返す
#     4: それ以外（同一版、またはローカルが新しい）は UP_TO_DATE を返す
#   ]
#   引数: [
#     local_version: ローカルに記録されているモデルの版文字列
#     remote_version: 配布元で公開されている最新の版文字列
#   ]
#   戻り値: [
#     status: ModelUpdateStatus の判定結果
#   ]
# }
def judge_model_update(local_version: object, remote_version: object) -> ModelUpdateStatus:
    local_parts = parse_model_version(local_version)
    remote_parts = parse_model_version(remote_version)
    # 不明値を推測で更新ありにしないため、比較できない場合は判定不能とする
    if local_parts is None or remote_parts is None:
        return ModelUpdateStatus.UNKNOWN
    if remote_parts > local_parts:
        return ModelUpdateStatus.UPDATE_AVAILABLE
    return ModelUpdateStatus.UP_TO_DATE
