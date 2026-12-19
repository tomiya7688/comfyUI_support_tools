from __future__ import annotations

import unittest

from src.comfyui_support_tools.shared.model_family_registry import (
    EvidenceStrength,
    FamilyEvidence,
    ModelEvidenceInput,
    ModelFamilyDetectorRegistry,
    resolve_family_evidence,
)
from src.comfyui_support_tools.shared.model_identity import (
    ModelFamily,
    ModelKind,
    build_default_family_detector_registry,
    classify_model,
)


# {
#   責務: [
#     _CatalogFamilyDetector: テスト用に、metadataの独自keyからfamilyを宣言する拡張detector
#   ]
#   フィールド: [
#     detector_id: 登録識別子
#     applicable_kinds: 適用する種別の集合
#     _family: 宣言されたfamilyの値
#   ]
#   処理: [
#     1: 指定種別に適用される
#     2: 独自keyの値をfamily証拠として返す
#   ]
# }
class _CatalogFamilyDetector:
    """テストfixtureとして、外部catalog宣言を模倣するdetector。"""

    # {
    #   責務: [
    #     __init__: テスト用detectorの識別子・宣言family・適用種別を保持する
    #   ]
    #   処理: [
    #     1: 識別子・適用種別・宣言familyを保存する
    #   ]
    #   引数: [
    #     detector_id: 登録識別子
    #     family: 宣言するfamilyの値
    #     applicable_kinds: 適用する種別（Noneなら全種別）
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def __init__(
        self, detector_id: str, family: str, applicable_kinds: frozenset[str] | None = None
    ) -> None:
        self.detector_id = detector_id
        self.applicable_kinds = applicable_kinds
        self._family = family

    # {
    #   責務: [
    #     detect: 独自catalog keyがあればfamily証拠を返す
    #   ]
    #   処理: [
    #     1: metadataに catalog_family が無ければ空を返す
    #     2: 宣言値を WEAKではなく STRONG の証拠にする
    #   ]
    #   引数: [
    #     evidence: 判定対象の証拠
    #   ]
    #   戻り値: [
    #     signals: 宣言由来の家族証拠
    #   ]
    # }
    def detect(self, evidence: ModelEvidenceInput) -> list[FamilyEvidence]:
        """catalog宣言からfamily証拠を作る。"""
        if not evidence.metadata or "catalog_family" not in evidence.metadata:
            return []
        return [
            FamilyEvidence(
                self._family, EvidenceStrength.STRONG, self.detector_id, "catalog declaration"
            )
        ]


class DetectorRegistryTests(unittest.TestCase):
    def test_new_family_can_be_registered_without_editing_default_detectors(self):
        registry = build_default_family_detector_registry()
        registry.register(_CatalogFamilyDetector("catalog", ModelFamily.SDXL.value))

        result = classify_model(
            "models/checkpoints/generic.safetensors",
            metadata={"catalog_family": "sdxl"},
            declared_kind="checkpoint",
            detector_registry=registry,
        )

        self.assertEqual(result.family, ModelFamily.SDXL)
        self.assertIn("catalog", [evidence.detector_id for evidence in result.family_evidence])

    def test_default_registry_keeps_standard_detector_order(self):
        registry = build_default_family_detector_registry()
        self.assertEqual(registry.detector_ids, ("metadata", "path", "tensor"))

    def test_duplicate_or_empty_detector_id_is_rejected(self):
        registry = ModelFamilyDetectorRegistry([_CatalogFamilyDetector("catalog", "sdxl")])
        with self.assertRaises(ValueError):
            registry.register(_CatalogFamilyDetector("catalog", "flux"))
        with self.assertRaises(ValueError):
            registry.register(_CatalogFamilyDetector("", "flux"))

    def test_detector_applies_only_to_declared_kinds(self):
        registry = ModelFamilyDetectorRegistry(
            [
                _CatalogFamilyDetector("lora_only", "sdxl", frozenset({"lora"})),
                _CatalogFamilyDetector("any_kind", "sdxl"),
            ]
        )

        self.assertEqual(
            [d.detector_id for d in registry.detectors_for("checkpoint")], ["any_kind"]
        )
        self.assertEqual(
            [d.detector_id for d in registry.detectors_for("lora")], ["lora_only", "any_kind"]
        )

    def test_unregistered_family_from_detector_falls_back_to_unknown(self):
        registry = ModelFamilyDetectorRegistry(
            [_CatalogFamilyDetector("catalog", "unsupported-variant")]
        )

        result = classify_model(
            "models/checkpoints/generic.safetensors",
            metadata={"catalog_family": "x"},
            detector_registry=registry,
        )

        self.assertEqual(result.family, ModelFamily.UNKNOWN)
        self.assertIn("not a supported ModelFamily", result.family_reason)

    def test_conflicting_detector_evidence_becomes_unknown(self):
        registry = build_default_family_detector_registry()
        registry.register(_CatalogFamilyDetector("catalog", ModelFamily.FLUX.value))

        result = classify_model(
            "models/checkpoints/sdxl/base.safetensors",
            metadata={"catalog_family": "x"},
            detector_registry=registry,
        )

        self.assertEqual(result.family, ModelFamily.UNKNOWN)
        self.assertIn("Conflicting family signals", result.family_reason)

    def test_provenance_records_strength_and_detector_for_each_signal(self):
        result = classify_model(
            "models/checkpoints/sdxl/base.safetensors",
            metadata={"modelspec.architecture": "stable-diffusion-xl-v1-base"},
        )

        provenance = {
            (evidence.detector_id, evidence.strength) for evidence in result.family_evidence
        }
        self.assertIn(("path", EvidenceStrength.WEAK), provenance)
        self.assertIn(("metadata", EvidenceStrength.MEDIUM), provenance)

    def test_resolver_handles_empty_unknown_and_single_family(self):
        self.assertEqual(resolve_family_evidence([])[0], "unknown")
        unknown = FamilyEvidence(
            "unknown", EvidenceStrength.STRONG, "tensor", "unsupported layout."
        )
        self.assertEqual(resolve_family_evidence([unknown]), ("unknown", "unsupported layout."))
        sdxl = FamilyEvidence("sdxl", EvidenceStrength.WEAK, "path", "path component 'sdxl'")
        self.assertEqual(resolve_family_evidence([sdxl])[0], "sdxl")


if __name__ == "__main__":
    unittest.main()
