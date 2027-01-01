"""Common txt2img and img2img generation contract."""

from __future__ import annotations

from threading import Event
from typing import Protocol

from .image_to_image_request import ImageToImageRequest
from .generation_capabilities import GenerationCapabilities
from .text_to_image_request import TextToImageRequest


# {
# 責務: [ ImageGenerationBackend: 画像生成バックエンドが満たす共通の契約を定義する ]
# フィールド: []
# 処理: [ 1: 対応機能を宣言する, 2: テキストから1枚生成する, 3: 入力画像から1枚生成する, 4: 実行中の生成の中断を要求する ]
# }
class ImageGenerationBackend(Protocol):
    # {
    # 責務: [ capabilities: バックエンドの対応機能を返す ]
    # 処理: [ 1: 実装側の機能定義を返す ]
    # 引数: []
    # 戻り値: [ capabilities: 生成機能の定義 ]
    # }
    @property
    def capabilities(self) -> GenerationCapabilities:
        """Declare backend features without exposing its API details."""
        ...

    # {
    # 責務: [ generate: テキストから1枚生成し、符号化済みのバイト列を返す ]
    # 処理: [ 1: 生成要求を実装側へ渡す, 2: 停止要求を確認しながら生成する, 3: 符号化済みの画像を返す ]
    # 引数: [ request: テキストから生成する要求, stop_event: 停止要求Event（省略可） ]
    # 戻り値: [ image: 画像のバイト列（停止や失敗時はNone） ]
    # }
    def generate(self, request: TextToImageRequest, stop_event: Event | None = None) -> bytes | None:
        """Generate one image from text and return its encoded bytes."""
        ...

    # {
    # 責務: [ generate_from_image: 入力画像から1枚生成し、符号化済みのバイト列を返す ]
    # 処理: [ 1: 入力画像付きの生成要求を実装側へ渡す, 2: 停止要求を確認しながら生成する, 3: 符号化済みの画像を返す ]
    # 引数: [ request: 画像から生成する要求, stop_event: 停止要求Event（省略可） ]
    # 戻り値: [ image: 画像のバイト列（停止や失敗時はNone） ]
    # }
    def generate_from_image(self, request: ImageToImageRequest, stop_event: Event | None = None) -> bytes | None:
        """Generate one image from an input image and return encoded bytes."""
        ...

    # {
    # 責務: [ interrupt: 実行中の生成の中断を要求する ]
    # 処理: [ 1: 実装側へ中断を依頼する ]
    # 引数: []
    # 戻り値: []
    # }
    def interrupt(self) -> None:
        """Ask the backend to interrupt its active generation, if any."""
        ...
