from __future__ import annotations

import re

from .contracts.mascot_profile import (
    MAX_PALETTE_COLORS,
    MascotProfile,
    MascotVariant,
    PaletteColor,
)
from .contracts.mascot_prompt import (
    PROFILE_SOURCE,
    VARIANT_SOURCE_PREFIX,
    AdoptedItem,
    MascotPromptResult,
)

# 人物向けの語。出力のタグ（自由記述）からは除外する
_PERSON_TERM_PATTERN = re.compile(
    r"\b(?:body|outfit|underwear|age|clothing|lingerie)\b", re.IGNORECASE
)
# 列挙値から英語の固定語彙への対応表（項目キーごと）。対応表にない値は自由記述として扱う
_TERM_TABLE: dict[str, dict[str, str]] = {
    "kind": {
        "ghost": "ghost",
        "animal": "animal",
        "object": "object",
        "creature": "creature",
        "other": "unspecified creature",
    },
    "form.outline": {
        "round": "round outline",
        "angular": "angular outline",
        "blob": "blob shape",
        "irregular": "irregular outline",
        "other": "unspecified outline",
    },
    "material.finish": {
        "matte": "matte",
        "glossy": "glossy",
        "translucent": "translucent",
        "glowing": "glowing",
        "fabric": "fabric texture",
        "plush": "plush toy",
        "cel_shaded": "cel shading",
        "other": "unspecified finish",
    },
    "expression.eyes": {
        "dot": "dot eyes",
        "round": "round eyes",
        "closed": "closed eyes",
        "sleepy": "sleepy eyes",
        "cross": "cross eyes",
        "other": "unspecified eyes",
    },
    "expression.mouth": {
        "none": "no mouth",
        "smile": "smiling mouth",
        "open": "open mouth",
        "flat": "flat mouth",
        "fang": "fangs",
        "other": "unspecified mouth",
    },
}


# {
#   責務: [_term: 列挙値を英語の固定語彙へ変換する]
#   処理: [対応表に項目キーの値があれば変換後の語を、なければ元の値をそのまま返す。空は空のまま返す]
#   引数: [table_key: 対応表の項目キー, raw: 列挙値または自由記述]
#   戻り値: [str: プロンプトに使う語。未指定なら空文字]
# }
def _term(table_key: str, raw: str) -> str:
    if not raw:
        return ""
    return _TERM_TABLE.get(table_key, {}).get(raw, raw)


# {
#   責務: [_append: 採用する項目を、空と人物向けの語を除いて採用一覧へ追加する]
#   処理: [前後の空白を除き、空または人物向けの語を含む場合は採用せず、それ以外を採用項目として追加する]
#   引数: [items: 採用項目の一覧（追加先）, field: 項目名, text: 採用する値, source: 由来]
#   戻り値: []
# }
def _append(items: list[AdoptedItem], field: str, text: str, source: str) -> None:
    normalized = text.strip()
    if not normalized or _PERSON_TERM_PATTERN.search(normalized) is not None:
        return
    items.append(AdoptedItem(field=field, value=normalized, source=source))


# {
#   責務: [_find_variant: 指定された variant_id の差分を探す]
#   処理: [variant_id が None なら None を返し、指定があれば profile.variants から一致するものを返す]
#   引数: [profile: マスコットprofile, variant_id: 差分ID（未指定はNone）]
#   戻り値: [MascotVariant | None: 一致した差分。未指定ならNone]
#   エラー: [ValueError: variant_idが文字列でない、または存在しない場合]
# }
def _find_variant(profile: MascotProfile, variant_id: str | None) -> MascotVariant | None:
    if variant_id is None:
        return None
    if not isinstance(variant_id, str):
        raise ValueError("variant_idは文字列で指定してください")
    for variant in profile.variants:
        if variant.variant_id == variant_id:
            return variant
    raise ValueError(f"variant_idが存在しません: {variant_id}")


# {
#   責務: [_ranked_palette: 代表色を割合の降順（同割合は色コード昇順）で上位N色に絞る]
#   処理: [割合の降順、色コードの昇順で並べ、先頭max_palette_colors件を返す]
#   引数: [palette: 代表色のtuple, max_palette_colors: 採用する最大色数]
#   戻り値: [tuple[PaletteColor, ...]: 採用する代表色]
# }
def _ranked_palette(
    palette: tuple[PaletteColor, ...], max_palette_colors: int
) -> tuple[PaletteColor, ...]:
    ranked = sorted(palette, key=lambda color: (-color.ratio, color.hex))
    return tuple(ranked[:max_palette_colors])


