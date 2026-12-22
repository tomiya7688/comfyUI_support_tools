"""family preset に従う prompt 変換（タグ正規化・品質タグの配置・negative の合成）。

モデルを呼ばず、文字列の決定的な変換だけを行う純粋ロジック。
タグの並び（キャラ・作品・画風の順など）の高度な規則は段階2以降で扱う。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from comfyui_support_tools.shared.anime_txt2img.family_presets import (
    QUALITY_POSITION_PREFIX,
    AnimeFamilyPreset,
)


# {
#   責務: [PromptIntent: 利用者が指定したprompt材料を保持する]
#   フィールド: [
#     tags: 利用者のタグ（指定順を保つ）
#     natural_language: 自然文の補足（非対応familyでは除外される）
#     rating: 指定するratingタグ（Noneなら指定しない）
#     include_quality: family の品質タグを付けるか
#     extra_negative_tags: 利用者が追加するnegativeタグ
#   ]
#   処理: [なし: 値の保持のみ]
# }
@dataclass(frozen=True)
class PromptIntent:
    tags: tuple[str, ...] = ()
    natural_language: str = ""
    rating: str | None = None
    include_quality: bool = True
    extra_negative_tags: tuple[str, ...] = ()


# {
#   責務: [PromptResult: family別に変換したpositive/negativeのprompt文字列と警告を保持する]
#   フィールド: [
#     positive: 変換後のpositive prompt（カンマ区切り）
#     negative: 変換後のnegative prompt（カンマ区切り）
#     warnings: 除外や競合など利用者へ知らせる内容
#   ]
#   処理: [なし: 値の保持のみ]
# }
@dataclass(frozen=True)
class PromptResult:
    positive: str
    negative: str
    warnings: tuple[str, ...]


# {
#   責務: [normalize_tag: タグの前後空白と連続空白を整え、小文字に統一する]
#   処理: [
#     1: 連続する空白を1つの空白にまとめる
#     2: 前後の空白を除き小文字へ変換する
#   ]
#   引数: [tag: 正規化前のタグ文字列]
#   戻り値: [str: 正規化後のタグ（空なら空文字）]
# }
def normalize_tag(tag: str) -> str:
    # 空白の並びを1つにまとめ、比較と重複判定を安定させる
    return " ".join(tag.split()).lower()


# {
#   責務: [_unique: 正規化した空でないタグを、初出順を保って重複なしで返す]
#   処理: [
#     1: 各タグを正規化する
#     2: 空文字と既出のタグを除く
#     3: 初出順のタプルとして返す
#   ]
#   引数: [tags: タグの列]
#   戻り値: [タプル: 正規化・重複除去済みのタグ]
# }
def _unique(tags: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    result: list[str] = []
    for tag in tags:
        normalized = normalize_tag(tag)
        # 空文字と既出のタグは捨てる
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
    return tuple(result)


# {
#   責務: [build_anime_prompt: family presetに従ってpositive/negativeのprompt文字列を組み立てる]
#   処理: [
#     1: ratingがfamilyで使えるか確認し、非対応なら警告して除外する、未知の値なら失敗させる
#     2: 自然文がfamilyで使えるか確認し、非対応なら警告して除外する
#     3: 品質タグを指定位置（prefix / suffix）へ配置してpositiveを組み立てる
#     4: family既定のnegativeに利用者のnegativeを合成する
#     5: positiveとnegativeに同じタグがあれば警告を追加する
#   ]
#   引数: [
#     preset: 変換に使うfamily preset
#     intent: 利用者が指定したprompt材料
#   ]
#   戻り値: [PromptResult: 変換後のpositive/negativeと警告]
#   エラー: [ValueError: ratingがfamilyの許可一覧にない値の場合]
# }
def build_anime_prompt(preset: AnimeFamilyPreset, intent: PromptIntent) -> PromptResult:
    warnings: list[str] = []

    rating_part: tuple[str, ...] = ()
    if intent.rating is not None:
        allowed = _unique(preset.rating_tags)
        rating = normalize_tag(intent.rating)
        if not allowed:
            warnings.append(f"{preset.display_name} は rating タグ非対応のため除外しました")
        elif rating not in allowed:
            raise ValueError(f"{preset.display_name} で未知の rating です: {intent.rating}")
        else:
            rating_part = (rating,)

    natural_part: tuple[str, ...] = ()
    natural = " ".join(intent.natural_language.split())
    if natural:
        if preset.natural_language_supported:
            natural_part = (natural,)
        else:
            warnings.append(f"{preset.display_name} は自然文 prompt 非対応のため除外しました")

    quality = _unique(preset.quality_tags) if intent.include_quality else ()
    tags = _unique(intent.tags)

    # 品質タグの位置は family 設定に従い、rating は常に先頭寄りに置く
    if preset.quality_position == QUALITY_POSITION_PREFIX:
        positive_parts = rating_part + quality + tags + natural_part
    else:
        positive_parts = rating_part + tags + natural_part + quality
    positive = _unique(positive_parts)

    negative = _unique(preset.negative_base_tags + intent.extra_negative_tags)

    # 同じタグが両方にあると意図が衝突するため、除去せず警告で知らせる
    positive_set = set(positive)
    for tag in negative:
        if tag in positive_set:
            warnings.append(f"positive と negative に同じタグがあります: {tag}")

    return PromptResult(
        positive=", ".join(positive),
        negative=", ".join(negative),
        warnings=tuple(warnings),
    )
