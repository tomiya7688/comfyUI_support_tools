from __future__ import annotations

import unittest

from src.comfyui_support_tools.shared.model_compatibility import (
    CompatibilityStatus,
    check_lora_compatibility,
)
from src.comfyui_support_tools.shared.model_identity import classify_model


# {
# 責務: [ LoraCompatibilityTests: LoRA とベースモデルの系統と種類の互換性判定を検証する ]
# フィールド: [ ]
# }
class LoraCompatibilityTests(unittest.TestCase):
    # {
    # 責務: [ test_same_known_family_is_compatible: 同じ既知の系統同士は互換であることを確認する ]
    # 処理: [ 1: 同じ系統の組み合わせを用意する, 2: 互換性を判定する, 3: 互換であることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_same_known_family_is_compatible(self):
        lora = classify_model("models/loras/sdxl/style.safetensors")
        base_model = classify_model("models/checkpoints/sdxl/base.safetensors")

        result = check_lora_compatibility(lora, base_model)

        self.assertEqual(result.status, CompatibilityStatus.COMPATIBLE)
        self.assertIn("family-level", result.reason)

    # {
    # 責務: [ test_different_known_families_are_incompatible: 異なる既知の系統同士は非互換であることを確認する ]
    # 処理: [ 1: 異なる系統の組み合わせを用意する, 2: 互換性を判定する, 3: 非互換であることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_different_known_families_are_incompatible(self):
        lora = classify_model("models/loras/sd15/style.safetensors")
        base_model = classify_model("models/unet/flux1-dev.safetensors")

        result = check_lora_compatibility(lora, base_model)

        self.assertEqual(result.status, CompatibilityStatus.INCOMPATIBLE)
        self.assertIn("sd1.5", result.reason)
        self.assertIn("flux", result.reason)

    # {
    # 責務: [ test_unknown_family_stays_unknown: LoRA の系統が不明なら判定も不明のままになることを確認する ]
    # 処理: [ 1: 系統不明の LoRA を用意する, 2: 互換性を判定する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unknown_family_stays_unknown(self):
        lora = classify_model("models/loras/unknown/style.safetensors")
        base_model = classify_model("models/checkpoints/sdxl/base.safetensors")

        result = check_lora_compatibility(lora, base_model)

        self.assertEqual(result.status, CompatibilityStatus.UNKNOWN)
        self.assertIn("No recognized family marker", result.reason)

    # {
    # 責務: [ test_unknown_base_family_stays_unknown: 基本モデルの系統が不明なら判定も不明のままになることを確認する ]
    # 処理: [ 1: 系統不明の基本モデルを用意する, 2: 互換性を判定する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unknown_base_family_stays_unknown(self):
        lora = classify_model("models/loras/sdxl/style.safetensors")
        base_model = classify_model("models/checkpoints/base.safetensors")

        result = check_lora_compatibility(lora, base_model)

        self.assertEqual(result.status, CompatibilityStatus.UNKNOWN)

    # {
    # 責務: [ test_wrong_adapter_kind_stays_unknown: アダプターの種類が誤っている場合は判定が不明のままになることを確認する ]
    # 処理: [ 1: 誤った種類のアダプターを用意する, 2: 互換性を判定する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_wrong_adapter_kind_stays_unknown(self):
        checkpoint = classify_model("models/checkpoints/sdxl/base.safetensors")
        base_model = classify_model("models/checkpoints/sdxl/other.safetensors")

        result = check_lora_compatibility(checkpoint, base_model)

        self.assertEqual(result.status, CompatibilityStatus.UNKNOWN)
        self.assertIn("not LoRA", result.reason)

    # {
    # 責務: [ test_wrong_base_kind_stays_unknown: 基本モデルの種類が誤っている場合は判定が不明のままになることを確認する ]
    # 処理: [ 1: 誤った種類の基本モデルを用意する, 2: 互換性を判定する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_wrong_base_kind_stays_unknown(self):
        lora = classify_model("models/loras/sdxl/style.safetensors")
        vae = classify_model("models/vae/sdxl/vae.safetensors")

        result = check_lora_compatibility(lora, vae)

        self.assertEqual(result.status, CompatibilityStatus.UNKNOWN)
        self.assertIn("expected checkpoint or UNet", result.reason)


if __name__ == "__main__":
    unittest.main()
