"""ComfyUI txt2img and img2img API adapter."""

from __future__ import annotations

from threading import Event
from typing import Callable

from .comfy_ui_client import ComfyUIClient
from .image_to_image_request import ImageToImageRequest
from .generation_capabilities import GenerationCapabilities
from .text_to_image_request import TextToImageRequest


# {
# 責務: [ ComfyUIImageGenerationBackend: ComfyUIClientを使い共通の画像生成契約を実装する ]
# フィールド: [ client: ComfyUIとの通信を行うClient, CAPABILITIES: 対応機能の定義 ]
# 処理: [ 1: テキスト生成要求をClientの引数へ写す, 2: 入力画像付き要求をClientの引数へ写す, 3: 中断要求をClientへ委譲する ]
# }
class ComfyUIImageGenerationBackend:
    CAPABILITIES = GenerationCapabilities(frozenset({
        "txt2img", "img2img", "interrupt", "hires_fix", "model_catalog",
        "sampler_catalog", "upscaler_catalog", "workflow", "model_overrides",
    }))

    # {
    # 責務: [ __init__: ComfyUI接続用のClientを作って保持する ]
    # 処理: [ 1: client_factoryで接続先とタイムアウトを渡しClientを作る, 2: 作成したClientを保存する ]
    # 引数: [ api_url: ComfyUIのURL, timeout: タイムアウト秒数, client_factory: Clientを作る関数 ]
    # 戻り値: []
    # }
    def __init__(self, api_url: str, timeout: int, client_factory: Callable[..., ComfyUIClient] = ComfyUIClient) -> None:
        self.client = client_factory(api_url, timeout)

    # {
    # 責務: [ capabilities: ComfyUIバックエンドの対応機能を返す ]
    # 処理: [ 1: CAPABILITIESを返す ]
    # 引数: []
    # 戻り値: [ capabilities: 生成機能の定義 ]
    # }
    @property
    def capabilities(self) -> GenerationCapabilities:
        return self.CAPABILITIES

    # {
    # 責務: [ interrupt: ComfyUIの実行中生成の中断を要求する ]
    # 処理: [ 1: Clientのinterruptへ委譲する ]
    # 引数: []
    # 戻り値: []
    # }
    def interrupt(self) -> None:
        self.client.interrupt()

    # {
    # 責務: [ generate: テキストから1枚生成し、画像のバイト列を返す ]
    # 処理: [ 1: 要求の値をClientのtxt2img引数へ写す, 2: 停止要求を渡す, 3: 生成結果を返す ]
    # 引数: [ request: テキストから生成する要求, stop_event: 停止要求Event（省略可） ]
    # 戻り値: [ image: 画像のバイト列（停止や失敗時はNone） ]
    # }
    def generate(self, request: TextToImageRequest, stop_event: Event | None = None) -> bytes | None:
        return self.client.txt2img(
            prompt=request.prompt,
            negative=request.negative,
            checkpoint=request.checkpoint,
            steps=request.steps,
            cfg=request.cfg,
            sampler=request.sampler,
            width=request.width,
            height=request.height,
            stop_event=stop_event,
            enable_hr=request.enable_hr,
            hr_scale=request.hr_scale,
            hr_upscaler=request.hr_upscaler,
            hr_second_pass_steps=request.hr_second_pass_steps,
            denoising_strength=request.denoising_strength,
            workflow_path=request.workflow_path,
            model_overrides=request.model_overrides,
            vae_name=request.vae_name,
        )

    # {
    # 責務: [ generate_from_image: 入力画像から1枚生成し、画像のバイト列を返す ]
    # 処理: [ 1: 要求の値をClientのimg2img引数へ写す, 2: 停止要求を渡す, 3: 生成結果を返す ]
    # 引数: [ request: 画像から生成する要求, stop_event: 停止要求Event（省略可） ]
    # 戻り値: [ image: 画像のバイト列（停止や失敗時はNone） ]
    # }
    def generate_from_image(self, request: ImageToImageRequest, stop_event: Event | None = None) -> bytes | None:
        return self.client.img2img(
            image_path=request.image_path,
            prompt=request.prompt,
            negative=request.negative,
            checkpoint=request.checkpoint,
            steps=request.steps,
            cfg=request.cfg,
            sampler=request.sampler,
            denoise=request.denoise,
            width=request.width,
            height=request.height,
            vae_name=request.vae_name,
            stop_event=stop_event,
        )
