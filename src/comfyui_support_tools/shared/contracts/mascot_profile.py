from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from .character_id import is_valid_character_id
from .character_profile_validation import validate_text_tuple

# 代表色として保持できる最大件数（手動入力・抽出結果の上限）
MAX_PALETTE_COLORS = 8
# 参照画像IDの形式（CharacterReferenceImage.image_id と同じ sha256-<64桁小文字16進>）
_REFERENCE_IMAGE_ID_PATTERN = re.compile(r"sha256-[0-9a-f]{64}")
# #RRGGBB 形式の色コード（大文字16進のみ許可し、表記ゆれを作らない）
_HEX_COLOR_PATTERN = re.compile(r"#[0-9A-F]{6}")
# 形状の構造化項目の許容値（空文字は未指定）
FORM_OUTLINE_VALUES = frozenset({"", "round", "angular", "blob", "irregular", "other"})
FORM_SIZE_VALUES = frozenset({"", "tiny", "small", "medium", "large", "huge"})
# 質感・表情の列挙の許容値（空文字は未指定）
MATERIAL_FINISH_VALUES = frozenset(
    {"", "matte", "glossy", "translucent", "glowing", "fabric", "plush", "cel_shaded", "other"}
)
EXPRESSION_EYE_VALUES = frozenset({"", "dot", "round", "closed", "sleepy", "cross", "other"})
EXPRESSION_MOUTH_VALUES = frozenset({"", "none", "smile", "open", "flat", "fang", "other"})
# 欠損時の既定の種別（store と contract で共有）
DEFAULT_KIND_VALUE = "other"


# {
#   責務: [create_mascot_id: 表示名に依存しない安定したマスコットIDを生成する]
#   処理: [UUIDをmascot_接頭辞付きの小文字16進文字列として返す]
#   引数: []
#   戻り値: [str: 安定参照用mascot ID]
# }
def create_mascot_id() -> str:
    """Create a stable, opaque mascot identifier independent of its display name."""
    return f"mascot_{uuid4().hex}"


# {
#   責務: [_utc_now: マスコットのUTC timestamp defaultを作る]
#   処理: [timezone-awareな現在時刻を返す]
#   引数: []
#   戻り値: [datetime: UTC timestamp]
# }
def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# {
#   責務: [_validate_aware_datetime: timezone付きの時刻だけを受け付ける]
#   処理: [datetime型かつutcoffsetを持つことを確認する]
#   引数: [value: 検証対象の時刻, field_name: エラー表示用の項目名]
#   戻り値: []
#   エラー: [ValueError: timezone無し、またはdatetime以外の場合]
# }
def _validate_aware_datetime(value: object, field_name: str) -> None:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError(f"{field_name}はtimezone付きのdatetimeで指定してください")


# {
#   責務: [_validate_choice: 列挙型の文字列項目が許容値に含まれるか検証する]
#   処理: [文字列型と許容値集合の所属を確認する]
#   引数: [value: 検証対象の値, allowed: 許容値の集合, field_name: エラー表示用の項目名]
#   戻り値: []
#   エラー: [ValueError: 許容値外の場合]
# }
def _validate_choice(value: object, allowed: frozenset[str], field_name: str) -> None:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{field_name}は許容値のいずれかで指定してください")


# {
#   責務: [MascotKind: マスコットの大分類を列挙する]
#   フィールド: [GHOST: ghost, ANIMAL: animal, OBJECT: object, CREATURE: creature, OTHER: other の文字列値]
#   処理: [人物以外の種別（ghost/animal/object/creature/other）を値として保持する]
# }
class MascotKind(Enum):
    GHOST = "ghost"
    ANIMAL = "animal"
    OBJECT = "object"
    CREATURE = "creature"
    OTHER = "other"


