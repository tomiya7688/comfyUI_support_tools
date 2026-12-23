"""Qwen-Image 系の モデル世代（family）と標準 Workflow Preset の定義データ。

重み・workflow JSON・ComfyUI を読まず、定義だけを持つ。ファイル名は未確認のため None とし、
実機での確認と workflow の同梱は後続段階で行う。ライセンス情報は Issue #266 本文の記載に基づく。
"""

from __future__ import annotations

from .registry import WorkflowPresetRegistry
from .schema import (
    CAPABILITY_IMAGE_EDIT,
    CAPABILITY_MULTI_REFERENCE_EDIT,
    CAPABILITY_RGBA_OUTPUT,
    CAPABILITY_TXT2IMG,
    COMMERCIAL_ALLOWED,
    COMMERCIAL_NON_COMMERCIAL_ONLY,
    PARAMETER_KINDS,
    ROLE_DIFFUSION_MODEL,
    ROLE_TEXT_ENCODER,
    ROLE_VAE,
    ExposedParameter,
    ModelComponent,
    ModelFamilySpec,
    WorkflowPresetSpec,
)

# Apache-2.0 の表記。旧 Qwen-Image 系の共通ライセンス。
_APACHE_2_0 = "Apache-2.0"
_APACHE_URL = "https://www.apache.org/licenses/LICENSE-2.0"
_QWEN_IMAGE_URL = "https://github.com/QwenLM/Qwen-Image"
_QWEN_IMAGE_21_URL = "https://github.com/QwenLM/Qwen-Image-2.1"
_QWEN_RESEARCH_LICENSE = "Qwen RESEARCH LICENSE AGREEMENT"
_SOURCE_NOTE = "Issue #266 本文の記載に基づく。原典のライセンス本文との照合は未確認"


# {
#   責務: [_family: 旧 Qwen-Image 系（Apache-2.0）のモデル世代定義を作る]
#   処理: [
#     1: 世代ごとの能力と参照先を引数から組み立てる
#     2: 重みを標準配布へ同梱しない既定値で ModelFamilySpec を返す
#   ]
#   引数: [
#     family: 世代の識別子
#     display_name: 表示名
#     capabilities: 対応する能力の集合
#     source_url: 世代の公式リポジトリの参照先
#   ]
#   戻り値: [
#     spec: 旧 Qwen-Image 系のモデル世代定義
#   ]
# }
def _family(
    family: str, display_name: str, capabilities: frozenset[str], source_url: str
) -> ModelFamilySpec:
    return ModelFamilySpec(
        family=family,
        display_name=display_name,
        capabilities=capabilities,
        license_name=_APACHE_2_0,
        license_url=_APACHE_URL,
        commercial_use=COMMERCIAL_ALLOWED,
        weights_bundled=False,
        license_note=f"公式: {source_url}。重みは標準配布物へ同梱しない（利用者が導入する）",
        source_note=_SOURCE_NOTE,
    )


# 登録するモデル世代。Qwen-Image-2.1 は Research License のため、旧世代と別の条件で記録する。
QWEN_IMAGE_FAMILIES: tuple[ModelFamilySpec, ...] = (
    _family("qwen-image", "Qwen-Image", frozenset({CAPABILITY_TXT2IMG}), _QWEN_IMAGE_URL),
    _family("qwen-image-2512", "Qwen-Image-2512", frozenset({CAPABILITY_TXT2IMG}), _QWEN_IMAGE_URL),
    _family(
        "qwen-image-edit",
        "Qwen-Image-Edit",
        frozenset({CAPABILITY_IMAGE_EDIT}),
        _QWEN_IMAGE_URL,
    ),
    _family(
        "qwen-image-edit-2509",
        "Qwen-Image-Edit-2509",
        frozenset({CAPABILITY_IMAGE_EDIT, CAPABILITY_MULTI_REFERENCE_EDIT}),
        _QWEN_IMAGE_URL,
    ),
    ModelFamilySpec(
        family="qwen-image-2.1",
        display_name="Qwen-Image-2.1",
        capabilities=frozenset(
            {
                CAPABILITY_TXT2IMG,
                CAPABILITY_IMAGE_EDIT,
                CAPABILITY_MULTI_REFERENCE_EDIT,
                CAPABILITY_RGBA_OUTPUT,
            }
        ),
        license_name=_QWEN_RESEARCH_LICENSE,
        license_url=_QWEN_IMAGE_21_URL,
        commercial_use=COMMERCIAL_NON_COMMERCIAL_ONLY,
        weights_bundled=False,
        license_note="非商用の研究・評価に限る。商用利用には別途の商用ライセンスが必要。重みは同梱せず利用者が導入する",
        source_note=_SOURCE_NOTE,
    ),
)


