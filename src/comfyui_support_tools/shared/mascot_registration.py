from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from .contracts.mascot_profile import (
    MAX_PALETTE_COLORS,
    MascotAccessory,
    MascotExpression,
    MascotForm,
    MascotKind,
    MascotMaterial,
    MascotProfile,
    MascotProvenance,
    MascotVariant,
    create_mascot_id,
)
from .mascot_palette_image import extract_palette_from_image


# {
#   責務: [_resolve_now: 登録時刻を決める（未指定なら現在のUTC時刻）]
#   処理: [nowがNoneなら timezone付きの現在時刻を返し、指定時刻はtimezone付きであることを確認して返す]
#   引数: [now: 呼び出し側が指定した時刻（テスト用の固定値など）。Noneなら現在時刻]
#   戻り値: [datetime: 登録に使う時刻]
#   エラー: [ValueError: timezone無しの時刻を指定した場合]
# }
def _resolve_now(now: datetime | None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("登録時刻はtimezone付きのdatetimeで指定してください")
    return now


# {
#   責務: [_ensure_not_before_created: 更新時刻が作成時刻より前に戻らないことを確認する]
#   処理: [profileのprovenance.created_atとnowを比べ、nowが前なら拒否する]
#   引数: [profile: 更新対象のマスコット, now: 今回の更新時刻]
#   戻り値: []
#   エラー: [ValueError: nowが作成時刻より前の場合]
# }
def _ensure_not_before_created(profile: MascotProfile, now: datetime) -> None:
    if now < profile.provenance.created_at:
        raise ValueError("更新時刻は作成時刻より前にできません")


# {
#   責務: [reference_image_id_for_bytes: 画像内容から参照画像IDを決定的に作る]
#   処理: [バイト列のSHA-256を取り、CharacterReferenceImageと同じ sha256-<64桁> 形式にする]
#   引数: [data: 画像ファイルの全バイト列]
#   戻り値: [str: sha256-<64桁小文字16進> 形式の参照画像ID]
#   エラー: [ValueError: 空のバイト列の場合]
# }
def reference_image_id_for_bytes(data: bytes) -> str:
    if not data:
        raise ValueError("空の画像は参照画像として登録できません")
    return f"sha256-{hashlib.sha256(data).hexdigest()}"


# {
#   責務: [register_mascot_profile: マスコットを新規作成、または既存profileを更新する（表示名の変更を含む）]
#   処理: [existingがNoneなら新しいmascot_idで作成し、そうでなければmascot_idと作成時刻を保ったまま指定された項目だけ置き換える。代表色は含めず、参照画像の登録でのみ変わる]
#   引数: [existing: 既存のprofile（新規作成ならNone）, now: 登録時刻（Noneなら現在のUTC）, display_name: 表示名（新規では必須、更新時は省略可）, kind: 種別, form: 形状, material: 質感, expression: 表情, accessories: 小道具tuple, variants: 差分tuple, negative_terms: 避けたい要素tuple（いずれも省略時は既存値、新規では既定値）]
#   戻り値: [MascotProfile: 登録後の不変profile]
#   エラー: [ValueError: 新規で表示名が無い、existingが不正、更新時刻が作成時刻より前、各項目の検証に失敗した場合]
# }
def register_mascot_profile(
    existing: MascotProfile | None,
    *,
    now: datetime | None = None,
    display_name: str | None = None,
    kind: MascotKind | None = None,
    form: MascotForm | None = None,
    material: MascotMaterial | None = None,
    expression: MascotExpression | None = None,
    accessories: tuple[MascotAccessory, ...] | None = None,
    variants: tuple[MascotVariant, ...] | None = None,
    negative_terms: tuple[str, ...] | None = None,
) -> MascotProfile:
    registered_at = _resolve_now(now)
    # 新規作成: 安定IDを一度だけ生成し、作成元は手動とする
    if existing is None:
        if display_name is None:
            raise ValueError("新規登録には表示名を指定してください")
        return MascotProfile(
            mascot_id=create_mascot_id(),
            display_name=display_name,
            kind=MascotKind.OTHER if kind is None else kind,
            form=MascotForm() if form is None else form,
            material=MascotMaterial() if material is None else material,
            expression=MascotExpression() if expression is None else expression,
            accessories=() if accessories is None else accessories,
            variants=() if variants is None else variants,
            negative_terms=() if negative_terms is None else negative_terms,
            provenance=MascotProvenance(
                source="manual", created_at=registered_at, updated_at=registered_at
            ),
        )
    if not isinstance(existing, MascotProfile):
        raise ValueError("existingはMascotProfileで指定してください")
    _ensure_not_before_created(existing, registered_at)
    # 更新: mascot_id・作成元・作成時刻・代表色は変えず、指定された項目だけ置き換える
    return replace(
        existing,
        display_name=existing.display_name if display_name is None else display_name,
        kind=existing.kind if kind is None else kind,
        form=existing.form if form is None else form,
        material=existing.material if material is None else material,
        expression=existing.expression if expression is None else expression,
        accessories=existing.accessories if accessories is None else accessories,
        variants=existing.variants if variants is None else variants,
        negative_terms=existing.negative_terms if negative_terms is None else negative_terms,
        provenance=replace(existing.provenance, updated_at=registered_at),
    )


# {
#   責務: [register_reference_image: 参照画像を登録し、画像から代表色を抽出して反映する]
#   処理: [画像を読んで内容IDを作り、未登録なら参照画像IDに追加する。代表色は、まだ無い時か replace_palette 指定時だけ、この画像から抽出した値で置き換える。同じ画像の再登録は内容を変えない]
#   引数: [profile: 対象のマスコット, image_path: 参照画像のパス, now: 登録時刻（Noneなら現在のUTC）, replace_palette: Trueなら既存の代表色をこの画像の抽出結果で置き換える, max_colors: 抽出する代表色の最大数]
#   戻り値: [MascotProfile: 参照画像と代表色を反映した不変profile（既に登録済みで置換なしなら入力と同じ内容）]
#   エラー: [ValueError: profileが不正、画像が空または画像として読めない場合, FileNotFoundError: 画像ファイルが存在しない場合]
# }
def register_reference_image(
    profile: MascotProfile,
    image_path: str | Path,
    *,
    now: datetime | None = None,
    replace_palette: bool = False,
    max_colors: int = MAX_PALETTE_COLORS,
) -> MascotProfile:
    if not isinstance(profile, MascotProfile):
        raise ValueError("profileはMascotProfileで指定してください")
    registered_at = _resolve_now(now)
    _ensure_not_before_created(profile, registered_at)
    # 絶対パスに解決してから存在を確認する（相対パスの取り違えを避ける）
    path = Path(image_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"参照画像が見つかりません: {path}")
    image_id = reference_image_id_for_bytes(path.read_bytes())
    already_registered = image_id in profile.reference_image_ids
    # 同じ画像を再登録し、代表色の置換もしない場合は何も変えない
    if already_registered and not replace_palette:
        return profile
    try:
        extracted = extract_palette_from_image(path, max_colors=max_colors)
    except OSError as error:
        raise ValueError(f"画像として読み込めません: {path.name}") from error
    # 代表色は、未設定の時か明示的な置換の時だけ、この画像の抽出結果にする（手動入力は受け付けない）
    use_extracted = replace_palette or not profile.palette
    palette = extracted if use_extracted else profile.palette
    image_ids = profile.reference_image_ids
    if not already_registered:
        image_ids = (*image_ids, image_id)
    return replace(
        profile,
        palette=palette,
        reference_image_ids=image_ids,
        provenance=replace(profile.provenance, updated_at=registered_at),
    )
