from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from src.comfyui_support_tools.shared.contracts.character_profile_validation import (
    validate_text_tuple,
)

# 衣装の判定カテゴリ（固定順。この順番で適用計画を並べる）
OUTFIT_CATEGORIES = (
    "upper_body_clothing",
    "lower_body_clothing",
    "footwear",
    "headwear",
    "outerwear",
    "innerwear",
    "accessory",
)
# 計画の各手順の動作値
APPLY_ACTIONS = ("apply", "suppress", "visibility")


# {
#   責務: [OutfitApplicationStep: 衣装差分1件の適用判断を保持する]
#   フィールド: [category: 判定カテゴリ, trait: 衣装の特徴, action: apply/suppress/visibility]
# }
@dataclass(frozen=True)
class OutfitApplicationStep:
    category: str
    trait: str
    action: str

    # {
    #   責務: [__post_init__: 手順のカテゴリ・特徴・動作の形式を検証する]
    #   処理: [カテゴリと動作が既定値に含まれ、特徴が空でない文字列か確認する]
    #   引数: [self: 検証対象の手順]
    #   戻り値: []
    #   エラー: [ValueError: カテゴリ・特徴・動作が不正な場合]
    # }
    def __post_init__(self) -> None:
        if self.category not in OUTFIT_CATEGORIES:
            raise ValueError(f"未知の衣装カテゴリです: {self.category}")
        if not isinstance(self.trait, str) or not self.trait.strip():
            raise ValueError("traitは空でない文字列で指定してください")
        if self.action not in APPLY_ACTIONS:
            raise ValueError(f"未知の適用動作です: {self.action}")


# {
#   責務: [OutfitApplicationPlan: 衣装差分の決定的な適用計画を保持し、動作別の特徴を取り出す]
#   フィールド: [steps: カテゴリ固定順に並んだ適用手順]
# }
@dataclass(frozen=True)
class OutfitApplicationPlan:
    steps: tuple[OutfitApplicationStep, ...] = ()

    # {
    #   責務: [traits_for: 指定動作の特徴を計画順に取り出す]
    #   処理: [stepsからactionが一致する特徴を順番を保って抽出する]
    #   引数: [self: 適用計画, action: apply/suppress/visibility]
    #   戻り値: [tuple[str, ...]: 指定動作の特徴。計画順]
    # }
    def traits_for(self, action: str) -> tuple[str, ...]:
        return tuple(step.trait for step in self.steps if step.action == action)


# {
#   責務: [plan_outfit_application: 衣装差分を固定順の適用計画へ変換する]
#   処理: [入力を検証し、OUTFIT_CATEGORIES順に特徴を並べる。指定カテゴリは suppress、innerwear は visibility、それ以外は apply とする。適用対象の重複は先頭の1件だけ残す]
#   引数: [traits_by_category: カテゴリ別の衣装特徴, suppressed_categories: ユーザーが明示して登録衣装を外すカテゴリ]
#   戻り値: [OutfitApplicationPlan: 決定的な適用計画]
#   エラー: [ValueError: カテゴリや特徴の形式が不正な場合]
# }
def plan_outfit_application(
    traits_by_category: Mapping[str, tuple[str, ...]],
    suppressed_categories: tuple[str, ...] = (),
) -> OutfitApplicationPlan:
    validate_text_tuple("suppressed_categories", suppressed_categories)
    for category, traits in traits_by_category.items():
        _validate_category(category)
        validate_text_tuple(f"traits_by_category[{category}]", traits)
    for category in suppressed_categories:
        _validate_category(category)

    suppressed = frozenset(suppressed_categories)
    steps: list[OutfitApplicationStep] = []
    # 適用・保留の対象に入れた特徴。抑制されたカテゴリの特徴は重複判定に使わない
    active_seen: set[str] = set()
    for category in OUTFIT_CATEGORIES:
        for trait in traits_by_category.get(category, ()):
            if category in suppressed:
                steps.append(OutfitApplicationStep(category, trait, "suppress"))
                continue
            if trait in active_seen:
                continue
            active_seen.add(trait)
            action = "visibility" if category == "innerwear" else "apply"
            steps.append(OutfitApplicationStep(category, trait, action))
    return OutfitApplicationPlan(steps=tuple(steps))


# {
#   責務: [_validate_category: 衣装カテゴリ名が既定の判定カテゴリに含まれるか検証する]
#   処理: [OUTFIT_CATEGORIESとの一致を確認する]
#   引数: [category: 検証対象のカテゴリ名]
#   戻り値: []
#   エラー: [ValueError: 未知のカテゴリ名の場合]
# }
def _validate_category(category: str) -> None:
    if category not in OUTFIT_CATEGORIES:
        raise ValueError(f"未知の衣装カテゴリです: {category}")