# {
#   責務: [MascotForm: 形状の構造化項目と自由記述を不変に保持する]
#   フィールド: [outline: 輪郭の列挙, size_impression: サイズ感の列挙, limb_count: 体から出る手足などの数, has_feet: 足の有無（未指定はNone）, description: 自由記述]
#   処理: [列挙値・数値範囲を検証する]
# }
@dataclass(frozen=True)
class MascotForm:
    outline: str = ""
    size_impression: str = ""
    limb_count: int | None = None
    has_feet: bool | None = None
    description: str = ""

    # {
    #   責務: [__post_init__: 形状項目の列挙値と範囲を検証する]
    #   処理: [輪郭・サイズ感の許容値、手足数の範囲、has_feetとdescriptionの型を確認する]
    #   引数: [self: 形状項目]
    #   戻り値: []
    #   エラー: [ValueError: 形状項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        _validate_choice(self.outline, FORM_OUTLINE_VALUES, "outline")
        _validate_choice(self.size_impression, FORM_SIZE_VALUES, "size_impression")
        if self.limb_count is not None and (
            isinstance(self.limb_count, bool)
            or not isinstance(self.limb_count, int)
            or not 0 <= self.limb_count <= 32
        ):
            raise ValueError("limb_countは0〜32の整数またはNoneで指定してください")
        if self.has_feet is not None and not isinstance(self.has_feet, bool):
            raise ValueError("has_feetはboolまたはNoneで指定してください")
        if not isinstance(self.description, str):
            raise ValueError("descriptionは文字列で指定してください")


# {
#   責務: [PaletteColor: 代表色1件を#RRGGBBと割合の組で保持する]
#   フィールド: [hex: #RRGGBB形式の色コード, ratio: 画像全体に占める割合（0より大きく1以下）]
#   処理: [色コード形式と割合の範囲を検証する]
# }
@dataclass(frozen=True)
class PaletteColor:
    hex: str
    ratio: float

    # {
    #   責務: [__post_init__: 代表色の色コードと割合を検証する]
    #   処理: [#RRGGBB形式と有限かつ0超1以下の割合を確認する]
    #   引数: [self: 代表色]
    #   戻り値: []
    #   エラー: [ValueError: 色コードまたは割合が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.hex, str) or _HEX_COLOR_PATTERN.fullmatch(self.hex) is None:
            raise ValueError("色コードは#RRGGBB形式（大文字）で指定してください")
        if (
            isinstance(self.ratio, bool)
            or not isinstance(self.ratio, (int, float))
            or not math.isfinite(self.ratio)
            or not 0 < self.ratio <= 1
        ):
            raise ValueError("割合は0より大きく1以下の有限な数で指定してください")


# {
#   責務: [MascotMaterial: 質感の列挙と自由記述を不変に保持する]
#   フィールド: [finish: 質感の列挙, description: 自由記述]
#   処理: [列挙値と自由記述の型を検証する]
# }
@dataclass(frozen=True)
class MascotMaterial:
    finish: str = ""
    description: str = ""

    # {
    #   責務: [__post_init__: 質感項目を検証する]
    #   処理: [finishの許容値とdescriptionの型を確認する]
    #   引数: [self: 質感]
    #   戻り値: []
    #   エラー: [ValueError: 質感項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        _validate_choice(self.finish, MATERIAL_FINISH_VALUES, "finish")
        if not isinstance(self.description, str):
            raise ValueError("descriptionは文字列で指定してください")


# {
#   責務: [MascotExpression: 目・口の列挙と自由記述を不変に保持する]
#   フィールド: [eyes: 目の形の列挙, mouth: 口の形の列挙, description: 自由記述]
#   処理: [列挙値と自由記述の型を検証する]
# }
@dataclass(frozen=True)
class MascotExpression:
    eyes: str = ""
    mouth: str = ""
    description: str = ""

    # {
    #   責務: [__post_init__: 表情項目を検証する]
    #   処理: [目・口の許容値とdescriptionの型を確認する]
    #   引数: [self: 表情]
    #   戻り値: []
    #   エラー: [ValueError: 表情項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        _validate_choice(self.eyes, EXPRESSION_EYE_VALUES, "eyes")
        _validate_choice(self.mouth, EXPRESSION_MOUTH_VALUES, "mouth")
        if not isinstance(self.description, str):
            raise ValueError("descriptionは文字列で指定してください")


