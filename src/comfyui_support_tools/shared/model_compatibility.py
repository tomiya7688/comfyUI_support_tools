"""Conservative family-level compatibility checks for LoRA and base models."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .model_identity import ModelClassification, ModelFamily, ModelKind


# {
# 責務: [ CompatibilityStatus: LoRAと基底モデルの互換判定結果の列挙 ]
# フィールド: [ COMPATIBLE: 家族が一致, INCOMPATIBLE: 家族が不一致, UNKNOWN: 判定できない ]
# }
class CompatibilityStatus(str, Enum):
    COMPATIBLE = "compatible"
    INCOMPATIBLE = "incompatible"
    UNKNOWN = "unknown"


# {
# 責務: [ CompatibilityResult: 互換判定の状態と理由文を保持する ]
# フィールド: [ status: 判定状態, reason: 理由文 ]
# }
@dataclass(frozen=True)
class CompatibilityResult:
    status: CompatibilityStatus
    reason: str


# {
# 責務: [ check_lora_compatibility: LoRAと基底モデルの家族レベルの互換を判定する ]
# 処理: [ 1: LoRAの種別がLORAでなければUNKNOWNにする, 2: 基底の種別がCHECKPOINTかUNETでなければUNKNOWNにする, 3: どちらかの家族がUNKNOWNならUNKNOWNにする, 4: 家族が異なればINCOMPATIBLEにする, 5: 一致すればCOMPATIBLEにする ]
# 引数: [ lora: LoRAのModelClassification, base_model: 基底モデルのModelClassification ]
# 戻り値: [ result: CompatibilityResult（不明を一致とみなさない） ]
# }
def check_lora_compatibility(
    lora: ModelClassification,
    base_model: ModelClassification,
) -> CompatibilityResult:
    """Compare recognized model families without treating unknown as a match."""
    if lora.kind is not ModelKind.LORA:
        return CompatibilityResult(
            CompatibilityStatus.UNKNOWN,
            f"The adapter kind is {lora.kind.value}, not LoRA.",
        )
    if base_model.kind not in {ModelKind.CHECKPOINT, ModelKind.UNET}:
        return CompatibilityResult(
            CompatibilityStatus.UNKNOWN,
            f"The base model kind is {base_model.kind.value}; expected checkpoint or UNet.",
        )
    if ModelFamily.UNKNOWN in {lora.family, base_model.family}:
        return CompatibilityResult(
            CompatibilityStatus.UNKNOWN,
            "Cannot compare model families: "
            f"LoRA: {lora.family_reason} Base model: {base_model.family_reason}",
        )
    if lora.family is not base_model.family:
        return CompatibilityResult(
            CompatibilityStatus.INCOMPATIBLE,
            f"LoRA family {lora.family.value} does not match "
            f"base model family {base_model.family.value}. "
            f"LoRA: {lora.family_reason} Base model: {base_model.family_reason}",
        )
    return CompatibilityResult(
        CompatibilityStatus.COMPATIBLE,
        f"Both models are identified as {lora.family.value}; this is a family-level match. "
        f"LoRA: {lora.family_reason} Base model: {base_model.family_reason}",
    )
