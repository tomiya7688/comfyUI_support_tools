from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPSHandler

from comfyui_support_tools.applications.sequence.data.processing.comfyui_generate_command import (
    ComfyUIGenerateCommand,
)
from comfyui_support_tools.applications.sequence.process.processing.sequence_runner import SequenceRunner
from comfyui_support_tools.shared.contracts.sequence_contracts import SequenceDefinition, SequenceStep
from tools.security.check_python_ca import AFFECTED_CERTIFICATES


# {
# 責務: [ _ComfyHandler: ComfyUI の API を模擬する HTTP ハンドラーを表す ]
# フィールド: [ ]
# }
class _ComfyHandler(BaseHTTPRequestHandler):
    prompt_payload: dict[str, Any] = {}
    image_bytes = b"test-png-data"

    # {
    # 責務: [ do_POST: 生成要求を受け付け、受付応答を返す ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def do_POST(self) -> None:
        type(self).prompt_payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._json({"prompt_id": "fixture-prompt"})

    # {
    # 責務: [ do_GET: 履歴と画像の取得要求に対して模擬応答を返す ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path == "/history/fixture-prompt":
            self._json({
                "fixture-prompt": {
                    "status": {"status_str": "success"},
                    "outputs": {"9": {"images": [
                        {"filename": "generated.png", "subfolder": "", "type": "output"}
                    ]}},
                }
            })
        elif parsed.path == "/view":
            self.assert_view_query(parse_qs(parsed.query))
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.end_headers()
            self.wfile.write(type(self).image_bytes)
        else:
            self.send_error(404)

    # {
    # 責務: [ _json: JSON 値を HTTP 応答として書き出す ]
    # 処理: [ 1: JSON を応答本文として書き出す ]
    # 引数: [ payload: 書き出す JSON 値 ]
    # 戻り値: [ ]
    # }
    def _json(self, payload: Any) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    # {
    # 責務: [ assert_view_query: 画像取得の要求の問い合わせ内容が想定どおりか検証する ]
    # 処理: [ 1: 問い合わせ内容を解析する, 2: 想定の値と比較する ]
    # 引数: [ query: 問い合わせ文字列 ]
    # 戻り値: [ ]
    # }
    @staticmethod
    def assert_view_query(query: dict[str, list[str]]) -> None:
        if query != {"filename": ["generated.png"], "type": ["output"]}:
            raise AssertionError(f"unexpected image query: {query}")

    # {
    # 責務: [ log_message: HTTP サーバーの標準ログ出力を抑止する ]
    # 処理: [ 1: 何も出力しない ]
    # 引数: [ _format: ログの書式, _args: ログの引数 ]
    # 戻り値: [ ]
    # }
    def log_message(self, _format: str, *_args: Any) -> None:
        return


# {
# 責務: [ ComfyUIGenerateCommandTests: ComfyUI の生成コマンドで、出力が次のステップへ渡ることと不正入力の拒否を検証する ]
# フィールド: [ ]
# }
class ComfyUIGenerateCommandTests(unittest.TestCase):
    # {
    # 責務: [ setUpClass: 模擬 ComfyUI サーバーを起動し、テストクラス全体で使う環境を用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _ComfyHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    # {
    # 責務: [ tearDownClass: テストクラス終了時に模擬サーバーを停止する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    # {
    # 責務: [ setUp: 各テストの前に一時ディレクトリを用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self) -> None:
        _ComfyHandler.prompt_payload = {}
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.command = ComfyUIGenerateCommand(timeout=3, poll_interval=0.01)
        self.workflow = {
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old positive"}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "old negative"},
                  "_meta": {"title": "Negative Prompt"}},
            "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "test"}},
        }

    # {
    #   責務: [test_https_context_uses_managed_ca_bundle: ComfyUI HTTPS contextは管理対象CAだけを信頼する]
    #   処理: [1: opener内のHTTPS contextを取得する, 2: 検証設定と影響証明書の不在を確認する]
    #   引数: [self: テストインスタンス]
    #   戻り値: []
    # }
    def test_https_context_uses_managed_ca_bundle(self) -> None:
        context = next(
            handler._context
            for handler in self.command._opener.handlers
            if isinstance(handler, HTTPSHandler)
        )
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        fingerprints = {
            sha256(certificate).hexdigest()
            for certificate in context.get_ca_certs(binary_form=True)
        }
        self.assertTrue(fingerprints)
        self.assertFalse(fingerprints & set(AFFECTED_CERTIFICATES))

    # {
    # 責務: [ test_generation_output_is_available_to_next_step: 生成の出力が次のシーケンスステップから参照できることを確認する ]
    # 処理: [ 1: 生成コマンドを実行する, 2: 次のステップを実行する, 3: 出力を受け取れることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_generation_output_is_available_to_next_step(self) -> None:
        observed: list[bytes] = []

        # {
        # 責務: [ next_step: 次のシーケンスステップとして、前段の生成出力を受け取って検証する ]
        # 処理: [ 1: inputs: 前段の出力, 2: _context: 実行文脈（未使用） ]
        # 引数: [ ]
        # 戻り値: [ ]
        # }
        def next_step(inputs, _context):
            observed.append(Path(inputs["image"]).read_bytes())
            return {"received": True}

        definition = SequenceDefinition("generate-then-inspect", (
            SequenceStep("generate", "comfyui_generate", {
                "api_url": self.url,
                "workflow": self.workflow,
                "prompt": "corrected prompt",
                "negative_prompt": "unwanted",
                "overrides": {"9": {"filename_prefix": "sequence"}},
                "output_dir": str(Path(self.temp.name)),
            }),
            SequenceStep("inspect", "inspect", {
                "image": {"$ref": "context.generate.image"},
            }),
        ))
        result = SequenceRunner({
            "comfyui_generate": self.command,
            "inspect": next_step,
        }).run(definition)

        self.assertEqual(result.state, "done", result.steps)
        self.assertEqual(observed, [_ComfyHandler.image_bytes])
        self.assertEqual(_ComfyHandler.prompt_payload["prompt"]["6"]["inputs"]["text"], "corrected prompt")
        self.assertEqual(_ComfyHandler.prompt_payload["prompt"]["7"]["inputs"]["text"], "unwanted")
        self.assertEqual(_ComfyHandler.prompt_payload["prompt"]["9"]["inputs"]["filename_prefix"], "sequence")
        self.assertEqual(self.workflow["6"]["inputs"]["text"], "old positive")
        self.assertEqual(result.context["generate"]["prompt_id"], "fixture-prompt")

    # {
    # 責務: [ test_rejects_non_loopback_url_and_invalid_workflow: ループバック以外の URL と不正なワークフローが拒否されることを確認する ]
    # 処理: [ 1: 外部 URL を指定する, 2: 不正なワークフローを指定する, 3: いずれも拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_rejects_non_loopback_url_and_invalid_workflow(self) -> None:
        with self.assertRaisesRegex(ValueError, "localhost/loopback"):
            self.command({
                "api_url": "https://example.com",
                "workflow": self.workflow,
                "prompt": "test",
                "output_dir": str(Path(self.temp.name)),
            }, {})
        with self.assertRaisesRegex(ValueError, "API-format nodes"):
            self.command({
                "api_url": self.url,
                "workflow": {"nodes": []},
                "prompt": "test",
                "output_dir": str(Path(self.temp.name)),
            }, {})


if __name__ == "__main__":
    unittest.main()