# {
#   責務: [_param: アプリ共通語彙のパラメータ定義を、種類を語彙から引いて作る]
#   処理: [
#     1: id に対応する種類を共通語彙から引く
#     2: 表示名・必須・既定値・範囲・選択肢を合わせて ExposedParameter を返す
#   ]
#   引数: [
#     id: アプリ共通語彙のパラメータ id
#     label: 表示名
#     required: 実行に必須か
#     default: 既定値（無ければ None）
#     minimum: 数値の下限
#     maximum: 数値の上限
#   ]
#   戻り値: [
#     param: 露出パラメータの定義
#   ]
# }
def _param(
    id: str,
    label: str,
    required: bool = False,
    default: object = None,
    minimum: float | None = None,
    maximum: float | None = None,
) -> ExposedParameter:
    return ExposedParameter(
        id=id,
        kind=PARAMETER_KINDS[id],
        label=label,
        required=required,
        default=default,
        minimum=minimum,
        maximum=maximum,
    )


# {
#   責務: [_base_components: 拡散モデル・テキストエンコーダ・VAE の未確認の部品一覧を作る]
#   処理: [
#     1: 3 つの必須部品をファイル名未確認（None）で並べる
#   ]
#   引数: []
#   戻り値: [
#     components: 必須部品の tuple
#   ]
# }
def _base_components() -> tuple[ModelComponent, ...]:
    return (
        ModelComponent(role=ROLE_DIFFUSION_MODEL, filename=None),
        ModelComponent(role=ROLE_TEXT_ENCODER, filename=None),
        ModelComponent(role=ROLE_VAE, filename=None),
    )


# {
#   責務: [_preset: 標準 Workflow Preset 1 件の定義を、共通の部品構成で作る]
#   処理: [
#     1: 共通の必須部品（拡散モデル・テキストエンコーダ・VAE）を付ける
#     2: 引数から Preset 定義を組み立てる
#   ]
#   引数: [
#     preset_id: Preset の識別子
#     title: 表示名
#     family: 対象のモデル世代
#     capabilities: 提供する能力の集合
#     parameters: 露出するパラメータの tuple
#     notes: 補足
#   ]
#   戻り値: [
#     spec: Workflow Preset の定義（workflow_file は未同梱）
#   ]
# }
def _preset(
    preset_id: str,
    title: str,
    family: str,
    capabilities: frozenset[str],
    parameters: tuple[ExposedParameter, ...],
    notes: str,
) -> WorkflowPresetSpec:
    return WorkflowPresetSpec(
        preset_id=preset_id,
        title=title,
        family=family,
        capabilities=capabilities,
        components=_base_components(),
        parameters=parameters,
        workflow_file=None,
        notes=notes,
    )


_TXT2IMG_PARAMS = (
    _param("prompt", "プロンプト", required=True),
    _param("negative_prompt", "ネガティブプロンプト"),
    _param("width", "幅", default=1024, minimum=64),
    _param("height", "高さ", default=1024, minimum=64),
    _param("seed", "シード", default=0, minimum=0),
    _param("steps", "ステップ数", minimum=1),
    _param("cfg", "CFG", minimum=0.0),
    _param("output_count", "出力枚数", default=1, minimum=1),
)

_EDIT_SINGLE_PARAMS = (
    _param("prompt", "編集指示", required=True),
    _param("edit_image", "入力画像", required=True),
    _param("seed", "シード", default=0, minimum=0),
    _param("steps", "ステップ数", minimum=1),
    _param("cfg", "CFG", minimum=0.0),
    _param("output_count", "出力枚数", default=1, minimum=1),
)

_MULTI_REFERENCE_PARAMS = (
    _param("prompt", "編集指示", required=True),
    _param("reference_images", "参照画像（複数）", required=True),
    _param("seed", "シード", default=0, minimum=0),
    _param("steps", "ステップ数", minimum=1),
    _param("cfg", "CFG", minimum=0.0),
    _param("output_count", "出力枚数", default=1, minimum=1),
)

