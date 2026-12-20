from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .contracts.character_id import is_valid_character_id
from .contracts.mascot_profile import (
    DEFAULT_KIND_VALUE,
    MascotAccessory,
    MascotExpression,
    MascotForm,
    MascotKind,
    MascotMaterial,
    MascotProfile,
    MascotProvenance,
    MascotVariant,
    PaletteColor,
)

# マスコットJSONの保存形式のversion（未知versionは読込で拒否する）
MASCOT_SCHEMA_VERSION = 1


# {
#   責務: [_require_object: JSON object項目を型検証して返す]
#   処理: [dict以外の値を拒否する]
#   引数: [value: JSON値, field_name: エラー表示用の項目名]
#   戻り値: [dict[str, Any]: object値]
#   エラー: [ValueError: objectでない場合]
# }
def _require_object(value: Any, field_name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{field_name}はJSON objectである必要があります")
    return value


# {
#   責務: [_require_list: JSON array項目を型検証して返す]
#   処理: [list以外の値を拒否する]
#   引数: [value: JSON値, field_name: エラー表示用の項目名]
#   戻り値: [list[Any]: array値]
#   エラー: [ValueError: arrayでない場合]
# }
def _require_list(value: Any, field_name: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{field_name}はJSON arrayである必要があります")
    return value


# {
#   責務: [_optional_string: 任意の文字列項目を既定値付きで検証する]
#   処理: [欠損ならdefaultを返し、存在すれば文字列であることを確認する]
#   引数: [data: 親object, key: 項目名, default: 欠損時の既定値]
#   戻り値: [str: 検証済みの文字列]
#   エラー: [ValueError: 文字列でない場合]
# }
def _optional_string(data: dict[str, Any], key: str, default: str = "") -> str:
    value = data.get(key, default)
    if not isinstance(value, str):
        raise ValueError(f"{key}は文字列である必要があります")
    return value


# {
#   責務: [_string_tuple: JSON arrayを文字列tupleへ変換する]
#   処理: [欠損なら空tupleにし、各要素が文字列であることを確認する]
#   引数: [data: 親object, key: 項目名]
#   戻り値: [tuple[str, ...]: 文字列tuple]
#   エラー: [ValueError: arrayまたは要素が不正な場合]
# }
def _string_tuple(data: dict[str, Any], key: str) -> tuple[str, ...]:
    items = _require_list(data.get(key, []), key)
    if any(not isinstance(item, str) for item in items):
        raise ValueError(f"{key}の要素は文字列である必要があります")
    return tuple(items)


# {
#   責務: [_timestamp_data: UTC timestampをISO 8601のZ表記へ変換する]
#   処理: [timezone付きdatetimeをUTCへ変換し、末尾をZにする]
#   引数: [value: timezone付きdatetime]
#   戻り値: [str: ISO 8601 UTC文字列]
#   エラー: [ValueError: timezone無しの場合]
# }
def _timestamp_data(value: datetime) -> str:
    if value.utcoffset() is None:
        raise ValueError("timestampにはtimezoneが必要です")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# {
#   責務: [_parse_timestamp: JSON文字列をtimezone付きdatetimeへ変換する]
#   処理: [ISO 8601として解析し、UTC offsetを持つ値だけを受け付ける]
#   引数: [value: JSON値, field_name: エラー表示用の項目名]
#   戻り値: [datetime: UTC offsetを持つdatetime]
#   エラー: [ValueError: 形式不正またはtimezone無しの場合]
# }
def _parse_timestamp(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field_name}は文字列で指定してください")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{field_name}がISO 8601 timestampではありません") from error
    if parsed.utcoffset() is None or parsed.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name}はUTCのtimezone付き時刻で指定してください")
    return parsed


# {
#   責務: [_palette_data: 代表色tupleをJSON arrayへ変換する]
#   処理: [各PaletteColorをhexとratioのobjectにする]
#   引数: [palette: 代表色tuple]
#   戻り値: [list[dict[str, Any]]: 代表色のJSON配列]
# }
def _palette_data(palette: tuple[PaletteColor, ...]) -> list[dict[str, Any]]:
    return [{"hex": color.hex, "ratio": color.ratio} for color in palette]


# {
#   責務: [_palette_from_data: JSON arrayから代表色tupleを復元する]
#   処理: [欠損なら空にし、各要素をPaletteColorとして検証する]
#   引数: [data: 親object, key: 項目名]
#   戻り値: [tuple[PaletteColor, ...]: 代表色tuple]
#   エラー: [ValueError: 要素が不正な場合]
# }
def _palette_from_data(data: dict[str, Any], key: str) -> tuple[PaletteColor, ...]:
    items = _require_list(data.get(key, []), key)
    colors = []
    for item in items:
        entry = _require_object(item, f"{key}要素")
        colors.append(PaletteColor(hex=entry.get("hex"), ratio=entry.get("ratio")))
    return tuple(colors)


