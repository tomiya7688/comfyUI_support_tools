from __future__ import annotations

from collections.abc import Mapping, Sequence

from .contracts.prompt_validation_result import PromptValidationResult
from .contracts.structured_prompt import (
    MAX_TAG_LENGTH,
    MAX_TAGS_PER_CATEGORY,
    STRUCTURED_PROMPT_TAG_KEYS,
    STRUCTURED_PROMPT_TEXT_KEYS,
    StructuredPrompt,
)

# 肯定プロンプトへ組み立てる順序（品質タグを先頭に置く）
_POSITIVE_ASSEMBLY_ORDER = ("quality", "character", "composition", "style")
# タグの区切り文字（Stable Diffusion系で一般的な「, 」）
_TAG_SEPARATOR = ", "


# {
#   責務: [normalize_tags: タグ列を前後空白除去・空要素除去・大文字小文字を無視した重複除去で正規化する]
#   処理: [各要素を文字列化して前後空白を除き、空を捨てる。casefoldで既出か判定し、初出の表記を残す]
#   引数: [raw: タグの列]
#   戻り値: [tuple[str, ...]: 正規化済みのタグ（入力順）]
# }
def normalize_tags(raw: Sequence[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    tags: list[str] = []
    for item in raw:
        tag = str(item).strip()
        if not tag:
            continue
        key = tag.casefold()
        if key in seen:
            continue
        seen.add(key)
        tags.append(tag)
    return tuple(tags)


# {
#   責務: [assemble_positive_prompt: カテゴリ別タグから肯定プロンプト文字列を決定的に組み立てる]
#   処理: [未知のカテゴリを拒否し、固定の順序（品質、人物、構図、画風）で各タグを正規化して連結する。全カテゴリをまたいで重複を除く]
#   引数: [categories: カテゴリ名（quality, character, composition, style）からタグ列への対応]
#   戻り値: [str: 「, 」で連結した肯定プロンプト。タグが無ければ空文字]
#   エラー: [ValueError: 未知のカテゴリがある場合]
# }
def assemble_positive_prompt(categories: Mapping[str, Sequence[str]]) -> str:
    _check_category_names(categories)
    seen: set[str] = set()
    ordered: list[str] = []
    for key in _POSITIVE_ASSEMBLY_ORDER:
        for tag in normalize_tags(categories.get(key, ())):
            folded = tag.casefold()
            if folded in seen:
                continue
            seen.add(folded)
            ordered.append(tag)
    return _TAG_SEPARATOR.join(ordered)


# {
#   責務: [build_structured_prompt: カテゴリ別タグと除外タグから構造化プロンプトを決定的に作る]
#   処理: [カテゴリ名を検証し、各カテゴリを正規化して保持する。肯定プロンプトは assemble_positive_prompt、除外プロンプトは negative_tags を正規化して連結する]
#   引数: [categories: カテゴリ名からタグ列への対応, negative_tags: 避けたい要素のタグ列]
#   戻り値: [StructuredPrompt: 組み立て済みの構造化プロンプト]
#   エラー: [ValueError: 未知のカテゴリがある場合]
# }
def build_structured_prompt(
    categories: Mapping[str, Sequence[str]],
    negative_tags: Sequence[str] = (),
) -> StructuredPrompt:
    _check_category_names(categories)
    normalized = {
        key: normalize_tags(categories.get(key, ())) for key in STRUCTURED_PROMPT_TAG_KEYS
    }
    return StructuredPrompt(
        positive_prompt=assemble_positive_prompt(categories),
        negative_prompt=_TAG_SEPARATOR.join(normalize_tags(negative_tags)),
        character=normalized["character"],
        style=normalized["style"],
        composition=normalized["composition"],
        quality=normalized["quality"],
    )


# {
#   責務: [validate_structured_output: LLMなどが返した構造化出力の形式を検証する]
#   処理: [入力がmappingか確認し、必須の文字列項目（肯定は空不可）と、タグ項目の型・件数・文字数を検査する。未知のキーは警告にする]
#   引数: [data: 出力を読み取ったobject]
#   戻り値: [PromptValidationResult: 検証結果（errorsが空なら有効）]
# }
def validate_structured_output(data: object) -> PromptValidationResult:
    if not isinstance(data, Mapping):
        return PromptValidationResult(errors=("出力はobjectで指定してください",))

    errors: list[str] = []
    warnings: list[str] = []
    known = set(STRUCTURED_PROMPT_TEXT_KEYS) | set(STRUCTURED_PROMPT_TAG_KEYS)

    for key in STRUCTURED_PROMPT_TEXT_KEYS:
        if key not in data:
            errors.append(f"{key}がありません")
        elif not isinstance(data[key], str):
            errors.append(f"{key}は文字列で指定してください")
    if isinstance(data.get("positive_prompt"), str) and not data["positive_prompt"].strip():
        errors.append("positive_promptが空です")

    for key in STRUCTURED_PROMPT_TAG_KEYS:
        if key not in data:
            errors.append(f"{key}がありません")
            continue
        value = data[key]
        if not isinstance(value, (list, tuple)) or any(not isinstance(tag, str) for tag in value):
            errors.append(f"{key}は文字列のリストで指定してください")
            continue
        if len(value) > MAX_TAGS_PER_CATEGORY:
            errors.append(f"{key}のタグ数が上限{MAX_TAGS_PER_CATEGORY}を超えています")
        if any(len(tag) > MAX_TAG_LENGTH for tag in value):
            errors.append(f"{key}に文字数上限{MAX_TAG_LENGTH}を超えるタグがあります")

    for key in data:
        if key not in known:
            warnings.append(f"未知のキーを無視します: {key}")

    return PromptValidationResult(errors=tuple(errors), warnings=tuple(warnings))


# {
#   責務: [structured_prompt_from_output: 検証済みの構造化出力を StructuredPrompt へ変換する]
#   処理: [validate_structured_output で検証し、無効なら理由を含めて例外にする。有効ならタグを正規化して StructuredPrompt を作る]
#   引数: [data: LLMなどが返した構造化出力のobject]
#   戻り値: [StructuredPrompt: 変換後の構造化プロンプト]
#   エラー: [ValueError: 出力の検証に失敗した場合]
# }
def structured_prompt_from_output(data: object) -> StructuredPrompt:
    result = validate_structured_output(data)
    if not result.is_valid:
        raise ValueError("; ".join(result.errors))
    return StructuredPrompt(
        positive_prompt=str(data["positive_prompt"]).strip(),
        negative_prompt=str(data["negative_prompt"]).strip(),
        character=normalize_tags(data["character"]),
        style=normalize_tags(data["style"]),
        composition=normalize_tags(data["composition"]),
        quality=normalize_tags(data["quality"]),
    )


# {
#   責務: [_check_category_names: カテゴリ名が既知のタグ分類だけであることを確認する]
#   処理: [キーがSTRUCTURED_PROMPT_TAG_KEYSに含まれるか確認し、未知のものがあれば例外にする]
#   引数: [categories: カテゴリ名からタグ列への対応]
#   戻り値: []
#   エラー: [ValueError: 未知のカテゴリがある場合]
# }
def _check_category_names(categories: Mapping[str, Sequence[str]]) -> None:
    unknown = [key for key in categories if key not in STRUCTURED_PROMPT_TAG_KEYS]
    if unknown:
        raise ValueError(f"未知のカテゴリです: {', '.join(sorted(map(str, unknown)))}")
