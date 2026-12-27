from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

# 開示用sidecarのschema識別子（固定値）
SIDECAR_SCHEMA = "comfyui-support-tools.ai-disclosure-sidecar"
# 開示用sidecarのschema版数（構造を変える時に上げる）
SIDECAR_SCHEMA_VERSION = 1
# 生成情報の文字列フィールドの最大長
_MAX_TEXT_LENGTH = 128
# パス・ユーザー名の混入を疑う文字（区切り記号、ドライブ文字のコロン、ホームのチルダ）
_PATH_LIKE_PATTERN = re.compile(r"[\\/:~]")
# UTC時刻の出力形式（秒単位、末尾Z）
_UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


# {
# 責務: [ AiGenerationInfo: AI生成の記録に使う入力情報を保持する不変のデータ ]
# フィールド: [ tool_name: 生成ツール名, model_name: モデル名（任意、Noneは未指定）, generated_at: 生成日時（タイムゾーン付き）, opt_in: 開示補助のopt-in状態 ]
# 処理: [ 1: 値は保持のみ行う, 2: 検証は build_disclosure_sidecar で行う ]
# 補足: [ パス・ユーザー名を入れる自由形式フィールドは持たない ]
# }
@dataclass(frozen=True)
class AiGenerationInfo:
    tool_name: str
    model_name: str | None
    generated_at: datetime
    opt_in: bool


# {
# 責務: [ DisclosureSidecar: 開示用sidecarの内容を保持する不変のデータ ]
# フィールド: [ schema: schema識別子, schema_version: schema版数, ai_generated: AI生成であることを示す常にtrueの値, generator_tool: 生成ツール名, model_name: モデル名（Noneは未指定）, generated_at_utc: UTCの生成日時（秒単位、末尾Z） ]
# 処理: [ 1: 値は保持のみ行う ]
# 補足: [ 個人情報を入れうる自由形式フィールドは持たない ]
# }
@dataclass(frozen=True)
class DisclosureSidecar:
    schema: str
    schema_version: int
    ai_generated: bool
    generator_tool: str
    model_name: str | None
    generated_at_utc: str


# {
# 責務: [ _validate_text: 文字列フィールドが空でなく、パス等を含まない文字列かを検証する ]
# 処理: [ 1: 型が文字列かを確認する, 2: 空でないことと最大長を確認する, 3: パス区切り・ドライブ文字・チルダを含まないかを確認する ]
# 引数: [ name: エラー表示用のフィールド名, value: 検証する文字列 ]
# 戻り値: [ str: 検証済みの文字列 ]
# エラー: [ ValueError: 型・長さが不正、またはパスらしい文字を含む場合 ]
# }
def _validate_text(name: str, value: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name}は文字列で指定してください")
    if not value.strip():
        raise ValueError(f"{name}は空にできません")
    if len(value) > _MAX_TEXT_LENGTH:
        raise ValueError(f"{name}は{_MAX_TEXT_LENGTH}文字以内で指定してください")
    if _PATH_LIKE_PATTERN.search(value):
        raise ValueError(
            f"{name}にパスらしい文字（\\ / : ~）を含めてください: 名称だけを指定します"
        )
    return value


# {
# 責務: [ _format_utc: 生成日時をUTCの秒単位文字列へ変換する ]
# 処理: [ 1: タイムゾーンが無い日時を拒否する, 2: UTCへ変換する（年の範囲外は拒否する）, 3: 秒単位の文字列にする ]
# 引数: [ value: タイムゾーン付きの生成日時 ]
# 戻り値: [ str: 例 2026-01-02T03:04:05Z 形式の文字列 ]
# エラー: [ ValueError: タイムゾーンが無い、datetimeでない、またはUTCへ変換できない場合 ]
# }
def _format_utc(value: datetime) -> str:
    if not isinstance(value, datetime):
        raise ValueError("generated_atはdatetimeで指定してください")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("generated_atはタイムゾーン付きで指定してください")
    try:
        return value.astimezone(timezone.utc).strftime(_UTC_FORMAT)
    except OverflowError as error:
        # 年の下限・上限をUTCへの変換で超える日時（例: 年1年の正のオフセット）は契約どおりValueErrorにする
        raise ValueError("generated_atはUTCに変換できる範囲で指定してください") from error


# {
# 責務: [ build_disclosure_sidecar: 生成情報から開示用sidecarの内容を決定的に作る ]
# 処理: [ 1: opt-inが無効ならNoneを返す, 2: opt-in型を確認する, 3: 文字列フィールドを検証する, 4: 日時をUTCの文字列にしてsidecarを作る ]
# 引数: [ info: AI生成の記録に使う入力情報 ]
# 戻り値: [ DisclosureSidecar | None: opt-in有効時は内容、無効時はNone（sidecarを作らない） ]
# エラー: [ ValueError: opt-inの型や各フィールドが不正な場合（opt-in無効時は検証しない） ]
# 補足: [ 同じ入力には常に同じ結果を返す。時刻や環境情報は読み取らない ]
# }
def build_disclosure_sidecar(info: AiGenerationInfo) -> DisclosureSidecar | None:
    # opt-outならsidecarを作らず、他の入力も検証しない
    if not isinstance(info.opt_in, bool):
        raise ValueError("opt_inは真偽値で指定してください")
    if not info.opt_in:
        return None
    tool_name = _validate_text("tool_name", info.tool_name)
    model_name = None
    if info.model_name is not None:
        model_name = _validate_text("model_name", info.model_name)
    return DisclosureSidecar(
        schema=SIDECAR_SCHEMA,
        schema_version=SIDECAR_SCHEMA_VERSION,
        ai_generated=True,
        generator_tool=tool_name,
        model_name=model_name,
        generated_at_utc=_format_utc(info.generated_at),
    )


# {
# 責務: [ serialize_disclosure_sidecar: 開示用sidecarをキー順固定のJSON文字列へ変換する ]
# 処理: [ 1: dataclassを辞書へ変換する, 2: キーをソートしてJSON化する, 3: 末尾に改行を付ける ]
# 引数: [ sidecar: 開示用sidecarの内容 ]
# 戻り値: [ str: 同じ内容には常に同じ文字列を返すJSON文字列 ]
# }
def serialize_disclosure_sidecar(sidecar: DisclosureSidecar) -> str:
    return json.dumps(asdict(sidecar), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
