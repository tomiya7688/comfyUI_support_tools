"""LoRA dataset curation contracts: image entries, request, caption policy, and plan."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

# LoRA用途の許容値。用途ごとのcaption方針は dataset_curation_planner が解決する。
LORA_USAGES: tuple[str, ...] = ("character", "clothing", "style", "object", "pose")

# caption形式の許容値。tags=タグ列、short_natural/long_natural=自然文、hybrid=タグ+文。
CAPTION_FORMATS: tuple[str, ...] = ("tags", "short_natural", "long_natural", "hybrid")


# {
#   責務: [DatasetImageEntry: 学習画像1枚の識別子と近重複グループ識別子を保持する]
#   フィールド: [image_id: 画像の安定ID, group_id: near-duplicate等をまとめる分割単位ID]
# }
@dataclass(frozen=True)
class DatasetImageEntry:
    image_id: str
    group_id: str

    # {
    #   責務: [__post_init__: 画像IDとグループIDが空でない文字列であることを検証する]
    #   処理: [両フィールドのstrかつ空白のみでないことを検査する]
    #   引数: [self: 画像エントリ]
    #   戻り値: []
    #   エラー: [ValueError: いずれかが空文字またはstr以外の場合]
    # }
    def __post_init__(self) -> None:
        for field_name in ("image_id", "group_id"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name}は空でない文字列で指定してください")


# {
#   責務: [DatasetCurationRequest: 用途・画像一覧・validation比率・seedからなる計画入力を保持する]
#   フィールド: [usage: LoRA用途, images: 学習候補画像の一覧, validation_ratio: validationへ回す比率, seed: 決定的シャッフルのseed]
# }
@dataclass(frozen=True)
class DatasetCurationRequest:
    usage: str
    images: tuple[DatasetImageEntry, ...]
    validation_ratio: float = 0.1
    seed: int = 0

    # {
    #   責務: [__post_init__: 計画入力が計画可能な条件を満たすことを検証する]
    #   処理: [用途の許容値、画像一覧の非空と一意性、比率の範囲（0以上1未満）、seedの型を検査する]
    #   引数: [self: 計画入力]
    #   戻り値: []
    #   エラー: [ValueError: 用途・画像・比率・seedが条件を満たさない場合]
    # }
    def __post_init__(self) -> None:
        if self.usage not in LORA_USAGES:
            raise ValueError(f"usageは {', '.join(LORA_USAGES)} のいずれかで指定してください")
        if not isinstance(self.images, tuple) or not self.images:
            raise ValueError("imagesは1枚以上のDatasetImageEntryのtupleで指定してください")
        if not all(isinstance(entry, DatasetImageEntry) for entry in self.images):
            raise ValueError("imagesの要素はDatasetImageEntryで指定してください")
        image_ids = [entry.image_id for entry in self.images]
        if len(set(image_ids)) != len(image_ids):
            raise ValueError("image_idは重複させないでください")
        if (
            isinstance(self.validation_ratio, bool)
            or not isinstance(self.validation_ratio, (float, int))
            or not isfinite(self.validation_ratio)
            or not 0.0 <= self.validation_ratio < 1.0
        ):
            raise ValueError("validation_ratioは有限の0.0以上1.0未満の数値で指定してください")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise ValueError("seedは整数で指定してください")


# {
#   責務: [CaptionPolicy: 用途ごとに、LoRAへ吸収する概念とcaptionへ残す概念を保持する]
#   フィールド: [usage: LoRA用途, absorbed_concepts: LoRAへ吸収し captionから外す概念, caption_concepts: captionへ可変属性として残す概念, caption_format: caption形式]
# }
@dataclass(frozen=True)
class CaptionPolicy:
    usage: str
    absorbed_concepts: tuple[str, ...]
    caption_concepts: tuple[str, ...]
    caption_format: str

    # {
    #   責務: [__post_init__: caption方針が既知の用途・形式で、概念が重複しないことを検証する]
    #   処理: [用途と形式の許容値、概念tupleの空文字・重複・吸収概念との衝突を検査する]
    #   引数: [self: caption方針]
    #   戻り値: []
    #   エラー: [ValueError: 用途・形式・概念のいずれかが条件を満たさない場合]
    # }
    def __post_init__(self) -> None:
        if self.usage not in LORA_USAGES:
            raise ValueError("caption方針のusageが未知です")
        if self.caption_format not in CAPTION_FORMATS:
            raise ValueError("caption_formatが未知です")
        for field_name in ("absorbed_concepts", "caption_concepts"):
            concepts = getattr(self, field_name)
            if not isinstance(concepts, tuple) or not all(
                isinstance(concept, str) and concept.strip() for concept in concepts
            ):
                raise ValueError(f"{field_name}は空でない文字列のtupleで指定してください")
            if len(set(concepts)) != len(concepts):
                raise ValueError(f"{field_name}は重複させないでください")
        if set(self.absorbed_concepts) & set(self.caption_concepts):
            raise ValueError("吸収する概念とcaptionに残す概念を同時に指定できません")


# {
#   責務: [DatasetCurationPlan: 決定的に作られたtrain/validation分割とcaption方針、警告を保持する]
#   フィールド: [usage: LoRA用途, train_image_ids: 学習画像ID, validation_image_ids: validation画像ID, caption_policy: 用途に対応するcaption方針, warnings: 計画時の警告コード]
# }
@dataclass(frozen=True)
class DatasetCurationPlan:
    usage: str
    train_image_ids: tuple[str, ...]
    validation_image_ids: tuple[str, ...]
    caption_policy: CaptionPolicy
    warnings: tuple[str, ...] = ()

    # {
    #   責務: [__post_init__: 計画の学習・validation画像が重ならず、空でない学習集合を持つことを検証する]
    #   処理: [train集合の非空、train/validationの非交差、用途とcaption方針の一致を検査する]
    #   引数: [self: 分割計画]
    #   戻り値: []
    #   エラー: [ValueError: 分割または用途が不整合な場合]
    # }
    def __post_init__(self) -> None:
        if not self.train_image_ids:
            raise ValueError("train_image_idsは1枚以上必要です")
        if set(self.train_image_ids) & set(self.validation_image_ids):
            raise ValueError("train画像とvalidation画像を重複させないでください")
        if self.caption_policy.usage != self.usage:
            raise ValueError("caption_policyのusageが計画のusageと一致しません")
