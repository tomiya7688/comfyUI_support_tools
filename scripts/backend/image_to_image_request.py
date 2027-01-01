"""Backend-neutral inputs for one img2img generation request."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


# {
# 責務: [ ImageToImageRequest: 画像から画像生成に必要な入力値をまとめる ]
# フィールド: [ image_path: 入力画像のパス, prompt: 正プロンプト, negative: 負プロンプト, checkpoint: モデル名, steps: ステップ数, cfg: CFG値, sampler: sampler名, denoise: ノイズ除去強度, width: 画像幅, height: 画像高さ, vae_name: 使用するVAE名（空なら未指定） ]
# }
@dataclass(frozen=True)
class ImageToImageRequest:
    image_path: Path
    prompt: str
    negative: str
    checkpoint: str
    steps: int
    cfg: float
    sampler: str
    denoise: float
    width: int
    height: int
    vae_name: str = ""
