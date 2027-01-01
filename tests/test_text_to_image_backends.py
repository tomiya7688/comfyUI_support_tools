from __future__ import annotations

import base64
from pathlib import Path
import tempfile
import unittest
from threading import Event
from unittest.mock import Mock, patch

from scripts.context import create_configured_image_generation_backend
from scripts.backend.a1111_image_generation_backend import A1111ImageGenerationBackend
from scripts.backend.comfyui_image_generation_backend import ComfyUIImageGenerationBackend
from scripts.backend.comfy_ui_client import ComfyUIClient
from scripts.backend.image_to_image_request import ImageToImageRequest
from scripts.backend.image_generation_backend_factory import create_image_generation_backend
from scripts.backend.backend_launch_spec import create_backend_launch_spec
from scripts.backend.generation_backend_registry import (
    SUPPORTED_GENERATION_BACKENDS,
    SUPPORTED_LAUNCH_BACKENDS,
)
from scripts.backend.generation_backend_catalog_factory import create_generation_backend_catalog
from scripts.backend.text_to_image_request import TextToImageRequest


# {
# 責務: [ FakeResponse: HTTP 応答を模擬し、固定の JSON とステータス確認の有無を提供する ]
# フィールド: [ payload: 返す JSON 内容, status_checked: raise_for_status が呼ばれたか ]
# }
class FakeResponse:
    # {
    # 責務: [ __init__: 模擬応答に返す JSON 内容を保持し、ステータス未確認の状態で初期化する ]
    # 処理: [ 1: payload を保持する, 2: status_checked を False にする ]
    # 引数: [ payload: 返す JSON 内容 ]
    # 戻り値: [ ]
    # }
    def __init__(self, payload):
        self.payload = payload
        self.status_checked = False

    # {
    # 責務: [ raise_for_status: HTTP ステータスの確認を模擬し、確認済みの状態にする ]
    # 処理: [ 1: status_checked を True にする ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def raise_for_status(self):
        self.status_checked = True

    # {
    # 責務: [ json: 保持している JSON 内容を返す ]
    # 処理: [ 1: 保持している payload を返す ]
    # 引数: [ ]
    # 戻り値: [ payload: 応答 JSON ]
    # }
    def json(self):
        return self.payload


# {
# 責務: [ request: 既定値に上書き値を反映した TextToImageRequest を組み立てる補助関数を行う ]
# 処理: [ 1: 既定の要求値を用意する, 2: 上書き値を反映する, 3: TextToImageRequest を生成して返す ]
# 引数: [ overrides: 既定値を上書きするキーワード値 ]
# 戻り値: [ request: 組み立てた TextToImageRequest ]
# }
def request(**overrides):
    values = {
        "prompt": "portrait",
        "negative": "low quality",
        "checkpoint": "model.safetensors",
        "steps": 24,
        "cfg": 6.5,
        "sampler": "Euler a",
        "width": 768,
        "height": 1024,
    }
    values.update(overrides)
    return TextToImageRequest(**values)


