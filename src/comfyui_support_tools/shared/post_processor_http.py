"""HTTP API として提供される Post Processor を呼び出す Processor。

POST /process に入出力パスと設定を JSON で送り、応答の ok・warnings・error で結果を決める。
GET /health で稼働を確認し、POST /cancel で処理中の相手にキャンセルを伝える。
プロキシは環境変数から暗黙に使わず、接続先は呼び出し側が base_url で明示する。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping

from comfyui_support_tools.shared.post_processor_manifest import ProcessorManifest
from comfyui_support_tools.shared.post_processor_runtime import (
    PostProcessor,
    PostProcessorRuntimeError,
    ProcessorHealth,
    ProcessRequest,
    ProcessResult,
)

# 健康確認とキャンセル通知の待ち時間（秒）
_CONTROL_TIMEOUT_SECONDS = 5.0
# 応答本文として読み取る最大バイト数（過大な応答で Core を圧迫しないため）
_MAX_RESPONSE_BYTES = 1024 * 1024
# 環境変数のプロキシを使わない接続先の開き方（接続先を base_url だけで決める）
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# {
#   責務: [HttpProcessor: HTTP API で提供される Post Processor を共通契約で呼び出す]
#   フィールド: [
#     _base_url: 接続先のベースURL（末尾のスラッシュなし）
#   ]
#   処理: [/process へ入出力パスと設定を送り、応答を結果に変える]
#   補足: [入出力パスは同じファイルシステム上の絶対パスとして渡す前提である]
# }
class HttpProcessor(PostProcessor):
    # {
    #   責務: [__init__: 処理器の宣言と接続先のベースURLを保持する]
    #   処理: [1: 親クラスへ manifest を渡す, 2: http または https のURLか確認する, 3: 末尾のスラッシュを除いて保持する]
    #   引数: [manifest: 処理器の宣言, base_url: 接続先のベースURL]
    #   戻り値: []
    #   エラー: [PostProcessorRuntimeError: スキームやホストが不正なURLの場合]
    # }
    def __init__(self, manifest: ProcessorManifest, base_url: str) -> None:
        super().__init__(manifest)
        parts = urllib.parse.urlsplit(base_url)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise PostProcessorRuntimeError(
                f"接続先は http または https のURLで指定してください: {base_url!r}"
            )
        self._base_url = base_url.rstrip("/")

    # {
    #   責務: [health: /health へ問い合わせて稼働を確認する]
    #   処理: [1: GET /health を送る, 2: 200 なら利用可能、それ以外や通信失敗は利用不可とする]
    #   引数: []
    #   戻り値: [health: 稼働状態]
    # }
    def health(self) -> ProcessorHealth:
        try:
            with _OPENER.open(f"{self._base_url}/health", timeout=_CONTROL_TIMEOUT_SECONDS) as resp:
                if resp.status == 200:
                    return ProcessorHealth(ok=True, detail=self._base_url)
                return ProcessorHealth(ok=False, detail=f"HTTP {resp.status}")
        except (urllib.error.URLError, OSError) as exc:
            return ProcessorHealth(ok=False, detail=f"接続できません: {type(exc).__name__}")

    # {
    #   責務: [_execute: /process へ入出力パスと設定を送り、応答から結果を作る]
    #   処理: [
    #     1: 入出力パスと設定をJSONにする,
    #     2: 宣言されたタイムアウトで POST する,
    #     3: タイムアウト・HTTP エラー・通信失敗は失敗にする,
    #     4: キャンセル済みなら失敗にする,
    #     5: 応答の ok が true なら成功、false なら error を理由にする
    #   ]
    #   引数: [request: 入出力パスと設定, settings: 検証済みの設定]
    #   戻り値: [result: 処理結果]
    # }
    def _execute(self, request: ProcessRequest, settings: Mapping[str, object]) -> ProcessResult:
        body = json.dumps(
            {
                "input_path": request.input_path,
                "output_path": request.output_path,
                "settings": dict(settings),
            },
            ensure_ascii=False,
        ).encode("utf-8")
        http_request = urllib.request.Request(
            f"{self._base_url}/process",
            data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        try:
            with _OPENER.open(http_request, timeout=self._manifest.spec.timeout_seconds) as resp:
                raw = resp.read(_MAX_RESPONSE_BYTES + 1)
        except TimeoutError:
            return self._failure("タイムアウトしました")
        except urllib.error.HTTPError as exc:
            return self._failure(f"HTTP {exc.code} が返りました")
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                return self._failure("タイムアウトしました")
            return self._failure(f"接続に失敗しました: {exc.reason}")
        # キャンセルされた処理は、応答が届いても結果として採用しない
        if self._cancel_requested.is_set():
            return self._failure("キャンセルされました")
        if len(raw) > _MAX_RESPONSE_BYTES:
            return self._failure("応答が大きすぎます")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._failure("応答がJSONではありません")
        if not isinstance(payload, dict) or not isinstance(payload.get("ok"), bool):
            return self._failure("応答の形式が不正です（ok が必要です）")
        warnings = payload.get("warnings", [])
        if not isinstance(warnings, list) or not all(isinstance(w, str) for w in warnings):
            return self._failure("応答の warnings は文字列の配列で返してください")
        if not payload["ok"]:
            error = payload.get("error")
            reason = error if isinstance(error, str) and error else "処理器が失敗を返しました"
            return self._failure(reason)
        return ProcessResult(
            ok=True,
            processor=self._manifest.name,
            output_path=request.output_path,
            warnings=tuple(warnings),
        )

    # {
    #   責務: [_on_cancel: /cancel へキャンセルを伝える（失敗しても無視する）]
    #   処理: [1: POST /cancel を送る, 2: 通信エラーは握りつぶして Core を落とさない]
    #   引数: []
    #   戻り値: []
    # }
    def _on_cancel(self) -> None:
        cancel_request = urllib.request.Request(
            f"{self._base_url}/cancel", data=b"{}", method="POST"
        )
        try:
            with _OPENER.open(cancel_request, timeout=_CONTROL_TIMEOUT_SECONDS):
                return None
        except (urllib.error.URLError, OSError):
            return None
