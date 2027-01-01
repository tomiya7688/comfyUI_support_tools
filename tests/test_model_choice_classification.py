from __future__ import annotations

import unittest

from scripts.backend.model_choice_classification import classify_base_model_choice
from src.comfyui_support_tools.shared.model_identity import ModelFamily, ModelKind


# {
# 責務: [ ModelChoiceClassificationTests: モデル候補の種類と系統の分類を、カタログの情報から検証する ]
# フィールド: [ ]
# }
class ModelChoiceClassificationTests(unittest.TestCase):
    # {
    # 責務: [ test_classifies_checkpoint_from_catalog_kind_and_path_family: カタログの種類とパスの系統からチェックポイントが分類されることを確認する ]
    # 処理: [ 1: カタログの種類とパスを用意する, 2: 分類を実行する, 3: チェックポイントに分類されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_classifies_checkpoint_from_catalog_kind_and_path_family(self):
        result = classify_base_model_choice(
            "sdxl/base.safetensors",
            {"checkpoints": ["sdxl/base.safetensors"], "unets": []},
        )

        self.assertEqual(result.family, ModelFamily.SDXL)
        self.assertEqual(result.kind, ModelKind.CHECKPOINT)
        self.assertIn("declared model kind checkpoint", result.kind_reason)

    # {
    # 責務: [ test_classifies_unet_from_catalog_kind: カタログの種類から UNet が分類されることを確認する ]
    # 処理: [ 1: UNet のカタログ種類を用意する, 2: 分類を実行する, 3: UNet に分類されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_classifies_unet_from_catalog_kind(self):
        result = classify_base_model_choice(
            "flux/dev.safetensors",
            {"checkpoints": [], "unets": ["flux/dev.safetensors"]},
        )

        self.assertEqual(result.family, ModelFamily.FLUX)
        self.assertEqual(result.kind, ModelKind.UNET)

    # {
    # 責務: [ test_conflicting_catalog_membership_keeps_kind_unknown: カタログの所属が矛盾する時は種類が不明のままになることを確認する ]
    # 処理: [ 1: 矛盾する所属を用意する, 2: 分類を実行する, 3: 種類が不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_conflicting_catalog_membership_keeps_kind_unknown(self):
        result = classify_base_model_choice(
            "sdxl/shared.safetensors",
            {"checkpoints": ["sdxl/shared.safetensors"], "unets": ["sdxl/shared.safetensors"]},
        )

        self.assertEqual(result.family, ModelFamily.SDXL)
        self.assertEqual(result.kind, ModelKind.UNKNOWN)
        self.assertIn("ambiguous", result.kind_reason)

    # {
    # 責務: [ test_unknown_family_remains_unknown: 系統が不明のモデルは不明のままになることを確認する ]
    # 処理: [ 1: 系統不明のモデルを用意する, 2: 分類を実行する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unknown_family_remains_unknown(self):
        result = classify_base_model_choice(
            "base.safetensors",
            {"checkpoints": ["base.safetensors"], "unets": []},
        )

        self.assertEqual(result.family, ModelFamily.UNKNOWN)
        self.assertEqual(result.kind, ModelKind.CHECKPOINT)


if __name__ == "__main__":
    unittest.main()
