"""学習戦略・対象・モデル系統から学習プロファイルを組み立て、保存用のJSONへ変換する純粋関数を提供するモジュール。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields, replace
from types import MappingProxyType
from typing import Any

from comfyui_support_tools.shared.training_strategy_resolver import (
    STRATEGY_ORDER,
    TARGET_TYPES,
    _validate_choice,
)

# モデル系統の一覧。解像度・テキストエンコーダ学習・キャプション形式の既定をモデル系統ごとに切り替える
MODEL_FAMILIES: tuple[str, ...] = ("sd15", "sdxl", "flux", "qwen_image")

# 戦略ごとの基本プロファイル（数値は初期値。実学習での調整は GPU 検証が必要）
_BASE_VALUES: Mapping[str, Mapping[str, Any]] = MappingProxyType(
    {
        "one_shot": {
            "learning_rate": 5e-5,
            "epochs": 20,
            "repeats": 20,
            "rank": 8,
            "alpha": 4,
            "optimizer": "AdamW8bit",
            "scheduler": "constant",
            "batch_strategy": "batch1_accum4",
            "regularization_strength": "strong",
            "caption_dropout": 0.1,
            "tag_shuffle": True,
            "augmentation_policy": "conservative",
            "validation_interval": 50,
            "checkpoint_interval": 100,
            "early_stop_patience": 3,
            "synthetic_expansion": True,
        },
        "low_shot": {
            "learning_rate": 8e-5,
            "epochs": 15,
            "repeats": 15,
            "rank": 8,
            "alpha": 8,
            "optimizer": "AdamW8bit",
            "scheduler": "cosine",
            "batch_strategy": "batch2",
            "regularization_strength": "strong",
            "caption_dropout": 0.1,
            "tag_shuffle": True,
            "augmentation_policy": "conservative",
            "validation_interval": 100,
            "checkpoint_interval": 200,
            "early_stop_patience": 3,
            "synthetic_expansion": True,
        },
        "few_shot": {
            "learning_rate": 1e-4,
            "epochs": 12,
            "repeats": 10,
            "rank": 16,
            "alpha": 8,
            "optimizer": "AdamW8bit",
            "scheduler": "cosine",
            "batch_strategy": "batch2",
            "regularization_strength": "medium",
            "caption_dropout": 0.05,
            "tag_shuffle": True,
            "augmentation_policy": "moderate",
            "validation_interval": 200,
            "checkpoint_interval": 300,
            "early_stop_patience": 3,
            "synthetic_expansion": False,
        },
        "standard": {
            "learning_rate": 1e-4,
            "epochs": 10,
            "repeats": 5,
            "rank": 32,
            "alpha": 16,
            "optimizer": "AdamW",
            "scheduler": "cosine",
            "batch_strategy": "batch4",
            "regularization_strength": "weak",
            "caption_dropout": 0.0,
            "tag_shuffle": True,
            "augmentation_policy": "light",
            "validation_interval": 500,
            "checkpoint_interval": 500,
            "early_stop_patience": 5,
            "synthetic_expansion": False,
        },
        "large": {
            "learning_rate": 1e-4,
            "epochs": 6,
            "repeats": 2,
            "rank": 32,
            "alpha": 16,
            "optimizer": "AdamW",
            "scheduler": "cosine",
            "batch_strategy": "batch4",
            "regularization_strength": "weak",
            "caption_dropout": 0.0,
            "tag_shuffle": True,
            "augmentation_policy": "light",
            "validation_interval": 1000,
            "checkpoint_interval": 1000,
            "early_stop_patience": 3,
            "synthetic_expansion": False,
        },
        "very_large": {
            "learning_rate": 5e-5,
            "epochs": 3,
            "repeats": 1,
            "rank": 64,
            "alpha": 32,
            "optimizer": "AdamW",
            "scheduler": "cosine",
            "batch_strategy": "batch8",
            "regularization_strength": "weak",
            "caption_dropout": 0.0,
            "tag_shuffle": True,
            "augmentation_policy": "none",
            "validation_interval": 2000,
            "checkpoint_interval": 2000,
            "early_stop_patience": 3,
            "synthetic_expansion": False,
        },
    }
)

# 対象の種類ごとの上書き（対象の性質に合わせた最小限の変更）
_TARGET_OVERRIDES: Mapping[str, Mapping[str, Any]] = MappingProxyType(
    {
        "character": {"text_encoder_training": False},
        "person": {"text_encoder_training": False},
        "outfit": {"tag_shuffle": False},
        "object": {"augmentation_policy": "moderate"},
        "style": {"caption_dropout": 0.1},
        "concept": {},
    }
)

# モデル系統ごとの上書き（解像度・テキストエンコーダ・キャプション形式）
_MODEL_OVERRIDES: Mapping[str, Mapping[str, Any]] = MappingProxyType(
    {
        "sd15": {"resolution": 512, "text_encoder_training": True, "caption_format": "tags"},
        "sdxl": {"resolution": 1024, "text_encoder_training": False, "caption_format": "tags"},
        "flux": {
            "resolution": 1024,
            "text_encoder_training": False,
            "caption_format": "natural_language",
        },
        "qwen_image": {
            "resolution": 1024,
            "text_encoder_training": False,
            "caption_format": "natural_language",
        },
    }
)


# {
#   責務: [
#     TrainingProfile: 1回の学習に使う設定値の一式を保持する
#   ]
#   処理: [ なし（値の保持のみ） ]
#   フィールド: [
#     strategy: 戦略名, target_type: 対象の種類, model_family: モデル系統,
#     learning_rate: 学習率, epochs: エポック数, repeats: 繰り返し数, rank: LoRAのrank, alpha: LoRAのalpha,
#     optimizer: 最適化手法, scheduler: 学習率スケジューラ, batch_strategy: バッチ方式,
#     regularization_strength: 正則化の強さ（weak / medium / strong）, caption_dropout: キャプション省略率（0から1）,
#     tag_shuffle: タグを毎回並べ替えるか, augmentation_policy: 拡張方針,
#     validation_interval: 検証の間隔（step）, checkpoint_interval: 保存の間隔（step）,
#     early_stop_patience: 改善が無い検証の許容回数, synthetic_expansion: 擬似データ拡張を使うか,
#     text_encoder_training: テキストエンコーダを学習するか, resolution: 学習解像度（px）,
#     caption_format: キャプション形式
#   ]
# }
@dataclass(frozen=True)
class TrainingProfile:
    strategy: str
    target_type: str
    model_family: str
    learning_rate: float
    epochs: int
    repeats: int
    rank: int
    alpha: int
    optimizer: str
    scheduler: str
    batch_strategy: str
    regularization_strength: str
    caption_dropout: float
    tag_shuffle: bool
    augmentation_policy: str
    validation_interval: int
    checkpoint_interval: int
    early_stop_patience: int
    synthetic_expansion: bool
    text_encoder_training: bool
    resolution: int
    caption_format: str


# {
#   責務: [
#     resolve_training_profile: 戦略・対象・モデル系統から学習プロファイルを組み立てる
#   ]
#   処理: [
#     1: 戦略・対象・モデル系統を検査する, 2: 戦略の基本値を取る,
#     3: 対象の上書きを重ねる, 4: モデル系統の上書きを重ねる,
#     5: advanced_overrides が有れば既知の項目だけを上書きする
#   ]
#   引数: [
#     strategy: 戦略名, target_type: 対象の種類, model_family: モデル系統,
#     advanced_overrides: 個別調整の値（項目名から値への対応。無ければNone）
#   ]
#   戻り値: [ TrainingProfile: 組み立てたプロファイル ]
#   副作用: [ なし ]
#   エラー: [ ValueError: 不正な戦略・対象・モデル系統、または未知の項目名がある場合 ]
#   補足: [ 数値の既定値は初期値であり、実学習での検証（GPU）で調整する ]
# }
def resolve_training_profile(
    strategy: str,
    target_type: str,
    model_family: str,
    advanced_overrides: Mapping[str, Any] | None = None,
) -> TrainingProfile:
    _validate_choice("strategy", strategy, STRATEGY_ORDER)
    _validate_choice("target_type", target_type, TARGET_TYPES)
    _validate_choice("model_family", model_family, MODEL_FAMILIES)

    values: dict[str, Any] = {**_BASE_VALUES[strategy]}
    values.update(_TARGET_OVERRIDES[target_type])
    values.update(_MODEL_OVERRIDES[model_family])
    profile = TrainingProfile(
        strategy=strategy, target_type=target_type, model_family=model_family, **values
    )
    if advanced_overrides:
        known = {item.name for item in fields(TrainingProfile)} - {
            "strategy",
            "target_type",
            "model_family",
        }
        unknown = sorted(set(advanced_overrides) - known)
        if unknown:
            raise ValueError(f"未知の個別設定があります: {', '.join(unknown)}")
        profile = replace(profile, **dict(advanced_overrides))
    return profile


# {
#   責務: [
#     profile_to_json: 学習プロファイルを保存用のJSON文字列へ変換する
#   ]
#   処理: [ 1: 全項目を辞書にする, 2: キー順を固定してJSON文字列にする ]
#   引数: [ profile: 学習プロファイル ]
#   戻り値: [ str: JSON文字列 ]
#   副作用: [ なし ]
# }
def profile_to_json(profile: TrainingProfile) -> str:
    return json.dumps(asdict(profile), ensure_ascii=False, sort_keys=True, indent=2)


# 項目ごとに許可する値の型。bool は int の一種だが、int 項目には通さない。float 項目は整数も許可する（値は変換しない）
_PROFILE_FIELD_TYPES: Mapping[str, tuple[type, ...]] = MappingProxyType(
    {
        "strategy": (str,),
        "target_type": (str,),
        "model_family": (str,),
        "learning_rate": (float, int),
        "epochs": (int,),
        "repeats": (int,),
        "rank": (int,),
        "alpha": (int,),
        "optimizer": (str,),
        "scheduler": (str,),
        "batch_strategy": (str,),
        "regularization_strength": (str,),
        "caption_dropout": (float, int),
        "tag_shuffle": (bool,),
        "augmentation_policy": (str,),
        "validation_interval": (int,),
        "checkpoint_interval": (int,),
        "early_stop_patience": (int,),
        "synthetic_expansion": (bool,),
        "text_encoder_training": (bool,),
        "resolution": (int,),
        "caption_format": (str,),
    }
)


# {
#   責務: [
#     _check_profile_types: 項目ごとの値の型が学習プロファイルの定義と合うか確認する
#   ]
#   処理: [
#     1: 項目ごとに値の型を _PROFILE_FIELD_TYPES と照合する,
#     2: bool を int 項目に通さないようにする, 3: 不一致の項目名をまとめて ValueError にする
#   ]
#   引数: [ data: 項目名から値への辞書（項目名は揃っている前提） ]
#   戻り値: [ なし ]
#   副作用: [ なし ]
#   エラー: [ ValueError: 型が一致しない項目が1つでもある場合 ]
#   補足: [ 値の範囲や選択肢（戦略名など）は検査しない ]
# }
def _check_profile_types(data: Mapping[str, Any]) -> None:
    mismatched: list[str] = []
    for name, allowed in _PROFILE_FIELD_TYPES.items():
        value = data[name]
        if isinstance(value, bool) and bool not in allowed:
            mismatched.append(name)
        elif not isinstance(value, allowed):
            mismatched.append(name)
    if mismatched:
        raise ValueError(f"項目の型が不正です: {', '.join(mismatched)}")


# {
#   責務: [
#     profile_from_json: 保存用のJSON文字列から学習プロファイルを復元する
#   ]
#   処理: [
#     1: JSONを辞書にする, 2: 項目名が過不足なく揃っていることを確認する,
#     3: 項目ごとの値の型を確認する, 4: 項目ごとに値を渡して TrainingProfile を作る
#   ]
#   引数: [ text: profile_to_json が作ったJSON文字列 ]
#   戻り値: [ TrainingProfile: 復元したプロファイル ]
#   副作用: [ なし ]
#   エラー: [ ValueError: JSONでない、項目が揃っていない、または型が不正な場合 ]
#   補足: [ 型のみ検査する。値の範囲や選択肢（戦略名など）は検査しない ]
# }
def profile_from_json(text: str) -> TrainingProfile:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("学習プロファイルのJSONが不正です") from error
    if not isinstance(data, dict):
        raise ValueError("学習プロファイルはJSONオブジェクトで指定してください")
    expected = {item.name for item in fields(TrainingProfile)}
    if set(data) != expected:
        missing = sorted(expected - set(data))
        extra = sorted(set(data) - expected)
        raise ValueError(f"項目が一致しません: 不足={missing}, 余分={extra}")
    _check_profile_types(data)
    return TrainingProfile(**data)