# {
#   責務: [build_mascot_prompt: マスコットprofileから、固定順序のプロンプトと採用項目の一覧を決定的に作る]
#   処理: [kind、form、palette、material、expression、小道具、注記の順に採用し、variantの上書きを適用して由来を記録する。negative_termsは順序を保って連結する]
#   引数: [profile: マスコットprofile, variant_id: 適用する差分ID（未指定はNone）, include_palette: 代表色を含めるか, max_palette_colors: 採用する代表色の最大数]
#   戻り値: [MascotPromptResult: プロンプト、ネガティブ文字列、採用項目の一覧]
#   エラー: [ValueError: profileの型不正、max_palette_colorsの範囲外、存在しないvariant_idの場合]
# }
def build_mascot_prompt(
    profile: MascotProfile,
    variant_id: str | None = None,
    *,
    include_palette: bool = True,
    max_palette_colors: int = 3,
) -> MascotPromptResult:
    if not isinstance(profile, MascotProfile):
        raise ValueError("profileはMascotProfileで指定してください")
    if (
        isinstance(max_palette_colors, bool)
        or not isinstance(max_palette_colors, int)
        or not 1 <= max_palette_colors <= MAX_PALETTE_COLORS
    ):
        raise ValueError(f"max_palette_colorsは1〜{MAX_PALETTE_COLORS}の整数で指定してください")

    variant = _find_variant(profile, variant_id)
    variant_source = f"{VARIANT_SOURCE_PREFIX}{variant.variant_id}" if variant else PROFILE_SOURCE
    items: list[AdoptedItem] = []

    # 1. 種別
    _append(items, "kind", _term("kind", profile.kind.value), PROFILE_SOURCE)

    # 2. 形状（outline, size_impression, limb_count, has_feet, description の順）
    form = profile.form
    _append(items, "form.outline", _term("form.outline", form.outline), PROFILE_SOURCE)
    _append(items, "form.size_impression", form.size_impression, PROFILE_SOURCE)
    if form.limb_count is not None:
        unit = "limb" if form.limb_count == 1 else "limbs"
        _append(items, "form.limb_count", f"{form.limb_count} {unit}", PROFILE_SOURCE)
    if form.has_feet is not None:
        _append(items, "form.has_feet", "feet" if form.has_feet else "no feet", PROFILE_SOURCE)
    _append(items, "form.description", form.description, PROFILE_SOURCE)

    # 3. 代表色（variantに代表色があればそれを上書きとして使う）
    if include_palette:
        if variant is not None and variant.palette:
            palette, palette_source = variant.palette, variant_source
        else:
            palette, palette_source = profile.palette, PROFILE_SOURCE
        for color in _ranked_palette(palette, max_palette_colors):
            _append(items, "palette", color.hex, palette_source)

    # 4. 質感（variantの上書きがあれば使う）
    if variant is not None and variant.material is not None:
        material, material_source = variant.material, variant_source
    else:
        material, material_source = profile.material, PROFILE_SOURCE
    _append(items, "material", _term("material.finish", material.finish), material_source)
    _append(items, "material.description", material.description, material_source)

    # 5. 表情（variantの上書きがあれば使う）
    if variant is not None and variant.expression is not None:
        expression, expression_source = variant.expression, variant_source
    else:
        expression, expression_source = profile.expression, PROFILE_SOURCE
    _append(
        items,
        "expression.eyes",
        _term("expression.eyes", expression.eyes),
        expression_source,
    )
    _append(
        items,
        "expression.mouth",
        _term("expression.mouth", expression.mouth),
        expression_source,
    )
    _append(items, "expression.description", expression.description, expression_source)

    # 6. 小道具（名前順ではなく登録順）
    for accessory in profile.accessories:
        position = accessory.position.strip()
        value = f"{accessory.name} ({position})" if position else accessory.name
        _append(items, f"accessory:{accessory.name}", value, PROFILE_SOURCE)

    # 7. 注記（差分の季節・ポーズは自由記述として最後に置く）
    if variant is not None:
        _append(items, "variant.season", variant.season, variant_source)
        _append(items, "variant.pose", variant.pose, variant_source)

    prompt = ", ".join(item.value for item in items)
    # 避けたい要素は順序を保ってそのまま連結する
    negative_prompt = ", ".join(profile.negative_terms)
    return MascotPromptResult(
        prompt=prompt,
        negative_prompt=negative_prompt,
        adopted=tuple(items),
    )