# {
#   責務: [_form_data: 形状項目をJSON objectへ変換する]
#   処理: [各項目を名前付きのキーへ写す]
#   引数: [form: 形状項目]
#   戻り値: [dict[str, Any]: 形状のJSON object]
# }
def _form_data(form: MascotForm) -> dict[str, Any]:
    return {
        "outline": form.outline,
        "size_impression": form.size_impression,
        "limb_count": form.limb_count,
        "has_feet": form.has_feet,
        "description": form.description,
    }


# {
#   責務: [_form_from_data: JSON objectから形状項目を復元する]
#   処理: [欠損項目は既定値にし、型を検証してMascotFormを作る]
#   引数: [data: 親object]
#   戻り値: [MascotForm: 形状項目]
#   エラー: [ValueError: 項目が不正な場合]
# }
def _form_from_data(data: dict[str, Any]) -> MascotForm:
    form = _require_object(data.get("form", {}), "form")
    return MascotForm(
        outline=_optional_string(form, "outline"),
        size_impression=_optional_string(form, "size_impression"),
        limb_count=form.get("limb_count"),
        has_feet=form.get("has_feet"),
        description=_optional_string(form, "description"),
    )


# {
#   責務: [_material_data: 質感をJSON objectへ変換する]
#   処理: [finishとdescriptionを名前付きのキーへ写す]
#   引数: [material: 質感]
#   戻り値: [dict[str, Any]: 質感のJSON object]
# }
def _material_data(material: MascotMaterial) -> dict[str, Any]:
    return {"finish": material.finish, "description": material.description}


# {
#   責務: [_material_from_data: JSON objectから質感を復元する]
#   処理: [欠損項目は既定値にし、MascotMaterialとして検証する]
#   引数: [value: JSON object]
#   戻り値: [MascotMaterial: 質感]
#   エラー: [ValueError: 項目が不正な場合]
# }
def _material_from_data(value: dict[str, Any]) -> MascotMaterial:
    return MascotMaterial(
        finish=_optional_string(value, "finish"),
        description=_optional_string(value, "description"),
    )


# {
#   責務: [_expression_data: 表情をJSON objectへ変換する]
#   処理: [eyes, mouth, descriptionを名前付きのキーへ写す]
#   引数: [expression: 表情]
#   戻り値: [dict[str, Any]: 表情のJSON object]
# }
def _expression_data(expression: MascotExpression) -> dict[str, Any]:
    return {
        "eyes": expression.eyes,
        "mouth": expression.mouth,
        "description": expression.description,
    }


# {
#   責務: [_expression_from_data: JSON objectから表情を復元する]
#   処理: [欠損項目は既定値にし、MascotExpressionとして検証する]
#   引数: [value: JSON object]
#   戻り値: [MascotExpression: 表情]
#   エラー: [ValueError: 項目が不正な場合]
# }
def _expression_from_data(value: dict[str, Any]) -> MascotExpression:
    return MascotExpression(
        eyes=_optional_string(value, "eyes"),
        mouth=_optional_string(value, "mouth"),
        description=_optional_string(value, "description"),
    )


# {
#   責務: [_variant_data: 差分1件をJSON objectへ変換する]
#   処理: [上書き項目はNoneのときnullとして残す]
#   引数: [variant: 差分]
#   戻り値: [dict[str, Any]: 差分のJSON object]
# }
def _variant_data(variant: MascotVariant) -> dict[str, Any]:
    return {
        "variant_id": variant.variant_id,
        "name": variant.name,
        "palette": _palette_data(variant.palette),
        "season": variant.season,
        "pose": variant.pose,
        "material": None if variant.material is None else _material_data(variant.material),
        "expression": None if variant.expression is None else _expression_data(variant.expression),
    }


# {
#   責務: [_variant_from_data: JSON objectから差分1件を復元する]
#   処理: [上書き項目のnullを未指定として扱い、MascotVariantとして検証する]
#   引数: [value: JSON値]
#   戻り値: [MascotVariant: 差分]
#   エラー: [ValueError: 項目が不正な場合]
# }
def _variant_from_data(value: Any) -> MascotVariant:
    data = _require_object(value, "variant")
    material = data.get("material")
    expression = data.get("expression")
    return MascotVariant(
        variant_id=data.get("variant_id"),
        name=data.get("name"),
        palette=_palette_from_data(data, "palette"),
        season=_optional_string(data, "season"),
        pose=_optional_string(data, "pose"),
        material=None
        if material is None
        else _material_from_data(_require_object(material, "material")),
        expression=None
        if expression is None
        else _expression_from_data(_require_object(expression, "expression")),
    )


