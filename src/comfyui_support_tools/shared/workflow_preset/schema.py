"""ComfyUI JSON Workflow Preset のデータ定義（モデル世代・露出パラメータ・Preset本体）と検証。

ComfyUI や GPU、ファイルシステム、通信を使わず、宣言されたデータの型と整合性だけを検査する純粋ロジック。
モデル世代ごとのライセンス情報は、重みの同梱可否を含めて ModelFamilySpec で保持する。
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

# スキーマの版。Preset の定義形式を変えたら値を上げる。
SCHEMA_VERSION = 1

# 生成・編集の能力。Preset は1つ以上の能力を持ち、モデル世代が対応する能力の部分集合でなければならない。
CAPABILITY_TXT2IMG = "txt2img"
CAPABILITY_IMAGE_EDIT = "image_edit"
CAPABILITY_MULTI_REFERENCE_EDIT = "multi_reference_edit"
CAPABILITY_RGBA_OUTPUT = "rgba_output"
CAPABILITY_INPAINT = "inpaint"
CAPABILITY_CONTROLNET = "controlnet"
CAPABILITIES = frozenset(
    {
        CAPABILITY_TXT2IMG,
        CAPABILITY_IMAGE_EDIT,
        CAPABILITY_MULTI_REFERENCE_EDIT,
        CAPABILITY_RGBA_OUTPUT,
        CAPABILITY_INPAINT,
        CAPABILITY_CONTROLNET,
    }
)

# 能力ごとに、露出パラメータのうち少なくとも1つを必要とする id の集合。空の集合は要件なしを表す。
CAPABILITY_REQUIRED_ANY_PARAMETER: Mapping[str, frozenset[str]] = {
    CAPABILITY_TXT2IMG: frozenset({"prompt"}),
    CAPABILITY_IMAGE_EDIT: frozenset({"edit_image", "reference_images"}),
    CAPABILITY_MULTI_REFERENCE_EDIT: frozenset({"reference_images"}),
    CAPABILITY_RGBA_OUTPUT: frozenset(),
    CAPABILITY_INPAINT: frozenset({"mask"}),
    CAPABILITY_CONTROLNET: frozenset({"control_image"}),
}

# アプリ共通のパラメータ語彙。id ごとに入力の種類を固定し、Preset ごとの食い違いを防ぐ。
KIND_TEXT = "text"
KIND_INT = "int"
KIND_FLOAT = "float"
KIND_ENUM = "enum"
KIND_IMAGE = "image"
KIND_IMAGE_LIST = "image_list"
PARAMETER_KINDS: Mapping[str, str] = {
    "prompt": KIND_TEXT,
    "negative_prompt": KIND_TEXT,
    "width": KIND_INT,
    "height": KIND_INT,
    "aspect_ratio": KIND_ENUM,
    "seed": KIND_INT,
    "steps": KIND_INT,
    "cfg": KIND_FLOAT,
    "sampler": KIND_ENUM,
    "scheduler": KIND_ENUM,
    "reference_images": KIND_IMAGE_LIST,
    "edit_image": KIND_IMAGE,
    "mask": KIND_IMAGE,
    "control_image": KIND_IMAGE,
    "model_variant": KIND_ENUM,
    "vae": KIND_ENUM,
    "text_encoder": KIND_ENUM,
    "acceleration_lora": KIND_ENUM,
    "output_count": KIND_INT,
}

# モデル部品の役割。Preset が必要とする拡散モデル・テキストエンコーダ・VAE・LoRA・ControlNet を表す。
ROLE_DIFFUSION_MODEL = "diffusion_model"
ROLE_TEXT_ENCODER = "text_encoder"
ROLE_VAE = "vae"
ROLE_LORA = "lora"
ROLE_CONTROLNET = "controlnet"
COMPONENT_ROLES = frozenset(
    {ROLE_DIFFUSION_MODEL, ROLE_TEXT_ENCODER, ROLE_VAE, ROLE_LORA, ROLE_CONTROLNET}
)

# 商用利用の区分。非商用の重みは標準配布へ同梱しない。
COMMERCIAL_ALLOWED = "allowed"
COMMERCIAL_NON_COMMERCIAL_ONLY = "non_commercial_only"
COMMERCIAL_STATUSES = frozenset({COMMERCIAL_ALLOWED, COMMERCIAL_NON_COMMERCIAL_ONLY})

# id と family の書式。小文字の英数字・ハイフン・アンダースコア・ピリオドだけを許す。
_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.\-]{0,63}$")
_PRESET_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.\-]{0,63}$")


# {
#   責務: [WorkflowPresetError: Preset データの定義または登録が不正なことを表す例外]
#   フィールド: [なし: メッセージのみを持つ]
# }
class WorkflowPresetError(ValueError):
    """Preset データの定義または登録が不正なことを表す例外。"""


# {
#   責務: [
#     ModelFamilySpec: モデル世代（family）の能力とライセンス情報を保持する
#   ]
#   フィールド: [
#     family: 世代の識別子（例: qwen-image-2.1）
#     display_name: 表示名
#     capabilities: この世代が対応する能力の集合
#     license_name: ライセンス名（原典の表記に合わせる）
#     license_url: ライセンスの参照先
#     commercial_use: 商用利用の区分（allowed / non_commercial_only）
#     weights_bundled: 重みを標準配布物へ同梱するか
#     license_note: 利用条件の補足
#     source_note: 情報の出典と確認状況
#   ]
#   処理: [
#     1: family の書式と能力の値を検証する
#     2: 非商用の重みを同梱にしていないか検証する
#   ]
#   エラー: [WorkflowPresetError: 書式不正、未知の能力、非商用なのに同梱の場合]
# }
@dataclass(frozen=True)
class ModelFamilySpec:
    family: str
    display_name: str
    capabilities: frozenset[str]
    license_name: str
    license_url: str
    commercial_use: str
    weights_bundled: bool
    license_note: str = ""
    source_note: str = ""

    # {
    #   責務: [__post_init__: 生成直後にモデル世代の定義を検証する]
    #   処理: [
    #     1: family の書式を検証する
    #     2: 能力が空でなく、既知の値だけか検証する
    #     3: ライセンス名と商用区分を検証する
    #     4: 非商用の重みを標準配布へ同梱していないか検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [WorkflowPresetError: いずれかの検証に失敗した場合]
    # }
    def __post_init__(self) -> None:
        if not _ID_PATTERN.match(self.family):
            raise WorkflowPresetError(f"family の書式が不正です: {self.family!r}")
        if not isinstance(self.capabilities, frozenset) or not self.capabilities:
            raise WorkflowPresetError(
                f"{self.family}: capabilities は空でない frozenset で指定してください"
            )
        unknown = self.capabilities - CAPABILITIES
        if unknown:
            raise WorkflowPresetError(f"{self.family}: 未知の能力です: {sorted(unknown)}")
        if not self.license_name.strip():
            raise WorkflowPresetError(f"{self.family}: license_name は必須です")
        if self.commercial_use not in COMMERCIAL_STATUSES:
            raise WorkflowPresetError(f"{self.family}: 未知の商用区分です: {self.commercial_use!r}")
        # 非商用ライセンスの重みは、標準配布物へ同梱しない方針（Issue #266）に従って拒否する。
        if self.commercial_use == COMMERCIAL_NON_COMMERCIAL_ONLY and self.weights_bundled:
            raise WorkflowPresetError(f"{self.family}: 非商用ライセンスの重みは同梱できません")


# {
#   責務: [
#     ExposedParameter: Preset がアプリへ露出する1つのパラメータ定義を表す
#   ]
#   フィールド: [
#     id: アプリ共通語彙のパラメータ id（例: prompt、seed）
#     kind: 入力の種類（id ごとに固定）
#     label: 表示名
#     required: 実行に必須か
#     default: 既定値（無い場合は None）
#     minimum: 数値の下限（int / float のみ）
#     maximum: 数値の上限（int / float のみ）
#     choices: enum の選択肢
#   ]
#   処理: [
#     1: id が共通語彙に無いか、種類が id と一致するか検証する
#     2: 選択肢・範囲の組み合わせを検証する
#     3: 既定値が種類と範囲に合うか検証する
#   ]
#   エラー: [WorkflowPresetError: 語彙外の id、種類の不一致、範囲や既定値の不正]
# }
@dataclass(frozen=True)
class ExposedParameter:
    id: str
    kind: str
    label: str
    required: bool = False
    default: object = None
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] = ()

    # {
    #   責務: [__post_init__: 露出パラメータの定義を検証する]
    #   処理: [
    #     1: id が共通語彙にあり、種類が一致するか検証する
    #     2: enum の選択肢と数値範囲の組み合わせを検証する
    #     3: 既定値を種類・範囲・選択肢に照らして検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [WorkflowPresetError: いずれかの検証に失敗した場合]
    # }
    def __post_init__(self) -> None:
        if self.id not in PARAMETER_KINDS:
            raise WorkflowPresetError(f"未知のパラメータ id です: {self.id!r}")
        if self.kind != PARAMETER_KINDS[self.id]:
            raise WorkflowPresetError(
                f"{self.id}: 種類は {PARAMETER_KINDS[self.id]!r} である必要があります"
            )
        if self.kind == KIND_ENUM and not self.choices:
            raise WorkflowPresetError(f"{self.id}: enum には選択肢が必要です")
        if self.kind != KIND_ENUM and self.choices:
            raise WorkflowPresetError(f"{self.id}: 選択肢は enum のみ指定できます")
        if self.kind not in (KIND_INT, KIND_FLOAT) and (
            self.minimum is not None or self.maximum is not None
        ):
            raise WorkflowPresetError(f"{self.id}: 範囲は数値のパラメータのみ指定できます")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise WorkflowPresetError(f"{self.id}: minimum が maximum を超えています")
        if self.default is not None:
            _check_default(self)


# {
#   責務: [
#     _check_default: 露出パラメータの既定値が種類・範囲・選択肢に合うか検査する
#   ]
#   処理: [
#     1: 画像の種類に既定値が無いことを確認する
#     2: 種類ごとに値の型を確認する
#     3: 数値の範囲と enum の選択肢を確認する
#   ]
#   引数: [
#     param: 検査する露出パラメータ
#   ]
#   戻り値: []
#   エラー: [WorkflowPresetError: 既定値が定義と合わない場合]
# }
def _check_default(param: ExposedParameter) -> None:
    value = param.default
    if param.kind in (KIND_IMAGE, KIND_IMAGE_LIST):
        raise WorkflowPresetError(f"{param.id}: 画像入力には既定値を指定できません")
    if param.kind == KIND_TEXT and not isinstance(value, str):
        raise WorkflowPresetError(f"{param.id}: 既定値は文字列で指定してください")
    if param.kind == KIND_INT and (isinstance(value, bool) or not isinstance(value, int)):
        raise WorkflowPresetError(f"{param.id}: 既定値は整数で指定してください")
    if param.kind == KIND_FLOAT:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise WorkflowPresetError(f"{param.id}: 既定値は数値で指定してください")
        if not math.isfinite(value):
            raise WorkflowPresetError(f"{param.id}: 既定値は有限の数値で指定してください")
    if param.kind == KIND_ENUM and value not in param.choices:
        raise WorkflowPresetError(f"{param.id}: 既定値が選択肢にありません")
    if param.kind in (KIND_INT, KIND_FLOAT):
        if param.minimum is not None and value < param.minimum:
            raise WorkflowPresetError(f"{param.id}: 既定値が下限より小さいです")
        if param.maximum is not None and value > param.maximum:
            raise WorkflowPresetError(f"{param.id}: 既定値が上限より大きいです")


# {
#   責務: [
#     ModelComponent: Preset が必要とするモデル部品1つ（役割とファイル名）を表す
#   ]
#   フィールド: [
#     role: 部品の役割（COMPONENT_ROLES の値）
#     filename: 期待するファイル名（未確認の場合は None）
#     required: 実行に必須か
#   ]
#   処理: [
#     1: 役割が既知の値か検証する
#     2: ファイル名がある場合は相対的な単純名か検証する
#   ]
#   エラー: [WorkflowPresetError: 未知の役割、またはファイル名の書式不正]
# }
@dataclass(frozen=True)
class ModelComponent:
    role: str
    filename: str | None
    required: bool = True

    # {
    #   責務: [__post_init__: モデル部品の役割とファイル名を検証する]
    #   処理: [
    #     1: 役割が COMPONENT_ROLES にあるか検証する
    #     2: ファイル名が無い場合は未確認として受け入れる
    #     3: ファイル名がパス区切りや親ディレクトリを含まないか検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [WorkflowPresetError: 役割が未知、またはファイル名が不正な場合]
    # }
    def __post_init__(self) -> None:
        if self.role not in COMPONENT_ROLES:
            raise WorkflowPresetError(f"未知のモデル部品の役割です: {self.role!r}")
        if self.filename is None:
            return
        if (
            not self.filename
            or "/" in self.filename
            or "\\" in self.filename
            or ".." in self.filename
        ):
            raise WorkflowPresetError(f"モデル部品のファイル名が不正です: {self.filename!r}")


# {
#   責務: [
#     WorkflowPresetSpec: ComfyUI workflow 1件を用途別の Preset として定義する
#   ]
#   フィールド: [
#     preset_id: Preset の識別子（小文字の英数字・ハイフン・アンダースコア）
#     title: 表示名
#     family: 対象のモデル世代
#     capabilities: この Preset が提供する能力
#     workflow_file: 同梱する workflow JSON の相対ファイル名（未同梱は None）
#     components: 必要なモデル部品
#     parameters: アプリへ露出するパラメータ
#     schema_version: 定義のスキーマ版
#     notes: 補足
#   ]
#   処理: [
#     1: スキーマ版・id・family の書式を検証する
#     2: 能力が空でなく既知の値だけか検証する
#     3: 露出パラメータの id 重複と、能力に必要なパラメータの有無を検証する
#     4: 拡散モデルの部品が1つ以上あるか検証する
#     5: workflow ファイル名が安全な相対パスか検証する
#   ]
#   エラー: [WorkflowPresetError: いずれかの検証に失敗した場合]
# }
@dataclass(frozen=True)
class WorkflowPresetSpec:
    preset_id: str
    title: str
    family: str
    capabilities: frozenset[str]
    components: tuple[ModelComponent, ...]
    parameters: tuple[ExposedParameter, ...]
    workflow_file: str | None = None
    schema_version: int = SCHEMA_VERSION
    notes: str = field(default="")

    # {
    #   責務: [__post_init__: Preset 定義の整合性を検証する]
    #   処理: [
    #     1: スキーマ版と id・family の書式を検証する
    #     2: 能力の集合を検証する
    #     3: パラメータ id の重複と能力ごとの必須パラメータを検証する
    #     4: 拡散モデルの部品を1つ以上要求しているか検証する
    #     5: workflow ファイル名を検証する
    #   ]
    #   引数: []
    #   戻り値: []
    #   エラー: [WorkflowPresetError: いずれかの検証に失敗した場合]
    # }
    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise WorkflowPresetError(f"未対応のスキーマ版です: {self.schema_version}")
        if not _PRESET_ID_PATTERN.match(self.preset_id):
            raise WorkflowPresetError(f"preset_id の書式が不正です: {self.preset_id!r}")
        if not self.title.strip():
            raise WorkflowPresetError(f"{self.preset_id}: title は必須です")
        if not _ID_PATTERN.match(self.family):
            raise WorkflowPresetError(f"{self.preset_id}: family の書式が不正です: {self.family!r}")
        _check_capabilities(self)
        _check_parameters(self)
        if not any(c.role == ROLE_DIFFUSION_MODEL for c in self.components):
            raise WorkflowPresetError(f"{self.preset_id}: 拡散モデルの部品が必要です")
        _check_workflow_file(self.preset_id, self.workflow_file)


# {
#   責務: [
#     _check_capabilities: Preset の能力が空でなく既知の値だけか検査する
#   ]
#   処理: [
#     1: 能力の集合が frozenset で空でないことを確認する
#     2: 既知の能力だけか確認する
#   ]
#   引数: [
#     spec: 検査する Preset 定義
#   ]
#   戻り値: []
#   エラー: [WorkflowPresetError: 能力の集合が不正な場合]
# }
def _check_capabilities(spec: WorkflowPresetSpec) -> None:
    if not isinstance(spec.capabilities, frozenset) or not spec.capabilities:
        raise WorkflowPresetError(
            f"{spec.preset_id}: capabilities は空でない frozenset で指定してください"
        )
    unknown = spec.capabilities - CAPABILITIES
    if unknown:
        raise WorkflowPresetError(f"{spec.preset_id}: 未知の能力です: {sorted(unknown)}")


# {
#   責務: [
#     _check_parameters: 露出パラメータの重複と、能力に必要なパラメータの有無を検査する
#   ]
#   処理: [
#     1: パラメータ id の重複が無いか確認する
#     2: 各能力について、必要なパラメータのいずれかが露出されているか確認する
#   ]
#   引数: [
#     spec: 検査する Preset 定義
#   ]
#   戻り値: []
#   エラー: [WorkflowPresetError: id が重複、または能力に必要なパラメータが無い場合]
# }
def _check_parameters(spec: WorkflowPresetSpec) -> None:
    ids = [param.id for param in spec.parameters]
    if len(ids) != len(set(ids)):
        raise WorkflowPresetError(f"{spec.preset_id}: パラメータ id が重複しています")
    exposed = set(ids)
    for capability in spec.capabilities:
        required_any = CAPABILITY_REQUIRED_ANY_PARAMETER[capability]
        if required_any and not (exposed & required_any):
            raise WorkflowPresetError(
                f"{spec.preset_id}: 能力 {capability!r} には {sorted(required_any)} のいずれかが必要です"
            )


# {
#   責務: [
#     _check_workflow_file: workflow ファイル名が安全な相対パスの JSON か検査する
#   ]
#   処理: [
#     1: 未同梱（None）の場合は検査を終える
#     2: 絶対パス・親ディレクトリ・区切り文字を拒否する
#     3: 拡張子が .json か確認する
#   ]
#   引数: [
#     preset_id: エラー表示に使う Preset の id
#     workflow_file: 検査するファイル名（未同梱は None）
#   ]
#   戻り値: []
#   エラー: [WorkflowPresetError: パスが安全でない、または拡張子が .json でない場合]
# }
def _check_workflow_file(preset_id: str, workflow_file: str | None) -> None:
    if workflow_file is None:
        return
    unsafe = (
        not workflow_file
        or workflow_file.startswith(("/", "\\"))
        or ":" in workflow_file
        or ".." in workflow_file
        or "\\" in workflow_file
        or "/" in workflow_file
    )
    if unsafe:
        raise WorkflowPresetError(f"{preset_id}: workflow_file が安全な相対名ではありません")
    if not workflow_file.endswith(".json"):
        raise WorkflowPresetError(f"{preset_id}: workflow_file は .json である必要があります")