_RGBA_PARAMS = (
    _param("prompt", "プロンプト", required=True),
    _param("seed", "シード", default=0, minimum=0),
    _param("steps", "ステップ数", minimum=1),
    _param("output_count", "出力枚数", default=1, minimum=1),
)

# 標準 Preset の定義。workflow_file は後続段階で ComfyUI 公式 workflow を同梱したときに設定する。
QWEN_IMAGE_PRESETS: tuple[WorkflowPresetSpec, ...] = (
    _preset(
        "qwen-image-txt2img",
        "Qwen-Image テキストから画像",
        "qwen-image",
        frozenset({CAPABILITY_TXT2IMG}),
        _TXT2IMG_PARAMS,
        "Qwen-Image 原版の基本 txt2img",
    ),
    _preset(
        "qwen-image-2512-txt2img",
        "Qwen-Image-2512 テキストから画像",
        "qwen-image-2512",
        frozenset({CAPABILITY_TXT2IMG}),
        _TXT2IMG_PARAMS,
        "Qwen-Image-2512 の txt2img",
    ),
    _preset(
        "qwen-image-edit-single",
        "Qwen-Image-Edit 画像編集（1枚）",
        "qwen-image-edit",
        frozenset({CAPABILITY_IMAGE_EDIT}),
        _EDIT_SINGLE_PARAMS,
        "Qwen-Image-Edit の 1 枚入力の編集",
    ),
    _preset(
        "qwen-image-edit-2509-multi",
        "Qwen-Image-Edit-2509 複数画像編集",
        "qwen-image-edit-2509",
        frozenset({CAPABILITY_IMAGE_EDIT, CAPABILITY_MULTI_REFERENCE_EDIT}),
        _MULTI_REFERENCE_PARAMS,
        "Qwen-Image-Edit-2509 の 1〜3 枚入力の編集",
    ),
    _preset(
        "qwen-image-2.1-txt2img",
        "Qwen-Image-2.1 テキストから画像",
        "qwen-image-2.1",
        frozenset({CAPABILITY_TXT2IMG}),
        _TXT2IMG_PARAMS,
        "Qwen-Image-2.1 の txt2img。非商用ライセンス",
    ),
    _preset(
        "qwen-image-2.1-edit-single",
        "Qwen-Image-2.1 画像編集（1枚）",
        "qwen-image-2.1",
        frozenset({CAPABILITY_IMAGE_EDIT}),
        _EDIT_SINGLE_PARAMS,
        "Qwen-Image-2.1 の 1 枚入力の編集。非商用ライセンス",
    ),
    _preset(
        "qwen-image-2.1-multi-reference-edit",
        "Qwen-Image-2.1 複数参照画像編集",
        "qwen-image-2.1",
        frozenset({CAPABILITY_IMAGE_EDIT, CAPABILITY_MULTI_REFERENCE_EDIT}),
        _MULTI_REFERENCE_PARAMS,
        "Qwen-Image-2.1 の複数参照画像による編集。非商用ライセンス",
    ),
    _preset(
        "qwen-image-2.1-rgba-transparent",
        "Qwen-Image-2.1 透過（RGBA）画像生成",
        "qwen-image-2.1",
        frozenset({CAPABILITY_TXT2IMG, CAPABILITY_RGBA_OUTPUT}),
        _RGBA_PARAMS,
        "Qwen-Image-2.1 のネイティブ透過出力。非商用ライセンス",
    ),
)


# {
#   責務: [build_qwen_image_registry: Qwen-Image 系の世代と標準 Preset を登録した登録簿を作る]
#   処理: [
#     1: 空の登録簿を作る
#     2: モデル世代を順に登録する
#     3: 標準 Preset を順に登録する（世代と能力の整合を登録時に検証する）
#   ]
#   引数: []
#   戻り値: [
#     registry: Qwen-Image 系の定義を持つ登録簿
#   ]
#   エラー: [WorkflowPresetError: 定義が不整合の場合（通常は発生しない）]
# }
def build_qwen_image_registry() -> WorkflowPresetRegistry:
    registry = WorkflowPresetRegistry()
    for family in QWEN_IMAGE_FAMILIES:
        registry.register_family(family)
    for preset in QWEN_IMAGE_PRESETS:
        registry.register_preset(preset)
    return registry
