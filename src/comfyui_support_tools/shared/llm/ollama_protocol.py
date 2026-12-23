"""Ollama External LLM Adapter の純粋ロジック。

HTTP 通信やプロセス起動を行わず、要求（メソッド・URL・本文）の組み立て、
応答 JSON の解析、失敗の分類だけを決定的に行う。通信部分はこのモジュールを
呼び出す側が担当する。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any
from urllib.parse import urlsplit

# 既定の接続先。設定で上書きできる値であり、固定URLへの依存は呼び出し側の設定で解消する。
DEFAULT_BASE_URL = "http://127.0.0.1:11434"

# Ollama API のパス。
PATH_TAGS = "/api/tags"
PATH_VERSION = "/api/version"
PATH_GENERATE = "/api/generate"
PATH_CHAT = "/api/chat"


# {
#   責務: [LLMErrorKind: LLM呼び出しの失敗を利用者向けの分類として表す]
#   フィールド: [UNAVAILABLE, MODEL_NOT_FOUND, BAD_REQUEST, SERVER_ERROR, INVALID_RESPONSE, UNKNOWN: 各失敗分類の文字列値]
#   処理: [各分類の文字列値を固定し、呼び出し側が分岐できるようにする]
# }
class LLMErrorKind(str, Enum):
    UNAVAILABLE = "unavailable"
    MODEL_NOT_FOUND = "model_not_found"
    BAD_REQUEST = "bad_request"
    SERVER_ERROR = "server_error"
    INVALID_RESPONSE = "invalid_response"
    UNKNOWN = "unknown"


# {
#   責務: [LLMAdapterError: 応答解析や失敗分類の結果を例外として運ぶ]
#   フィールド: [kind: 失敗の分類, message: 利用者向けの説明]
#   処理: [分類と説明を保持し、通常の例外として送出できるようにする]
# }
class LLMAdapterError(Exception):
    # {
    #   責務: [__init__: 失敗の分類と説明を例外に設定する]
    #   処理: [基底例外へ説明を渡し、kind と message を属性として保持する]
    #   引数: [kind: 失敗の分類, message: 利用者向けの説明]
    #   戻り値: []
    # }
    def __init__(self, kind: LLMErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


# {
#   責務: [LLMRequest: 通信を行う側へ渡す、組み立て済みの要求を表す]
#   フィールド: [
#     method: HTTPメソッド（GET または POST）
#     url: 接続先の完全なURL
#     body: 送信するJSON本文（GET の場合は None）
#   ]
#   処理: [組み立て結果を不変のデータとして保持する]
# }
@dataclass(frozen=True)
class LLMRequest:
    method: str
    url: str
    body: Mapping[str, Any] | None = None


# {
#   責務: [normalize_base_url: 接続先のベースURLを検証し、正規化して返す]
#   処理: [
#     1: 文字列であり前後の空白を除いて空でないことを確認する
#     2: http または https のスキームとホスト名があることを確認する
#     3: 認証情報・クエリ・フラグメントが無いことを確認する
#     4: パスが空または / のみであることを確認する
#     5: scheme://netloc の形に正規化して返す
#   ]
#   引数: [value: 利用者が設定したベースURL]
#   戻り値: [str: 末尾スラッシュ等を除いた scheme://netloc 形式のURL]
# }
def normalize_base_url(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("api_url must be an HTTP(S) base URL")
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("api_url must be an HTTP(S) base URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("api_url must not contain credentials, query, or fragment")
    if parsed.path not in {"", "/"}:
        raise ValueError("api_url must be the Ollama server base URL")
    return f"{parsed.scheme}://{parsed.netloc}"


# {
#   責務: [build_tags_request: モデル一覧を取得する要求を組み立てる]
#   処理: [正規化済みベースURLに /api/tags を付けたGET要求を作る]
#   引数: [base_url: 接続先のベースURL]
#   戻り値: [LLMRequest: GET /api/tags の要求]
# }
def build_tags_request(base_url: str) -> LLMRequest:
    return LLMRequest("GET", normalize_base_url(base_url) + PATH_TAGS)


# {
#   責務: [build_version_request: サーバー版数を取得する要求を組み立てる。ヘルスチェックを兼ねる]
#   処理: [正規化済みベースURLに /api/version を付けたGET要求を作る]
#   引数: [base_url: 接続先のベースURL]
#   戻り値: [LLMRequest: GET /api/version の要求]
# }
def build_version_request(base_url: str) -> LLMRequest:
    return LLMRequest("GET", normalize_base_url(base_url) + PATH_VERSION)


# {
#   責務: [build_generate_request: 単発の文章生成要求を組み立てる]
#   処理: [
#     1: モデル名と入力文が空でないことを確認する
#     2: stream を指定された値（既定はFalse）で本文へ入れる
#     3: options があれば本文へ入れる
#     4: /api/generate へのPOST要求を作る
#   ]
#   引数: [
#     base_url: 接続先のベースURL
#     model: 使用するモデル名
#     prompt: 入力文
#     options: Ollama の生成オプション（temperature 等）。None は未指定
#     stream: 応答を逐次返すかどうか
#   ]
#   戻り値: [LLMRequest: POST /api/generate の要求]
# }
def build_generate_request(
    base_url: str,
    model: str,
    prompt: str,
    options: Mapping[str, Any] | None = None,
    stream: bool = False,
) -> LLMRequest:
    _require_text(model, "model")
    _require_text(prompt, "prompt")
    body: dict[str, Any] = {"model": model.strip(), "prompt": prompt.strip(), "stream": stream}
    if options is not None:
        body["options"] = dict(options)
    return LLMRequest("POST", normalize_base_url(base_url) + PATH_GENERATE, body)


# {
#   責務: [build_chat_request: 会話形式の生成要求を組み立てる]
#   処理: [
#     1: モデル名が空でないことを確認する
#     2: 各メッセージの role と content が文字列であることを確認する
#     3: stream を指定された値で本文へ入れ、options があれば加える
#     4: /api/chat へのPOST要求を作る
#   ]
#   引数: [
#     base_url: 接続先のベースURL
#     model: 使用するモデル名
#     messages: role と content を持つ会話メッセージの列
#     options: Ollama の生成オプション。None は未指定
#     stream: 応答を逐次返すかどうか
#   ]
#   戻り値: [LLMRequest: POST /api/chat の要求]
# }
def build_chat_request(
    base_url: str,
    model: str,
    messages: Sequence[Mapping[str, str]],
    options: Mapping[str, Any] | None = None,
    stream: bool = False,
) -> LLMRequest:
    _require_text(model, "model")
    checked: list[dict[str, str]] = []
    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if not isinstance(role, str) or not role.strip():
            raise ValueError("message role must be a non-empty string")
        if not isinstance(content, str):
            raise ValueError("message content must be a string")
        checked.append({"role": role.strip(), "content": content})
    body: dict[str, Any] = {"model": model.strip(), "messages": checked, "stream": stream}
    if options is not None:
        body["options"] = dict(options)
    return LLMRequest("POST", normalize_base_url(base_url) + PATH_CHAT, body)


# {
#   責務: [parse_model_names: /api/tags の応答からモデル名の一覧を取り出す]
#   処理: [
#     1: 応答が dict で models が list であることを確認する
#     2: 各要素の name を文字列として取り出し、空白を除く
#     3: 空の名前は除外し、出現順を保って返す
#   ]
#   引数: [data: /api/tags の応答JSON（解析済み）]
#   戻り値: [list[str]: モデル名の一覧]
# }
def parse_model_names(data: Any) -> list[str]:
    models = _mapping_list(data, "models")
    names: list[str] = []
    for item in models:
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name", "")).strip()
        if name:
            names.append(name)
    return names


# {
#   責務: [parse_version: /api/version の応答から版数文字列を取り出す]
#   処理: [version キーが空でない文字列であることを確認して返す]
#   引数: [data: /api/version の応答JSON（解析済み）]
#   戻り値: [str: サーバーの版数]
# }
def parse_version(data: Any) -> str:
    if not isinstance(data, Mapping):
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, "version response must be an object")
    version = data.get("version")
    if not isinstance(version, str) or not version.strip():
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, "version response has no version")
    return version.strip()


# {
#   責務: [parse_generate_text: /api/generate の非ストリーミング応答から生成文を取り出す]
#   処理: [response キーが空でない文字列であることを確認し、前後の空白を除いて返す]
#   引数: [data: /api/generate の応答JSON（解析済み）]
#   戻り値: [str: 生成された文]
# }
def parse_generate_text(data: Any) -> str:
    if not isinstance(data, Mapping):
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, "generate response must be an object")
    text = data.get("response")
    if not isinstance(text, str) or not text.strip():
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, "generate response has no text")
    return text.strip()


# {
#   責務: [parse_chat_text: /api/chat の非ストリーミング応答から assistant の文を取り出す]
#   処理: [message.content が空でない文字列であることを確認し、前後の空白を除いて返す]
#   引数: [data: /api/chat の応答JSON（解析済み）]
#   戻り値: [str: assistant の応答文]
# }
def parse_chat_text(data: Any) -> str:
    if not isinstance(data, Mapping):
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, "chat response must be an object")
    message = data.get("message")
    content = message.get("content") if isinstance(message, Mapping) else None
    if not isinstance(content, str) or not content.strip():
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, "chat response has no content")
    return content.strip()


# {
#   責務: [StreamChunk: ストリーミング応答の1行を解析した結果を表す]
#   フィールド: [text: この行で増えた文字列, done: 生成完了かどうか]
#   処理: [解析結果を不変のデータとして保持する]
# }
@dataclass(frozen=True)
class StreamChunk:
    text: str = ""
    done: bool = False


# {
#   責務: [parse_stream_line: ストリーミング応答（NDJSON）の1行を解析する]
#   処理: [
#     1: 空行は増分なしとして扱う
#     2: JSON として読み、dict であることを確認する
#     3: error キーがあれば生成途中の失敗として SERVER_ERROR の例外を送出する
#     4: generate の response と chat の message.content のどちらかを文字列として取り出す
#     5: done を真偽値として取り出す
#   ]
#   引数: [line: ストリーミング応答の1行]
#   戻り値: [StreamChunk: この行の増分と完了フラグ]
# }
def parse_stream_line(line: str) -> StreamChunk:
    if not line.strip():
        return StreamChunk()
    try:
        data = json.loads(line)
    except json.JSONDecodeError as exc:
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, "stream line is not JSON") from exc
    if not isinstance(data, Mapping):
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, "stream line must be an object")
    # Ollama は生成途中の失敗を HTTP ステータスを変えずに {"error": "..."} として送る。
    if data.get("error") is not None:
        error_text = str(data.get("error")).strip() or "stream reported an error"
        raise LLMAdapterError(LLMErrorKind.SERVER_ERROR, f"stream failed: {error_text}")
    text = data.get("response")
    if not isinstance(text, str):
        message = data.get("message")
        text = message.get("content") if isinstance(message, Mapping) else None
    return StreamChunk(text=text if isinstance(text, str) else "", done=bool(data.get("done")))


# {
#   責務: [classify_status: HTTPステータスから失敗の分類を決める]
#   処理: [404 は model_not_found、他の 4xx は bad_request、5xx は server_error、それ以外は unknown とする]
#   引数: [status: HTTPステータスコード]
#   戻り値: [LLMErrorKind: 失敗の分類]
# }
def classify_status(status: int) -> LLMErrorKind:
    if status == 404:
        return LLMErrorKind.MODEL_NOT_FOUND
    if 400 <= status < 500:
        return LLMErrorKind.BAD_REQUEST
    if 500 <= status < 600:
        return LLMErrorKind.SERVER_ERROR
    return LLMErrorKind.UNKNOWN


# {
#   責務: [classify_transport_failure: 通信そのものの失敗（接続不可・タイムアウト）を分類する]
#   処理: [接続できなかった場合とタイムアウトした場合を、どちらも unavailable として返す]
#   引数: []
#   戻り値: [LLMErrorKind: 失敗の分類（常に UNAVAILABLE）]
# }
def classify_transport_failure() -> LLMErrorKind:
    return LLMErrorKind.UNAVAILABLE


# {
#   責務: [_require_text: 必須の文字列引数が空でないことを確認する]
#   処理: [文字列でありトリム後も空でないことを確認し、違えば ValueError を送出する]
#   引数: [value: 検査する値, name: 引数名（エラーメッセージ用）]
#   戻り値: []
# }
def _require_text(value: Any, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


# {
#   責務: [_mapping_list: 応答 dict の指定キーが list であることを確認して返す]
#   処理: [data が Mapping か、キーの値が list かを確認し、違えば INVALID_RESPONSE を送出する]
#   引数: [data: 応答JSON, key: 取り出すキー名]
#   戻り値: [list[Any]: 指定キーの値]
# }
def _mapping_list(data: Any, key: str) -> list[Any]:
    if not isinstance(data, Mapping):
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, "response must be an object")
    value = data.get(key)
    if not isinstance(value, list):
        raise LLMAdapterError(LLMErrorKind.INVALID_RESPONSE, f"response has no {key} list")
    return value