# {
# 責務: [ TextToImageBackendTests: テキストから画像・画像から画像のバックエンド変換と中断処理を検証する ]
# フィールド: [ ]
# }
class TextToImageBackendTests(unittest.TestCase):
    # {
    #   責務: [test_registered_backend_apis_create_matching_catalogs_and_adapters: 共通registry APIがbackendごとの生成機能一式を対応づけることを検証する]
    #   処理: [1: catalogと生成adapterを作りcapability一致を確認する, 2: 起動対応backendのlaunch specを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_registered_backend_apis_create_matching_catalogs_and_adapters(self):
        post = lambda *args, **kwargs: FakeResponse({"images": []})

        for backend_id in SUPPORTED_GENERATION_BACKENDS:
            with self.subTest(backend=backend_id):
                catalog = create_generation_backend_catalog(backend_id)
                adapter = create_image_generation_backend(
                    backend_id,
                    "http://localhost:8188",
                    1,
                    request_post=post,
                    comfy_client_factory=Mock(),
                )

                self.assertEqual(catalog.capabilities, adapter.capabilities)
                adapter.capabilities.require("txt2img")
                adapter.capabilities.require("img2img")

                if backend_id in SUPPORTED_LAUNCH_BACKENDS:
                    launch_spec = create_backend_launch_spec(
                        backend_id,
                        "http://127.0.0.1:7860",
                        "http://127.0.0.1:8188",
                        Path("models/checkpoints"),
                        Path("models"),
                    )
                    self.assertEqual(launch_spec.backend, backend_id)

    # {
    #   責務: [test_configured_backend_provider_hides_backend_selection: 設定境界が選択backendをadapterへ解決することを検証する]
    #   処理: [選択backend名とHTTP関数がadapter factoryへ渡り, adapterが返されることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_configured_backend_provider_hides_backend_selection(self):
        adapter = object()
        request_module = Mock()
        with (
            patch("scripts.context.RUNTIME_BACKEND", "comfyui"),
            patch("scripts.context.requests", request_module),
            patch(
                "scripts.backend.image_generation_backend_factory.create_image_generation_backend",
                return_value=adapter,
            ) as factory,
        ):
            result = create_configured_image_generation_backend("http://localhost:8188", 45)

        self.assertIs(result, adapter)
        factory.assert_called_once_with(
            "comfyui",
            "http://localhost:8188",
            45,
            request_post=request_module.post,
        )

    # {
    #   責務: [test_configured_backend_provider_reports_missing_requests: HTTP client依存がない場合のエラーを検証する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    # {
    # 責務: [ test_configured_backend_provider_reports_missing_requests: 設定済みバックエンドのプロバイダーが未対応の要求を報告することを確認する ]
    # 処理: [ 1: 未対応の要求を用意する, 2: プロバイダーの報告内容を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_configured_backend_provider_reports_missing_requests(self):
        with patch("scripts.context.requests", None):
            with self.assertRaisesRegex(RuntimeError, "requests"):
                create_configured_image_generation_backend("http://localhost:8188", 45)

    # {
    # 責務: [ test_a1111_maps_common_request_and_decodes_first_image: A1111 が共通要求を正しく変換し、最初の画像を復号することを確認する ]
    # 処理: [ 1: 共通要求を A1111 向けに変換する, 2: 送信内容を確認する, 3: 最初の画像を復号して確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_maps_common_request_and_decodes_first_image(self):
        image = b"image-bytes"
        response = FakeResponse({"images": [base64.b64encode(image).decode("ascii"), "ignored"]})
        calls = []

        # {
        # 責務: [ post: A1111 向けの HTTP 送信を模擬し、送信先と本文を記録して模擬応答を返す ]
        # 処理: [ 1: 送信先と送信本文を記録する, 2: 模擬応答を返す ]
        # 引数: [ url: 送信先, json: 送信本文, _timeout: 待機上限（未使用） ]
        # 戻り値: [ response: 模擬応答 ]
        # }
        def post(url, **kwargs):
            calls.append((url, kwargs))
            return response

        backend = A1111ImageGenerationBackend("http://localhost:7860/sdapi/v1/txt2img", 30, post)

        result = backend.generate(request(enable_hr=True, hr_upscaler="4x-ultrasharp"))

        self.assertEqual(result, image)
        self.assertTrue(response.status_checked)
        self.assertEqual(calls[0][0], "http://localhost:7860/sdapi/v1/txt2img")
        self.assertEqual(calls[0][1]["timeout"], 30)
        self.assertEqual(calls[0][1]["json"]["cfg_scale"], 6.5)
        self.assertTrue(calls[0][1]["json"]["save_images"])
        self.assertEqual(calls[0][1]["json"]["override_settings"], {
            "sd_model_checkpoint": "model.safetensors",
            "sd_vae": "Automatic",
        })
        self.assertTrue(calls[0][1]["json"]["enable_hr"])

    # {
    # 責務: [ test_comfyui_selected_vae_loader_is_connected_to_all_vae_consumers: 選択された VAE ローダーがすべての VAE 利用ノードへ接続されることを確認する ]
    # 処理: [ 1: VAE 選択付きの ComfyUI ワークフローを作る, 2: VAE ローダーの接続を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_comfyui_selected_vae_loader_is_connected_to_all_vae_consumers(self):
        workflow = {
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "model.safetensors"}},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "11": {"class_type": "VAEEncode", "inputs": {"pixels": ["12", 0], "vae": ["4", 2]}},
        }

        ComfyUIClient._apply_vae_selection(workflow, "vae.safetensors")

        self.assertEqual(workflow["12"], {
            "class_type": "VAELoader", "inputs": {"vae_name": "vae.safetensors"},
        })
        self.assertEqual(workflow["8"]["inputs"]["vae"], ["12", 0])
        self.assertEqual(workflow["11"]["inputs"]["vae"], ["12", 0])

    # {
    # 責務: [ test_comfyui_selection_updates_existing_vae_loader: 既存の VAE ローダーが選択内容で更新されることを確認する ]
    # 処理: [ 1: 既存の VAE ローダーを含むワークフローを用意する, 2: 選択内容で更新する, 3: 既存ローダーの値が変わることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_comfyui_selection_updates_existing_vae_loader(self):
        workflow = {
            "61": {"class_type": "VAELoader", "inputs": {"vae_name": "old.safetensors"}},
            "62": {"class_type": "VAEDecode", "inputs": {"samples": ["1", 0], "vae": ["61", 0]}},
        }

        ComfyUIClient._apply_vae_selection(workflow, "chosen.safetensors")

        self.assertEqual(workflow["61"]["inputs"]["vae_name"], "chosen.safetensors")
        self.assertEqual(workflow["62"]["inputs"]["vae"], ["61", 0])
    # {
    # 責務: [ test_a1111_uses_explicit_vae_when_selected: VAE が明示選択されていれば A1111 の要求にその VAE が使われることを確認する ]
    # 処理: [ 1: VAE を明示して要求を組み立てる, 2: 要求に指定 VAE が含まれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_uses_explicit_vae_when_selected(self):
        response = FakeResponse({"images": []})
        calls = []
        backend = A1111ImageGenerationBackend(
            "http://localhost:7860/sdapi/v1/txt2img", 30,
            lambda url, **kwargs: (calls.append((url, kwargs)) or response),
        )

        backend.generate(request(vae_name="vae.safetensors"))

        self.assertEqual(calls[0][1]["json"]["override_settings"]["sd_vae"], "vae.safetensors")
    # {
    # 責務: [ test_a1111_does_not_send_request_when_already_cancelled: 生成の前にキャンセル済みならば A1111 へ要求を送らないことを確認する ]
    # 処理: [ 1: キャンセル済みの停止イベントを用意する, 2: 生成を開始する, 3: 送信が行われないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_does_not_send_request_when_already_cancelled(self):
        called = []
        stopped = Event()
        stopped.set()
        backend = A1111ImageGenerationBackend("url", 30, lambda *args, **kwargs: called.append(True))

        self.assertIsNone(backend.generate(request(), stopped))
        self.assertEqual(called, [])

    # {
    # 責務: [ test_comfyui_maps_request_to_existing_client: ComfyUI の要求が既存クライアントの txt2img 呼び出しへ正しく対応付けられることを確認する ]
    # 処理: [ 1: 模擬クライアントを差し込む, 2: 要求を変換して実行する, 3: txt2img の引数を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_comfyui_maps_request_to_existing_client(self):
        instances = []

        # {
        # 責務: [ FakeClient: ComfyUI クライアントの代わりに呼び出しを記録する模擬クライアントを表す ]
        # フィールド: [ ]
        # }
        class FakeClient:
            # {
            # 責務: [ __init__: 模擬クライアントの接続先とタイムアウトを保持する ]
            # 処理: [ 1: 接続先とタイムアウトを保持する ]
            # 引数: [ api_url: 接続先, timeout: タイムアウト秒数 ]
            # 戻り値: [ ]
            # }
            def __init__(self, api_url, timeout):
                instances.append((api_url, timeout))

            # {
            # 責務: [ txt2img: テキストから画像の呼び出しを模擬し、受け取った引数を返す ]
            # 処理: [ 1: 受け取った引数を記録する, 2: 模擬の生成結果を返す ]
            # 引数: [ args: 位置引数, kwargs: キーワード引数 ]
            # 戻り値: [ result: 模擬の生成結果 ]
            # }
            def txt2img(self, **kwargs):
                self.arguments = kwargs
                return b"comfy-image"

        backend = ComfyUIImageGenerationBackend("http://localhost:8188", 40, FakeClient)
        stop_event = Event()
        generation_request = request(enable_hr=True, workflow_path="flow.json", model_overrides={"4:ckpt_name": "other.safetensors"}, vae_name="vae.safetensors")

        result = backend.generate(generation_request, stop_event)

        self.assertEqual(result, b"comfy-image")
        self.assertEqual(instances, [("http://localhost:8188", 40)])
        self.assertEqual(backend.client.arguments["prompt"], "portrait")
        self.assertEqual(backend.client.arguments["workflow_path"], "flow.json")
        self.assertIs(backend.client.arguments["stop_event"], stop_event)
        self.assertEqual(backend.client.arguments["model_overrides"], {"4:ckpt_name": "other.safetensors"})
        self.assertEqual(backend.client.arguments["vae_name"], "vae.safetensors")

    # {
    # 責務: [ test_a1111_img2img_encodes_source_image_and_maps_settings: A1111 の画像から画像の要求で、元画像の符号化と設定の対応付けが行われることを確認する ]
    # 処理: [ 1: 元画像と設定を用意する, 2: 画像から画像の要求を送る, 3: 送信本文の画像と設定を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_img2img_encodes_source_image_and_maps_settings(self):
        source_image = b"source-image"
        response = FakeResponse({"images": [base64.b64encode(b"result-image").decode("ascii")]})
        calls = []

        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "source.png"
            image_path.write_bytes(source_image)
            backend = A1111ImageGenerationBackend(
                "http://localhost:7860/sdapi/v1/img2img",
                25,
                lambda url, **kwargs: (calls.append((url, kwargs)) or response),
            )
            img_request = ImageToImageRequest(
                image_path=image_path,
                prompt="portrait",
                negative="low quality",
                checkpoint="model.safetensors",
                steps=20,
                cfg=5.5,
                sampler="Euler a",
                denoise=0.6,
                width=640,
                height=832,
            )

            result = backend.generate_from_image(img_request)

        self.assertEqual(result, b"result-image")
        self.assertEqual(calls[0][1]["json"]["init_images"], [base64.b64encode(source_image).decode("ascii")])
        self.assertEqual(calls[0][1]["json"]["denoising_strength"], 0.6)
        self.assertEqual(calls[0][1]["timeout"], 25)

    # {
    # 責務: [ test_comfyui_img2img_passes_image_path_and_stop_event: ComfyUI の画像から画像で、画像パスと停止イベントが呼び出し先へ渡ることを確認する ]
    # 処理: [ 1: 元画像パスと停止イベントを用意する, 2: 模擬クライアントで実行する, 3: 引数が渡ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_comfyui_img2img_passes_image_path_and_stop_event(self):
        # {
        # 責務: [ FakeClient: 画像から画像の呼び出しを記録する模擬クライアントを表す ]
        # フィールド: [ ]
        # }
        class FakeClient:
            # {
            # 責務: [ __init__: 模擬クライアントの接続先とタイムアウトを受け取るが、内部では保持しない ]
            # 処理: [ 1: 何も保持しない ]
            # 引数: [ _url: 接続先（未使用）, _timeout: タイムアウト秒数（未使用） ]
            # 戻り値: [ ]
            # }
            def __init__(self, _url, _timeout):
                self.arguments = None

            # {
            # 責務: [ img2img: 画像から画像の呼び出しを模擬し、受け取った引数を返す ]
            # 処理: [ 1: 受け取った引数を記録する, 2: 模擬の生成結果を返す ]
            # 引数: [ args: 位置引数, kwargs: キーワード引数 ]
            # 戻り値: [ result: 模擬の生成結果 ]
            # }
            def img2img(self, **kwargs):
                self.arguments = kwargs
                return b"comfy-img2img"

        backend = ComfyUIImageGenerationBackend("http://localhost:8188", 60, FakeClient)
        image_path = Path("input.png")
        stop_event = Event()
        img_request = ImageToImageRequest(
            image_path=image_path,
            prompt="portrait",
            negative="",
            checkpoint="model.safetensors",
            steps=20,
            cfg=5.5,
            sampler="euler",
            denoise=0.65,
            width=640,
            height=832,
        )

        self.assertEqual(backend.generate_from_image(img_request, stop_event), b"comfy-img2img")
        self.assertEqual(backend.client.arguments["image_path"], image_path)
        self.assertIs(backend.client.arguments["stop_event"], stop_event)
        self.assertEqual(backend.client.arguments["denoise"], 0.65)
        self.assertEqual(backend.client.arguments["vae_name"], "")

    # {
    # 責務: [ test_a1111_interrupt_uses_service_root_and_declares_capabilities: A1111 の中断がサービスのルート URL を使い、機能を宣言することを確認する ]
    # 処理: [ 1: 中断要求を送る, 2: 送信先がサービスのルートであることを確認する, 3: 機能宣言を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_a1111_interrupt_uses_service_root_and_declares_capabilities(self):
        calls = []
        response = FakeResponse({})
        backend = A1111ImageGenerationBackend(
            "http://localhost:7860/sdapi/v1/img2img",
            30,
            lambda url, **kwargs: (calls.append((url, kwargs)) or response),
        )

        backend.interrupt()

        self.assertEqual(calls[0][0], "http://localhost:7860/sdapi/v1/interrupt")
        self.assertEqual(calls[0][1]["timeout"], 10)
        self.assertTrue(backend.capabilities.supports("img2img"))
        self.assertFalse(backend.capabilities.supports("workflow"))

    # {
    # 責務: [ test_comfyui_interrupt_delegates_and_declares_workflow_support: ComfyUI の中断が既存クライアントへ委譲され、ワークフロー対応を宣言することを確認する ]
    # 処理: [ 1: 模擬クライアントで中断を実行する, 2: 委譲されたことを確認する, 3: ワークフロー対応の宣言を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_comfyui_interrupt_delegates_and_declares_workflow_support(self):
        # {
        # 責務: [ FakeClient: 中断の委譲を記録する模擬クライアントを表す ]
        # フィールド: [ ]
        # }
        class FakeClient:
            # {
            # 責務: [ __init__: 模擬クライアントの接続先とタイムアウトを受け取るが、内部では保持しない ]
            # 処理: [ 1: 何も保持しない ]
            # 引数: [ _url: 接続先（未使用）, _timeout: タイムアウト秒数（未使用） ]
            # 戻り値: [ ]
            # }
            def __init__(self, _url, _timeout):
                self.interrupted = False

            # {
            # 責務: [ interrupt: 中断要求を模擬し、呼び出されたことを記録する ]
            # 処理: [ 1: 呼び出されたことを記録する ]
            # 引数: [ ]
            # 戻り値: [ ]
            # }
            def interrupt(self):
                self.interrupted = True

        backend = ComfyUIImageGenerationBackend("http://localhost:8188", 60, FakeClient)

        backend.interrupt()

        self.assertTrue(backend.client.interrupted)
        self.assertTrue(backend.capabilities.supports("workflow"))
        self.assertTrue(backend.capabilities.supports("interrupt"))

    # {
    # 責務: [ test_factory_selects_supported_backend_and_rejects_unknown: ファクトリが対応バックエンドを選び、未知の名前を拒否することを確認する ]
    # 処理: [ 1: 対応バックエンド名で生成する, 2: 未知の名前で生成を試す, 3: 未知の名前が拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_factory_selects_supported_backend_and_rejects_unknown(self):
        post = lambda *args, **kwargs: FakeResponse({"images": []})
        self.assertIsInstance(
            create_image_generation_backend("a1111", "url", 1, request_post=post),
            A1111ImageGenerationBackend,
        )
        with self.assertRaises(ValueError):
            create_image_generation_backend("unknown", "url", 1, request_post=post)


if __name__ == "__main__":
    unittest.main()
