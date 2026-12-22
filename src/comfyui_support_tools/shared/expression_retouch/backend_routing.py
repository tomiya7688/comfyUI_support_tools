"""Expression Retouch の backend capability と backend 選択（純粋ロジック）。

backend 名と能力の宣言だけを扱い、backend の呼び出し・モデル読込・VRAM 計測は行わない。
選択は能力の一致だけで決め、同じ条件・同じ登録順からは必ず同じ backend を返す。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from comfyui_support_tools.shared.expression_retouch.edit_request import (
    STYLE_ANIME,
    STYLE_MODES,
    STYLE_PHOTO,
)
from comfyui_support_tools.shared.expression_retouch.expression_presets import validate_number

# 同一性の参照画像を必要とする同一性保持の強さの下限。
IDENTITY_REFERENCE_THRESHOLD = 0.5
MIN_MAX_RESOLUTION = 64


# {
#   責務: [ExpressionRetouchBackend: 1つの編集 backend の能力宣言を保持する]
#   フィールド: [
#     name: backend の識別名（登録内で一意）
#     supports_anime: anime 画像の編集に対応するか
#     supports_photo: 実写画像の編集に対応するか
#     local_mask: マスクによる局所編集に対応するか
#     identity_reference: 同一性の参照画像を使えるか
#     instruction_edit: 指示文による画像編集に対応するか
#     max_resolution: 扱える画像の長辺の上限（ピクセル）
#     recommended_vram_gb: 推奨 VRAM（GB、目安の宣言値）
#   ]
#   処理: [
#     1: 名前・真偽値・解像度・VRAM の型と範囲を検証する
#   ]
#   エラー: [ValueError: いずれかの値が不正な場合]
# }
@dataclass(frozen=True)
class ExpressionRetouchBackend:
    name: str
    supports_anime: bool
    supports_photo: bool
    local_mask: bool
    identity_reference: bool
    instruction_edit: bool
    max_resolution: int
    recommended_vram_gb: float

    # {
    #   責務: [__post_init__: 生成直後に backend 宣言の値を検証する]
    #   処理: [
    #     1: name が空でない文字列か検証する
    #     2: 真偽値の能力フィールドが bool か検証する
    #     3: max_resolution が下限以上の整数か検証する
    #     4: recommended_vram_gb が正の有限数か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("backend の name は空でない文字列で指定してください")
        for flag_name in (
            "supports_anime",
            "supports_photo",
            "local_mask",
            "identity_reference",
            "instruction_edit",
        ):
            if not isinstance(getattr(self, flag_name), bool):
                raise ValueError(f"{flag_name} は bool で指定してください")
        if isinstance(self.max_resolution, bool) or not isinstance(self.max_resolution, int):
            raise ValueError("max_resolution は整数で指定してください")
        if self.max_resolution < MIN_MAX_RESOLUTION:
            raise ValueError(f"max_resolution は {MIN_MAX_RESOLUTION} 以上で指定してください")
        validate_number("recommended_vram_gb", self.recommended_vram_gb, 0.0, 1e6)
        if self.recommended_vram_gb <= 0:
            raise ValueError("recommended_vram_gb は正の値で指定してください")


# {
#   責務: [EditRequirements: 編集に必要な backend の能力条件を保持する]
#   フィールド: [
#     style_mode: 編集方式（anime / photo）
#     image_max_side: 入力画像の長辺（ピクセル）
#     needs_local_mask: マスクによる局所編集が必要か
#     needs_identity_reference: 同一性の参照画像が必要か
#   ]
#   処理: [
#     1: 編集方式・長辺・真偽値を検証する
#   ]
#   エラー: [ValueError: いずれかの値が不正な場合]
# }
@dataclass(frozen=True)
class EditRequirements:
    style_mode: str
    image_max_side: int
    needs_local_mask: bool
    needs_identity_reference: bool

    # {
    #   責務: [__post_init__: 生成直後に能力条件の値を検証する]
    #   処理: [
    #     1: style_mode が既知の編集方式か検証する
    #     2: image_max_side が正の整数か検証する
    #     3: 真偽値フィールドが bool か検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [ValueError: いずれかの値が不正な場合]
    # }
    def __post_init__(self) -> None:
        if self.style_mode not in STYLE_MODES:
            raise ValueError(f"未知の編集方式です: {self.style_mode!r}")
        if isinstance(self.image_max_side, bool) or not isinstance(self.image_max_side, int):
            raise ValueError("image_max_side は整数で指定してください")
        if self.image_max_side <= 0:
            raise ValueError("image_max_side は正の整数で指定してください")
        if not isinstance(self.needs_local_mask, bool) or not isinstance(
            self.needs_identity_reference, bool
        ):
            raise ValueError("needs_* は bool で指定してください")


# {
#   責務: [requirements_for: 編集方式・同一性強度・画像サイズから能力条件を組み立てる]
#   処理: [
#     1: 局所編集は表情の局所化のため常にマスクを必要とする
#     2: 同一性保持の強さが閾値以上なら参照画像を必要とする
#     3: EditRequirements を生成する（検証は生成時に行う）
#   ]
#   引数: [
#     style_mode: 編集方式（anime / photo）
#     identity_strength: 同一性保持の強さ（0 以上 1 以下）
#     image_max_side: 入力画像の長辺（ピクセル）
#   ]
#   戻り値: [EditRequirements]
#   エラー: [ValueError: 入力値が不正な場合]
# }
def requirements_for(
    style_mode: str, identity_strength: float, image_max_side: int
) -> EditRequirements:
    validate_number("identity_strength", identity_strength, 0.0, 1.0)
    return EditRequirements(
        style_mode=style_mode,
        image_max_side=image_max_side,
        needs_local_mask=True,
        needs_identity_reference=identity_strength >= IDENTITY_REFERENCE_THRESHOLD,
    )


# {
#   責務: [validate_registry: backend 登録の名前が一意であることを検証する]
#   処理: [
#     1: 登録を先頭から順に見て、名前の重複を確認する
#   ]
#   引数: [backends: 検証する backend の列]
#   戻り値: []
#   エラー: [ValueError: 同じ name の backend が複数ある場合]
# }
def validate_registry(backends: Sequence[ExpressionRetouchBackend]) -> None:
    seen: set[str] = set()
    for backend in backends:
        if backend.name in seen:
            raise ValueError(f"backend 名が重複しています: {backend.name!r}")
        seen.add(backend.name)


# {
#   責務: [is_capable: backend が能力条件をすべて満たすかを判定する]
#   処理: [
#     1: 編集方式に対応する anime / photo の能力を確認する
#     2: マスク・参照画像が必要な場合にその能力を確認する
#     3: 長辺が backend の最大解像度以内か確認する
#   ]
#   引数: [
#     backend: 判定対象の backend 宣言
#     requirements: 必要な能力条件
#   ]
#   戻り値: [すべて満たせば True]
# }
def is_capable(backend: ExpressionRetouchBackend, requirements: EditRequirements) -> bool:
    if requirements.style_mode == STYLE_ANIME and not backend.supports_anime:
        return False
    if requirements.style_mode == STYLE_PHOTO and not backend.supports_photo:
        return False
    if requirements.needs_local_mask and not backend.local_mask:
        return False
    if requirements.needs_identity_reference and not backend.identity_reference:
        return False
    return backend.max_resolution >= requirements.image_max_side


# {
#   責務: [select_backend: 能力条件を満たす最初の backend を登録順に選ぶ]
#   処理: [
#     1: 登録の名前が一意か検証する
#     2: 登録順に is_capable で判定する
#     3: 最初に満たした backend を返す
#   ]
#   引数: [
#     backends: 優先順に並んだ backend 登録
#     requirements: 必要な能力条件
#   ]
#   戻り値: [選ばれた ExpressionRetouchBackend]
#   エラー: [ValueError: 登録が重複している、または条件を満たす backend が無い場合]
# }
def select_backend(
    backends: Sequence[ExpressionRetouchBackend], requirements: EditRequirements
) -> ExpressionRetouchBackend:
    validate_registry(backends)
    for backend in backends:
        if is_capable(backend, requirements):
            return backend
    raise ValueError("条件を満たす backend がありません")