# {
#   責務: [MascotAccessory: 小道具1件の名前・位置・任意の参照画像IDを不変に保持する]
#   フィールド: [name: 小道具名, position: 位置の自由記述, reference_image_id: 参照画像ID（任意）]
#   処理: [名前の非空、参照画像IDの形式を検証する]
# }
@dataclass(frozen=True)
class MascotAccessory:
    name: str
    position: str = ""
    reference_image_id: str | None = None

    # {
    #   責務: [__post_init__: 小道具の名前と参照画像IDを検証する]
    #   処理: [名前の非空、positionの型、参照画像IDのsha256形式を確認する]
    #   引数: [self: 小道具]
    #   戻り値: []
    #   エラー: [ValueError: 小道具の項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("小道具の名前を指定してください")
        if not isinstance(self.position, str):
            raise ValueError("positionは文字列で指定してください")
        if self.reference_image_id is not None and (
            not isinstance(self.reference_image_id, str)
            or _REFERENCE_IMAGE_ID_PATTERN.fullmatch(self.reference_image_id) is None
        ):
            raise ValueError("reference_image_idはsha256-<64桁>形式で指定してください")


# {
#   責務: [MascotVariant: 色違い・季節違い・ポーズ違いの差分を不変に保持する]
#   フィールド: [variant_id: 安定ID, name: 表示名, palette: 上書きする代表色（未指定は空）, season: 季節の自由記述, pose: ポーズの自由記述, material: 上書きする質感（未指定はNone）, expression: 上書きする表情（未指定はNone）]
#   処理: [IDと名前を検証し、上書き項目を型ごとに検証する]
# }
@dataclass(frozen=True)
class MascotVariant:
    variant_id: str
    name: str
    palette: tuple[PaletteColor, ...] = ()
    season: str = ""
    pose: str = ""
    material: MascotMaterial | None = None
    expression: MascotExpression | None = None

    # {
    #   責務: [__post_init__: 差分の識別子・名前・上書き項目を検証する]
    #   処理: [variant IDの形式、名前の非空、代表色の件数と型、上書き項目の型を確認する]
    #   引数: [self: 差分]
    #   戻り値: []
    #   エラー: [ValueError: 差分の項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not is_valid_character_id(self.variant_id):
            raise ValueError("variant_idは1〜64文字の小文字英数字と-_で指定してください")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("variantの名前を指定してください")
        _validate_palette(self.palette, "variant palette")
        if not isinstance(self.season, str) or not isinstance(self.pose, str):
            raise ValueError("season/poseは文字列で指定してください")
        if self.material is not None and not isinstance(self.material, MascotMaterial):
            raise ValueError("variant materialはMascotMaterialで指定してください")
        if self.expression is not None and not isinstance(self.expression, MascotExpression):
            raise ValueError("variant expressionはMascotExpressionで指定してください")


# {
#   責務: [_validate_palette: 代表色tupleの型と件数上限を検証する]
#   処理: [tupleであること、各要素がPaletteColorであること、件数がMAX_PALETTE_COLORS以下であることを確認する]
#   引数: [palette: 検証対象の代表色tuple, field_name: エラー表示用の項目名]
#   戻り値: []
#   エラー: [ValueError: tupleまたは要素が不正、件数超過の場合]
# }
def _validate_palette(palette: object, field_name: str) -> None:
    if not isinstance(palette, tuple) or any(
        not isinstance(color, PaletteColor) for color in palette
    ):
        raise ValueError(f"{field_name}はPaletteColorのtupleで指定してください")
    if len(palette) > MAX_PALETTE_COLORS:
        raise ValueError(f"{field_name}は{MAX_PALETTE_COLORS}色以下で指定してください")


# {
#   責務: [MascotProvenance: 作成元と作成・更新時刻を不変に保持する]
#   フィールド: [source: manual（手動）またはimported（取り込み）, created_at: 作成時刻, updated_at: 更新時刻]
#   処理: [作成元の列挙と両時刻のtimezone付きを検証する]
# }
@dataclass(frozen=True)
class MascotProvenance:
    source: str = "manual"
    created_at: datetime = field(default_factory=_utc_now)
    updated_at: datetime | None = None

    # {
    #   責務: [__post_init__: 作成元と時刻を検証し、未指定の更新時刻を作成時刻に合わせる]
    #   処理: [sourceをmanual/importedに限定し、timezone付き時刻を確認する]
    #   引数: [self: 作成元情報]
    #   戻り値: []
    #   エラー: [ValueError: 作成元または時刻が不正な場合]
    # }
    def __post_init__(self) -> None:
        if self.source not in {"manual", "imported"}:
            raise ValueError("sourceはmanualまたはimportedで指定してください")
        _validate_aware_datetime(self.created_at, "created_at")
        if self.updated_at is None:
            object.__setattr__(self, "updated_at", self.created_at)
        _validate_aware_datetime(self.updated_at, "updated_at")