# {
#   責務: [_accessory_data: 小道具1件をJSON objectへ変換する]
#   処理: [名前、位置、参照画像IDを名前付きのキーへ写す]
#   引数: [accessory: 小道具]
#   戻り値: [dict[str, Any]: 小道具のJSON object]
# }
def _accessory_data(accessory: MascotAccessory) -> dict[str, Any]:
    return {
        "name": accessory.name,
        "position": accessory.position,
        "reference_image_id": accessory.reference_image_id,
    }


# {
#   責務: [_accessory_from_data: JSON objectから小道具1件を復元する]
#   処理: [欠損のpositionは空、参照画像IDはnullを未指定として検証する]
#   引数: [value: JSON値]
#   戻り値: [MascotAccessory: 小道具]
#   エラー: [ValueError: 項目が不正な場合]
# }
def _accessory_from_data(value: Any) -> MascotAccessory:
    data = _require_object(value, "accessory")
    return MascotAccessory(
        name=data.get("name"),
        position=_optional_string(data, "position"),
        reference_image_id=data.get("reference_image_id"),
    )


# {
#   責務: [_profile_data: マスコットprofileをversion付きのJSON objectへ変換する]
#   処理: [各項目を明示的なキーへ写し、種別は列挙の値にする]
#   引数: [profile: マスコットprofile]
#   戻り値: [dict[str, Any]: 保存用のJSON object]
# }
def _profile_data(profile: MascotProfile) -> dict[str, Any]:
    return {
        "schema_version": MASCOT_SCHEMA_VERSION,
        "mascot_id": profile.mascot_id,
        "display_name": profile.display_name,
        "kind": profile.kind.value,
        "form": _form_data(profile.form),
        "palette": _palette_data(profile.palette),
        "material": _material_data(profile.material),
        "expression": _expression_data(profile.expression),
        "accessories": [_accessory_data(item) for item in profile.accessories],
        "variants": [_variant_data(item) for item in profile.variants],
        "reference_image_ids": list(profile.reference_image_ids),
        "negative_terms": list(profile.negative_terms),
        "provenance": {
            "source": profile.provenance.source,
            "created_at": _timestamp_data(profile.provenance.created_at),
            "updated_at": _timestamp_data(profile.provenance.updated_at),
        },
    }


# {
#   責務: [_profile_from_data: JSON objectをMascotProfileへ復元する]
#   処理: [schema versionを確認し、欠損項目は既定値で補い、各項目をcontractで検証する]
#   引数: [value: 読み込んだJSON値]
#   戻り値: [MascotProfile: 検証済みのマスコットprofile]
#   エラー: [ValueError: version不一致、欠損必須項目、型不正の場合]
# }
def _profile_from_data(value: Any) -> MascotProfile:
    data = _require_object(value, "mascot profile")
    version = data.get("schema_version")
    if isinstance(version, bool) or version != MASCOT_SCHEMA_VERSION:
        raise ValueError("未対応のMascotProfile schema_versionです")
    provenance = _require_object(data.get("provenance"), "provenance")
    if "created_at" not in provenance or "updated_at" not in provenance:
        raise ValueError("provenanceのcreated_atとupdated_atは必須です")
    kind_value = data.get("kind", DEFAULT_KIND_VALUE)
    if not isinstance(kind_value, str):
        raise ValueError("kindは文字列で指定してください")
    try:
        kind = MascotKind(kind_value)
    except ValueError as error:
        raise ValueError("kindはghost/animal/object/creature/otherのいずれかです") from error
    mascot_id = data.get("mascot_id")
    if not isinstance(mascot_id, str) or not is_valid_character_id(mascot_id):
        raise ValueError("mascot_idの形式が不正です")
    display_name = data.get("display_name")
    if not isinstance(display_name, str):
        raise ValueError("display_nameは文字列で指定してください")
    material = data.get("material", {})
    expression = data.get("expression", {})
    return MascotProfile(
        mascot_id=mascot_id,
        display_name=display_name,
        kind=kind,
        form=_form_from_data(data),
        palette=_palette_from_data(data, "palette"),
        material=_material_from_data(_require_object(material, "material")),
        expression=_expression_from_data(_require_object(expression, "expression")),
        accessories=tuple(
            _accessory_from_data(item)
            for item in _require_list(data.get("accessories", []), "accessories")
        ),
        variants=tuple(
            _variant_from_data(item) for item in _require_list(data.get("variants", []), "variants")
        ),
        reference_image_ids=_string_tuple(data, "reference_image_ids"),
        negative_terms=_string_tuple(data, "negative_terms"),
        provenance=MascotProvenance(
            source=provenance.get("source", "manual"),
            created_at=_parse_timestamp(provenance["created_at"], "created_at"),
            updated_at=_parse_timestamp(provenance["updated_at"], "updated_at"),
        ),
    )


