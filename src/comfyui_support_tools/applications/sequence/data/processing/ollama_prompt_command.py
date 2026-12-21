"""GUI-independent command adapter for Ollama prompt correction."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from scripts.backend.ollama_prompt_corrector import OllamaPromptCorrector
from comfyui_support_tools.shared.python_tls import create_certifi_context


# {
# 責務: [ OllamaPromptCommand: Ollamaでプロンプトを補正し、補正前後の値を返すコマンドを表す ]
# フィールド: [ _timeout: HTTP timeout秒, _corrector: Ollama用の補正payloadを作る補正器 ]
# 処理: [ 1: promptとmodelを検証する, 2: 補正payloadを作る, 3: Ollamaへ送信する, 4: 応答の補正文を検証して返す ]
# }
class OllamaPromptCommand:
    """Call Ollama and return both the original and corrected prompt."""

    # {
    # 責務: [ __init__: 既定timeoutと補正器を設定する ]
    # 処理: [ 1: timeoutが0より大きいか確認する, 2: timeoutを保持する, 3: 補正器を作る ]
    # 引数: [ timeout: HTTP timeout秒 ]
    # 戻り値: []
    # エラー: [ ValueError: timeoutが0以下の時 ]
    # }
    def __init__(self, timeout: float = 180.0) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero")
        self._timeout = timeout
        self._corrector = OllamaPromptCorrector()

    # {
    # 責務: [ __call__: Ollamaでプロンプトを補正し、補正前後の値を返す ]
    # 処理: [ 1: promptを検証する, 2: modelを検証する, 3: api_urlを検証する, 4: 補正payloadを作りstreamをOFFにする, 5: /api/generateへ送信する, 6: 応答の補正文が非空か確認する, 7: 補正前後・model・backendを返す ]
    # 引数: [ inputs: prompt・model・api_url等を含む入力値, _context: 文脈（未使用） ]
    # 戻り値: [ prompt_before: 元のprompt, prompt_after: 前後の空白を除いた補正後prompt, model: 使用したmodel, backend: 固定値 ollama ]
    # 副作用: [ OllamaへHTTP要求を送る（外部状態の変更はしない） ]
    # エラー: [ ValueError: 入力値が不正な時, RuntimeError: Ollamaの応答が不正、または通信に失敗した時 ]
    # }
    def __call__(self, inputs: Mapping[str, Any], _context: Mapping[str, Any]) -> Mapping[str, Any]:
        prompt = self._required_text(inputs, "prompt")
        model = self._required_text(inputs, "model")
        api_url = self._validate_api_url(inputs.get("api_url", "http://127.0.0.1:11434"))
        payload = self._corrector.payload(model, prompt)
        payload["stream"] = False
        response_data = self._post_json(f"{api_url}/api/generate", payload)
        corrected = response_data.get("response")
        if not isinstance(corrected, str) or not corrected.strip():
            raise RuntimeError("Ollama response did not include a non-empty prompt")
        return {
            "prompt_before": prompt,
            "prompt_after": corrected.strip(),
            "model": model,
            "backend": "ollama",
        }

    # {
    # 責務: [ _required_text: 必須の非空文字列を入力値から取り出す ]
    # 処理: [ 1: 値を取り出す, 2: 文字列で空白以外を含むか確認する, 3: 前後の空白を除いて返す ]
    # 引数: [ inputs: 入力値の辞書, name: キー名 ]
    # 戻り値: [ text: 前後の空白を除いた文字列 ]
    # エラー: [ ValueError: 値が非空文字列でない時 ]
    # }
    @staticmethod
    def _required_text(inputs: Mapping[str, Any], name: str) -> str:
        value = inputs.get(name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
        return value.strip()

    # {
    # 責務: [ _validate_api_url: api_urlがOllamaのHTTP(S)基底URLか検証する ]
    # 処理: [ 1: 文字列か確認する, 2: HTTP(S)でホストがあるか確認する, 3: 認証情報・クエリ・フラグメントが無いか確認する, 4: パスが空または/か確認する, 5: scheme://netlocを返す ]
    # 引数: [ value: 入力されたapi_url ]
    # 戻り値: [ base_url: 検証済みのscheme://netloc ]
    # エラー: [ ValueError: 不正なURLの時 ]
    # }
    @staticmethod
    def _validate_api_url(value: Any) -> str:
        if not isinstance(value, str):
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
    #   責務: [_post_json: 管理対象CA bundleで検証しながらOllamaへ生成要求を送信する]
    #   処理: [1: 要求をencodeする, 2: certifi bundleでHTTPSを検証する, 3: サイズ制限内のJSON応答を解析する]
    #   引数: [url: Ollama endpoint, payload: JSON request mapping]
    #   戻り値: [data: 解析したJSON object]
    #   エラー: [RuntimeError: 接続失敗、応答サイズ超過、またはJSON不正]
    # }
    def _post_json(self, url: str, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        request = Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(
                request,
                timeout=self._timeout,
                context=create_certifi_context(),
            ) as response:
                body = response.read(4 * 1024 * 1024 + 1)
        except HTTPError as error:
            raise RuntimeError(f"Ollama returned HTTP {error.code}") from None
        except (URLError, TimeoutError, OSError) as error:
            raise RuntimeError(f"Could not reach Ollama: {error}") from None
        if len(body) > 4 * 1024 * 1024:
            raise RuntimeError("Ollama response exceeds 4 MiB")
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("Ollama returned invalid JSON") from None
        if not isinstance(data, dict):
            raise RuntimeError("Ollama response must be a JSON object")
        return data