# {
#   責務: [MascotProfile: 表示名に依存しないIDを主キーに、マスコットの形状・代表色・質感・表情・小道具・差分を保持する]
#   フィールド: [mascot_id: 安定ID, display_name: 表示名, kind: 種別, form: 形状, palette: 代表色, material: 質感, expression: 表情, accessories: 小道具, variants: 色違い・季節違い・ポーズ違い, reference_image_ids: 参照画像ID, negative_terms: 避けたい要素, provenance: 作成元と時刻]
#   処理: [各項目の型と重複を検証し、人物向けの項目は持たない]
# }
@dataclass(frozen=True)
class MascotProfile:
    mascot_id: str
    display_name: str
    kind: MascotKind = MascotKind.OTHER
    form: MascotForm = field(default_factory=MascotForm)
    palette: tuple[PaletteColor, ...] = ()
    material: MascotMaterial = field(default_factory=MascotMaterial)
    expression: MascotExpression = field(default_factory=MascotExpression)
    accessories: tuple[MascotAccessory, ...] = ()
    variants: tuple[MascotVariant, ...] = ()
    reference_image_ids: tuple[str, ...] = ()
    negative_terms: tuple[str, ...] = ()
    provenance: MascotProvenance = field(default_factory=MascotProvenance)

    # {
    #   責務: [__post_init__: マスコットの識別子・表示名・各項目の型と重複を検証する]
    #   処理: [mascot_id形式、表示名の非空、各tupleの要素型、variant IDの重複、参照画像IDの形式を確認する]
    #   引数: [self: マスコットprofile]
    #   戻り値: []
    #   エラー: [ValueError: profileの項目が不正な場合]
    # }
    def __post_init__(self) -> None:
        if not is_valid_character_id(self.mascot_id):
            raise ValueError("mascot_idは1〜64文字の小文字英数字と-_で指定してください")
        if not isinstance(self.display_name, str) or not self.display_name.strip():
            raise ValueError("display_nameを指定してください")
        if not isinstance(self.kind, MascotKind):
            raise ValueError("kindはMascotKindで指定してください")
        if not isinstance(self.form, MascotForm):
            raise ValueError("formはMascotFormで指定してください")
        _validate_palette(self.palette, "palette")
        if not isinstance(self.material, MascotMaterial):
            raise ValueError("materialはMascotMaterialで指定してください")
        if not isinstance(self.expression, MascotExpression):
            raise ValueError("expressionはMascotExpressionで指定してください")
        if not isinstance(self.provenance, MascotProvenance):
            raise ValueError("provenanceはMascotProvenanceで指定してください")
        if not isinstance(self.accessories, tuple) or any(
            not isinstance(item, MascotAccessory) for item in self.accessories
        ):
            raise ValueError("accessoriesはMascotAccessoryのtupleで指定してください")
        if not isinstance(self.variants, tuple) or any(
            not isinstance(item, MascotVariant) for item in self.variants
        ):
            raise ValueError("variantsはMascotVariantのtupleで指定してください")
        variant_ids = [variant.variant_id for variant in self.variants]
        if len(variant_ids) != len(set(variant_ids)):
            raise ValueError("variant_idが重複しています")
        validate_text_tuple("negative_terms", self.negative_terms)
        if not isinstance(self.reference_image_ids, tuple) or any(
            not isinstance(image_id, str) or _REFERENCE_IMAGE_ID_PATTERN.fullmatch(image_id) is None
            for image_id in self.reference_image_ids
        ):
            raise ValueError("reference_image_idsはsha256-<64桁>形式のtupleで指定してください")
