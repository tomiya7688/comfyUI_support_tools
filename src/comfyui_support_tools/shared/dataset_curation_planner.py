"""Pure planner: group-aware train/validation split and caption policy per LoRA usage.

ファイル読込・GPU・学習は行わない。同じ入力からは常に同じ計画を返す。
"""

from __future__ import annotations

import random
from collections import defaultdict

from .contracts.dataset_curation import (
    LORA_USAGES,
    CaptionPolicy,
    DatasetCurationPlan,
    DatasetCurationRequest,
)

# 用途ごとのcaption方針。吸収概念はLoRAへ学習させ captionから外す。caption概念は可変属性として captionへ残す。
# caption形式は既定値で、後から変更できるよう表として置く。
_CAPTION_POLICY_TABLE: dict[str, tuple[tuple[str, ...], tuple[str, ...], str]] = {
    "character": (
        ("identity", "face", "unique_hairstyle", "unique_accessory"),
        ("pose", "expression", "camera", "background", "clothing"),
        "hybrid",
    ),
    "clothing": (
        ("garment_design",),
        ("person_identity", "pose", "background", "lighting"),
        "hybrid",
    ),
    "style": (
        ("line", "coloring", "shading", "rendering"),
        ("subject", "composition", "content"),
        "tags",
    ),
    "object": (
        ("object_identity", "geometry"),
        ("viewpoint", "environment", "lighting", "composition"),
        "short_natural",
    ),
    "pose": (
        ("concept",),
        ("pose", "viewpoint", "expression", "background"),
        "tags",
    ),
}


# {
#   責務: [resolve_caption_policy: LoRA用途からcaption方針を解決する]
#   処理: [用途の許容値を検査し、方針表から吸収概念・caption概念・形式を取り出す]
#   引数: [usage: LoRA用途の文字列]
#   戻り値: [CaptionPolicy: 用途に対応するcaption方針]
#   エラー: [ValueError: 用途が未知の場合]
# }
def resolve_caption_policy(usage: str) -> CaptionPolicy:
    if usage not in LORA_USAGES:
        raise ValueError(f"usageは {', '.join(LORA_USAGES)} のいずれかで指定してください")
    absorbed, caption, caption_format = _CAPTION_POLICY_TABLE[usage]
    return CaptionPolicy(
        usage=usage,
        absorbed_concepts=absorbed,
        caption_concepts=caption,
        caption_format=caption_format,
    )


# {
#   責務: [plan_dataset_curation: 画像一覧から、group単位の決定的なtrain/validation分割と caption方針を作る]
#   処理: [group_idごとに画像をまとめ、seeded shuffleしたgroup順に目標枚数へ達するまでvalidationへ回す。最後の1 groupは学習側に残す]
#   引数: [request: 用途・画像一覧・validation比率・seedを持つ計画入力]
#   戻り値: [DatasetCurationPlan: train/validation画像ID、caption方針、警告コードを持つ計画]
#   エラー: [ValueError: 計画入力が不正な場合]
# }
def plan_dataset_curation(request: DatasetCurationRequest) -> DatasetCurationPlan:
    groups: dict[str, list[str]] = defaultdict(list)
    for entry in sorted(request.images, key=lambda item: item.image_id):
        groups[entry.group_id].append(entry.image_id)

    group_keys = sorted(groups)
    random.Random(request.seed).shuffle(group_keys)

    image_count = len(request.images)
    target = (
        max(1, round(image_count * request.validation_ratio)) if request.validation_ratio > 0 else 0
    )

    validation_ids: list[str] = []
    for index, group_key in enumerate(group_keys):
        if len(validation_ids) >= target:
            break
        if index == len(group_keys) - 1:
            # 最後の1 groupは学習側に残し、学習画像が0枚になることを防ぐ。
            break
        validation_ids.extend(groups[group_key])

    validation_set = set(validation_ids)
    train_ids = tuple(
        sorted(entry.image_id for entry in request.images if entry.image_id not in validation_set)
    )

    warnings: list[str] = []
    if target > 0 and not validation_ids:
        warnings.append("validation_empty")
    elif target > 0 and len(validation_ids) < target:
        warnings.append("validation_short")

    return DatasetCurationPlan(
        usage=request.usage,
        train_image_ids=train_ids,
        validation_image_ids=tuple(sorted(validation_ids)),
        caption_policy=resolve_caption_policy(request.usage),
        warnings=tuple(warnings),
    )
