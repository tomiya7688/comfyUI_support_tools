"""キャラクターアニメーションの開始要求（元画像・prompt・モード・強度）を検証する純粋ロジック。

生成モデル・ComfyUI・GPUを呼ばない。元画像は1枚から開始でき、先頭の画像を正準（canonical）とみなす。
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .frame_plan import MAX_DURATION_SECONDS, MAX_FPS, MIN_DURATION_SECONDS, MIN_FPS

# 動きの種類（モード）。Precision 系は小さな動きを決定的に扱う経路、それ以外は生成系の経路へ送る。
MODE_PRECISION_IDLE = "precision_idle"
MODE_EXPRESSION = "expression"
MODE_POSE_FULL_BODY = "pose_full_body"
MODE_PROMPT_VIEW = "prompt_view"
VALID_MODES = frozenset(
    {MODE_PRECISION_IDLE, MODE_EXPRESSION, MODE_POSE_FULL_BODY, MODE_PROMPT_VIEW}
)

# 参考画像の上限。第1段階では正準画像＋補助数枚までに限る。
MAX_REFERENCE_IMAGES = 8
MAX_PROMPT_LENGTH = 2000


# {
#   責務: [AnimationRequest: キャラクターアニメーションの開始要求を保持する]
#   フィールド: [
#     reference_images: 参考画像のパス（先頭が正準画像。1枚以上 MAX_REFERENCE_IMAGES 枚以下）
#     prompt: 生成の指示文（空文字可）
#     negative_prompt: 避ける指示文（空文字可）
#     mode: 動きの種類（VALID_MODES のいずれか）
#     duration_seconds: 長さ（秒）
#     fps: フレームレート（整数）
#     motion_strength: 動きの強さ（0以上1以下）
#     identity_strength: 元画像の同一性を保つ強さ（0以上1以下）
#     seed: 乱数シード（整数）
#     backend_name: 指定する backend 名（None なら能力から自動選択）
#   ]
# }
@dataclass(frozen=True)
class AnimationRequest:
    reference_images: tuple[str, ...]
    prompt: str
    duration_seconds: float
    fps: int
    mode: str = MODE_PRECISION_IDLE
    negative_prompt: str = ""
    motion_strength: float = 0.5
    identity_strength: float = 0.8
    seed: int = 0
    backend_name: str | None = None


# {
#   責務: [_check_unit_interval: 0以上1以下の実数であることを検証する]
#   処理: [
#     1: bool以外の有限な数値か確認する
#     2: 0以上1以下か確認する
#   ]
#   引数: [
#     value: 検証する値
#     name: エラー文に出す引数名
#   ]
#   戻り値: [なし]
#   エラー: [ValueError: 数値でない、有限でない、または範囲外の場合]
# }
def _check_unit_interval(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} は数値で指定してください")
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} は0以上1以下で指定してください")


# {
#   責務: [validate_animation_request: 開始要求を検証し、問題がなければそのまま返す]
#   処理: [
#     1: 参考画像が1枚以上 MAX_REFERENCE_IMAGES 枚以下で、各要素が空でない文字列か確認する
#     2: prompt と negative_prompt が文字列で、長さが上限以下か確認する
#     3: mode が既知の動きの種類か確認する
#     4: 長さと fps が frame_plan の許容範囲内か確認する
#     5: motion_strength と identity_strength が0以上1以下か確認する
#     6: seed が整数か確認する
#   ]
#   引数: [
#     request: 検証する AnimationRequest
#   ]
#   戻り値: [検証済みの request（同一オブジェクト）]
#   エラー: [ValueError: 不正な入力の場合]
# }
def validate_animation_request(request: AnimationRequest) -> AnimationRequest:
    images = request.reference_images
    if not isinstance(images, tuple) or not 1 <= len(images) <= MAX_REFERENCE_IMAGES:
        raise ValueError(f"参考画像は1枚以上{MAX_REFERENCE_IMAGES}枚以下で指定してください")
    if any(not isinstance(path, str) or not path.strip() for path in images):
        raise ValueError("参考画像のパスは空でない文字列で指定してください")
    for text, name in ((request.prompt, "prompt"), (request.negative_prompt, "negative_prompt")):
        if not isinstance(text, str) or len(text) > MAX_PROMPT_LENGTH:
            raise ValueError(f"{name} は{MAX_PROMPT_LENGTH}文字以下の文字列で指定してください")
    if request.mode not in VALID_MODES:
        raise ValueError(f"未知の mode です: {request.mode}")
    duration = request.duration_seconds
    if isinstance(duration, bool) or not isinstance(duration, (int, float)):
        raise ValueError("duration_seconds は数値で指定してください")
    if not MIN_DURATION_SECONDS <= duration <= MAX_DURATION_SECONDS:
        raise ValueError("duration_seconds の範囲が不正です")
    if isinstance(request.fps, bool) or not isinstance(request.fps, int):
        raise ValueError("fps は整数で指定してください")
    if not MIN_FPS <= request.fps <= MAX_FPS:
        raise ValueError("fps の範囲が不正です")
    _check_unit_interval(request.motion_strength, "motion_strength")
    _check_unit_interval(request.identity_strength, "identity_strength")
    if isinstance(request.seed, bool) or not isinstance(request.seed, int):
        raise ValueError("seed は整数で指定してください")
    return request