# {
#   責務: [MascotProfileStore: 呼び出し側が指定したrootにマスコットprofileを<mascot_id>.jsonとして保存/読込する]
#   フィールド: [_directory: 呼び出し側が指定した保存root]
#   処理: [ID検証、root内に限定したatomic保存、欠損既定値付きの読込を行う]
# }
class MascotProfileStore:
    # {
    #   責務: [__init__: 呼び出し側が指定した保存rootを保持する]
    #   処理: [rootが空でないことを確認し、Pathとして保持する。既定の保存先は持たない]
    #   引数: [self: store instance, directory: 呼び出し側が解決した保存root]
    #   戻り値: []
    #   エラー: [ValueError: rootが未指定または空の場合]
    # }
    def __init__(self, directory: str | Path) -> None:
        if directory is None or (isinstance(directory, str) and not directory.strip()):
            raise ValueError("保存rootを明示的に指定してください")
        self._directory = Path(directory)

    # {
    #   責務: [save: マスコットprofileをroot内の一時ファイル経由でatomicに保存する]
    #   処理: [rootを作成し、JSONを書いてfsyncしたうえでos.replaceする。失敗時は一時ファイルを消す]
    #   引数: [profile: 検証済みのマスコットprofile]
    #   戻り値: [Path: 保存先のファイル]
    #   エラー: [OSError: 保存I/Oの失敗, ValueError: symlinkへの保存など拒否対象の場合]
    # }
    def save(self, profile: MascotProfile) -> Path:
        self._directory.mkdir(parents=True, exist_ok=True)
        root = self._directory.resolve(strict=True)
        target = self._path_for(profile.mascot_id)
        self._ensure_inside_root(root, target)
        if target.is_symlink():
            raise ValueError("マスコットfileのsymlinkへの保存は拒否しました")
        payload = json.dumps(_profile_data(profile), ensure_ascii=False, allow_nan=False, indent=2)
        handle, temporary_name = tempfile.mkstemp(
            prefix=f".{profile.mascot_id}.", suffix=".tmp", dir=root
        )
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, target)
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise
        return target

    # {
    #   責務: [load: mascot_idに対応するprofile JSONを検証して復元する]
    #   処理: [root内に限定してsymlinkを拒否し、JSONを読んで欠損既定値付きで復元し、IDの一致を確認する]
    #   引数: [mascot_id: 安定ID]
    #   戻り値: [MascotProfile: 検証済みのマスコットprofile]
    #   エラー: [OSError: 読込I/Oの失敗, ValueError: ID/JSON/schemaの不正、ファイル名とIDの不一致]
    # }
    def load(self, mascot_id: str) -> MascotProfile:
        target = self._path_for(mascot_id)
        root = self._directory.resolve(strict=True)
        self._ensure_inside_root(root, target)
        if target.is_symlink():
            raise ValueError("マスコットfile symlinkの読込は拒否しました")
        try:
            with target.open("r", encoding="utf-8") as stream:
                value = json.load(stream)
        except (UnicodeError, json.JSONDecodeError) as error:
            raise ValueError(f"MascotProfile JSONが不正です: {error}") from error
        profile = _profile_from_data(value)
        if profile.mascot_id != mascot_id:
            raise ValueError("ファイル名とprofile内のmascot_idが一致しません")
        return profile

    # {
    #   責務: [_path_for: mascot_idから保存先のパスを作る]
    #   処理: [共通ID形式を検証し、root直下の<mascot_id>.jsonを返す]
    #   引数: [mascot_id: 安定ID]
    #   戻り値: [Path: profile JSONのパス]
    #   エラー: [ValueError: IDの形式が不正な場合]
    # }
    def _path_for(self, mascot_id: str) -> Path:
        if not is_valid_character_id(mascot_id):
            raise ValueError("mascot_idは小文字英数字と-_の1〜64文字で指定してください")
        return self._directory / f"{mascot_id}.json"

    # {
    #   責務: [_ensure_inside_root: 保存/読込pathが指定rootの直下か確認する]
    #   処理: [解決後のparentがrootと一致しないpathを拒否する]
    #   引数: [root: 明示された保存root, candidate: 対象のpath]
    #   戻り値: []
    #   エラー: [ValueError: pathがroot外を指す場合]
    # }
    @staticmethod
    def _ensure_inside_root(root: Path, candidate: Path) -> None:
        try:
            candidate.resolve(strict=False).relative_to(root)
        except (OSError, ValueError) as error:
            raise ValueError("マスコットpathは明示されたstorage root内に限定します") from error
