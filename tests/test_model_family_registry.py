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


# {
#   責務: [
#     DetectorRegistryTests: family detector registryの登録・順序・適用種別・フォールバックを検証する
#   ]
#   フィールド: [
#     なし（各test methodが独立したregistryを作る）
#   ]
# }
class DetectorRegistryTests(unittest.TestCase):
    # {
    #   責務: [
    #     test_new_family_can_be_registered_without_editing_default_detectors: 既定detectorを編集せず新familyを登録できることを検証する
    #   ]
    #   処理: [
    #     1: 既定registryに独自detectorを登録する
    #     2: catalog宣言つきmetadataで分類する
    #     3: familyと証拠の出所を検査する
    #   ]
    #   引数: [
    #     self: テストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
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

    # {
    #   責務: [
    #     test_default_registry_keeps_standard_detector_order: 既定registryの標準detector順序を検証する
    #   ]
    #   処理: [
    #     1: 既定registryを作る
    #     2: detector idの順序を検査する
    #   ]
    #   引数: [
    #     self: テストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_default_registry_keeps_standard_detector_order(self):
        registry = build_default_family_detector_registry()
        self.assertEqual(registry.detector_ids, ("metadata", "path", "tensor"))

    # {
    #   責務: [
    #     test_duplicate_or_empty_detector_id_is_rejected: 重複idと空idの登録が拒否されることを検証する
    #   ]
    #   処理: [
    #     1: 既存idと同じdetectorの登録がValueErrorになることを確認する
    #     2: 空idのdetectorの登録がValueErrorになることを確認する
    #   ]
    #   引数: [
    #     self: テストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
    def test_duplicate_or_empty_detector_id_is_rejected(self):
        registry = ModelFamilyDetectorRegistry([_CatalogFamilyDetector("catalog", "sdxl")])
        with self.assertRaises(ValueError):
            registry.register(_CatalogFamilyDetector("catalog", "flux"))
        with self.assertRaises(ValueError):
            registry.register(_CatalogFamilyDetector("", "flux"))

    # {
    #   責務: [
    #     test_detector_applies_only_to_declared_kinds: detectorが宣言された種別にだけ適用されることを検証する
    #   ]
    #   処理: [
    #     1: 種別を限定したdetectorと全種別detectorを含むregistryを作る
    #     2: checkpointに適用されるdetectorを検査する
    #     3: loraに適用されるdetectorを検査する
    #   ]
    #   引数: [
    #     self: テストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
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

    # {
    #   責務: [
    #     test_unregistered_family_from_detector_falls_back_to_unknown: 未登録familyを返すdetectorがunknownへfallbackすることを検証する
    #   ]
    #   処理: [
    #     1: 未対応familyを宣言するdetectorを登録する
    #     2: 分類結果のfamilyと理由を検査する
    #   ]
    #   引数: [
    #     self: テストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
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

    # {
    #   責務: [
    #     test_conflicting_detector_evidence_becomes_unknown: 矛盾するdetector証拠がunknownになることを検証する
    #   ]
    #   処理: [
    #     1: 既定registryへ別familyを宣言するdetectorを登録する
    #     2: 分類結果がunknownで矛盾理由を含むことを検査する
    #   ]
    #   引数: [
    #     self: テストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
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

    # {
    #   責務: [
    #     test_provenance_records_strength_and_detector_for_each_signal: 各証拠の強度と検出detectorが記録されることを検証する
    #   ]
    #   処理: [
    #     1: path と metadata の証拠を含む分類を行う
    #     2: 証拠ごとの(detector_id, strength)の組を検査する
    #   ]
    #   引数: [
    #     self: テストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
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

    # {
    #   責務: [
    #     test_resolver_handles_empty_unknown_and_single_family: 空・unknown・単一familyの解決結果を検証する
    #   ]
    #   処理: [
    #     1: 空の証拠がunknownになることを検査する
    #     2: unknownの証拠が理由つきで返ることを検査する
    #     3: 単一familyの証拠がそのfamilyになることを検査する
    #   ]
    #   引数: [
    #     self: テストケース
    #   ]
    #   戻り値: [
    #     None
    #   ]
    # }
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
