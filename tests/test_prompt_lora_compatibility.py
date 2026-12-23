from __future__ import annotations

import unittest

from scripts.backend.prompt_lora_compatibility import (
    assess_prompt_loras,
    extract_lora_references,
    validate_prompt_loras,
)
from src.comfyui_support_tools.shared.model_compatibility import CompatibilityStatus


# {
# 責務: [ PromptLoraCompatibilityTests: プロンプト中の LoRA 名と基本モデルの系統の互換性を検証する ]
# フィールド: [ ]
# }
class PromptLoraCompatibilityTests(unittest.TestCase):
    # {
    # 責務: [ test_extracts_unique_lora_names_in_prompt_order: プロンプトから一意な LoRA 名が出現順に取り出されることを確認する ]
    # 処理: [ 1: 同じ名前を含むプロンプトを用意する, 2: LoRA 名を取り出す, 3: 一意な名前が出現順になることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_extracts_unique_lora_names_in_prompt_order(self):
        self.assertEqual(
            extract_lora_references("<lora:sdxl/style:0.8>, <LoRA:sdxl/style:0.4> <lora:char:1>"),
            ["sdxl/style", "char"],
        )

    # {
    # 責務: [ test_detects_definite_family_mismatch: 系統が明確に食い違うことを検知できることを確認する ]
    # 処理: [ 1: 系統の異なる LoRA と基本モデルを用意する, 2: 互換性を判定する, 3: 不一致として検知されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_detects_definite_family_mismatch(self):
        findings = assess_prompt_loras(
            "portrait, <lora:flux/detail:0.8>",
            "sdxl/base.safetensors",
            {
                "checkpoints": ["sdxl/base.safetensors"],
                "unets": [],
                "loras": ["flux/detail.safetensors"],
            },
        )

        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].result.status, CompatibilityStatus.INCOMPATIBLE)
        self.assertIn("does not match", findings[0].result.reason)

    # {
    # 責務: [ test_unique_basename_is_resolved_and_family_match_is_compatible: 一意なベース名が解決され、系統が一致すれば互換になることを確認する ]
    # 処理: [ 1: 一意なベース名の LoRA を用意する, 2: 解決と判定を行う, 3: 互換になることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unique_basename_is_resolved_and_family_match_is_compatible(self):
        findings = assess_prompt_loras(
            "<lora:style:0.7>",
            "sdxl/base.safetensors",
            {
                "checkpoints": ["sdxl/base.safetensors"],
                "unets": [],
                "loras": ["sdxl/style.safetensors"],
            },
        )

        self.assertEqual(findings[0].resolved_name, "sdxl/style.safetensors")
        self.assertEqual(findings[0].result.status, CompatibilityStatus.COMPATIBLE)
        self.assertIn("family-level", findings[0].result.reason)

    # {
    # 責務: [ test_workflow_override_keeps_base_family_unknown: ワークフローによる上書きでは基本モデルの系統が不明のままになることを確認する ]
    # 処理: [ 1: ワークフローの上書きを設定する, 2: 系統を判定する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_workflow_override_keeps_base_family_unknown(self):
        findings = assess_prompt_loras(
            "<lora:sdxl/style:0.7>",
            None,
            {"checkpoints": [], "unets": [], "loras": ["sdxl/style.safetensors"]},
            base_model_reason="Workflow loader selection is ambiguous.",
        )

        self.assertEqual(findings[0].result.status, CompatibilityStatus.UNKNOWN)
        self.assertIn("Workflow loader selection is ambiguous.", findings[0].result.reason)

    # {
    # 責務: [ test_missing_or_ambiguous_catalog_matches_remain_unknown: カタログに無い、または曖昧な一致の場合は不明のままになることを確認する ]
    # 処理: [ 1: 無い名前と曖昧な名前を用意する, 2: 一致を判定する, 3: 不明のままになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_missing_or_ambiguous_catalog_matches_remain_unknown(self):
        choices = {
            "checkpoints": ["sdxl/base.safetensors"],
            "unets": [],
            "loras": ["sdxl/style.safetensors", "flux/style.safetensors"],
        }
        findings = assess_prompt_loras(
            "<lora:style:1>, <lora:not-installed:1>",
            "sdxl/base.safetensors",
            choices,
        )

        self.assertEqual([item.result.status for item in findings], [
            CompatibilityStatus.UNKNOWN,
            CompatibilityStatus.UNKNOWN,
        ])
        self.assertIn("ambiguous", findings[0].result.reason)
        self.assertIn("No matching", findings[1].result.reason)

    # {
    # 責務: [ test_incompatible_lora_prevents_generation_but_unknown_only_warns: 非互換の LoRA は生成を止め、不明な場合は警告に留まることを確認する ]
    # 処理: [ 1: 非互換と不明の場合をそれぞれ用意する, 2: 生成可否を判定する, 3: 非互換は止まり不明は警告に留まることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_incompatible_lora_prevents_generation_but_unknown_only_warns(self):
        choices = {
            "checkpoints": ["sdxl/base.safetensors"],
            "unets": [],
            "loras": ["flux/detail.safetensors"],
        }
        logs = []
        with self.assertRaisesRegex(ValueError, "生成を中止"):
            validate_prompt_loras(
                "<lora:flux/detail:1>", "sdxl/base.safetensors", choices, logs.append
            )
        self.assertIn("[incompatible]", logs[0])

        unknown_logs = []
        findings = validate_prompt_loras(
            "<lora:missing:1>", "sdxl/base.safetensors", choices, unknown_logs.append
        )
        self.assertEqual(findings[0].result.status, CompatibilityStatus.UNKNOWN)
        self.assertIn("[unknown]", unknown_logs[0])


if __name__ == "__main__":
    unittest.main()
