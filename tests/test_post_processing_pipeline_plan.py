from __future__ import annotations

import json
import unittest

from comfyui_support_tools.shared.post_processing.pipeline_plan import (
    PROCESSOR_FAILURE_INSPECTOR,
    PROCESSOR_FORMAT_SAVE,
    PROCESSOR_MOSAIC,
    PROCESSOR_NSFW_DETECTOR,
    build_default_specs,
    build_plan,
)
from comfyui_support_tools.shared.post_processing.processor_types import (
    STAGE_DETECTION,
    STAGE_INSPECTION,
    STAGE_TRANSFORM,
    DetectedRegion,
    ProcessorResult,
    ProcessorSpec,
)


# {
#   責務: [ProcessorSpecTest: ProcessorSpec の値検証を確認するテスト群]
#   フィールド: [なし]
# }
class ProcessorSpecTest(unittest.TestCase):
    # {
    #   責務: [test_invalid_name_is_rejected: 不正な処理器名が拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_invalid_name_is_rejected(self) -> None:
        for name in ("", "Mosaic", "1mosaic", "mosaic-x"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                ProcessorSpec(name=name, stage=STAGE_TRANSFORM)

    # {
    #   責務: [test_unknown_stage_is_rejected: 未知の処理段階が拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_unknown_stage_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ProcessorSpec(name="mosaic", stage="unknown")

    # {
    #   責務: [test_enabled_must_be_bool: enabledが非boolのとき拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_enabled_must_be_bool(self) -> None:
        with self.assertRaises(ValueError):
            ProcessorSpec(name="mosaic", stage=STAGE_TRANSFORM, enabled=1)  # type: ignore[arg-type]

    # {
    #   責務: [test_requires_is_normalized_to_tuple: requiresのlistがtupleへ正規化されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_requires_is_normalized_to_tuple(self) -> None:
        spec = ProcessorSpec(name="mosaic", stage=STAGE_TRANSFORM, requires=["nsfw_detector"])
        self.assertEqual(spec.requires, ("nsfw_detector",))

    # {
    #   責務: [test_requires_rejects_self_duplicate_and_string: 自己参照・重複・文字列のrequiresが拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_requires_rejects_self_duplicate_and_string(self) -> None:
        with self.assertRaises(ValueError):
            ProcessorSpec(name="mosaic", stage=STAGE_TRANSFORM, requires=("mosaic",))
        with self.assertRaises(ValueError):
            ProcessorSpec(name="mosaic", stage=STAGE_TRANSFORM, requires=("a", "a"))
        with self.assertRaises(ValueError):
            ProcessorSpec(name="mosaic", stage=STAGE_TRANSFORM, requires="nsfw_detector")  # type: ignore[arg-type]


# {
#   責務: [DetectedRegionTest: DetectedRegion の座標・寸法・信頼度の検証を確認するテスト群]
#   フィールド: [なし]
# }
class DetectedRegionTest(unittest.TestCase):
    # {
    #   責務: [test_valid_region_metadata_is_json_serializable: 領域のmetadataがJSONへ直列化できることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_valid_region_metadata_is_json_serializable(self) -> None:
        region = DetectedRegion(x=0, y=4, width=10, height=8, label="nsfw", score=0.75)
        encoded = json.dumps(region.to_metadata())
        self.assertIn('"score": 0.75', encoded)

    # {
    #   責務: [test_invalid_geometry_is_rejected: 不正な座標・寸法が拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_invalid_geometry_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            DetectedRegion(x=-1, y=0, width=1, height=1)
        with self.assertRaises(ValueError):
            DetectedRegion(x=0, y=0, width=0, height=1)
        with self.assertRaises(ValueError):
            DetectedRegion(x=True, y=0, width=1, height=1)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            DetectedRegion(x=0, y=0, width=1.5, height=1)  # type: ignore[arg-type]

    # {
    #   責務: [test_invalid_score_and_label_are_rejected: 範囲外の信頼度と長すぎるラベルが拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_invalid_score_and_label_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            DetectedRegion(x=0, y=0, width=1, height=1, score=1.2)
        with self.assertRaises(ValueError):
            DetectedRegion(x=0, y=0, width=1, height=1, score=float("nan"))
        with self.assertRaises(ValueError):
            DetectedRegion(x=0, y=0, width=1, height=1, label="x" * 65)


# {
#   責務: [ProcessorResultTest: ProcessorResult の状態・理由・領域の整合性を確認するテスト群]
#   フィールド: [なし]
# }
class ProcessorResultTest(unittest.TestCase):
    # {
    #   責務: [test_rejected_and_failed_require_reason: rejected/failedは理由が無いと拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_rejected_and_failed_require_reason(self) -> None:
        for status in ("rejected", "failed"):
            with self.subTest(status=status), self.assertRaises(ValueError):
                ProcessorResult(processor_name="failure_inspector", status=status, reason=" ")

    # {
    #   責務: [test_skipped_cannot_have_regions: skippedの結果が領域を持つと拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_skipped_cannot_have_regions(self) -> None:
        region = DetectedRegion(x=0, y=0, width=1, height=1)
        with self.assertRaises(ValueError):
            ProcessorResult(processor_name="nsfw_detector", status="skipped", regions=[region])

    # {
    #   責務: [test_unknown_status_and_non_region_are_rejected: 未知の状態と不正な領域の要素が拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_unknown_status_and_non_region_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ProcessorResult(processor_name="mosaic", status="done")
        with self.assertRaises(ValueError):
            ProcessorResult(processor_name="mosaic", status="applied", regions=[{"x": 0}])  # type: ignore[list-item]

    # {
    #   責務: [test_metadata_records_status_reason_and_regions: 結果のmetadataに状態・領域が残ることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_metadata_records_status_reason_and_regions(self) -> None:
        region = DetectedRegion(x=1, y=2, width=3, height=4, label="nsfw", score=0.5)
        result = ProcessorResult(processor_name="nsfw_detector", status="applied", regions=[region])
        metadata = result.to_metadata()
        self.assertEqual(metadata["processor"], "nsfw_detector")
        self.assertEqual(metadata["status"], "applied")
        self.assertEqual(metadata["regions"][0]["width"], 3)
        json.dumps(metadata)


# {
#   責務: [BuildPlanTest: build_plan の段階順・ON/OFF・依存検証を確認するテスト群]
#   フィールド: [なし]
# }
class BuildPlanTest(unittest.TestCase):
    # {
    #   責務: [test_default_plan_runs_in_stage_order: 既定計画が段階順に並ぶことを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_default_plan_runs_in_stage_order(self) -> None:
        plan = build_plan(build_default_specs())
        self.assertEqual(
            plan.step_names,
            (
                PROCESSOR_FAILURE_INSPECTOR,
                PROCESSOR_NSFW_DETECTOR,
                PROCESSOR_MOSAIC,
                PROCESSOR_FORMAT_SAVE,
            ),
        )
        self.assertEqual(plan.disabled, ())

    # {
    #   責務: [test_inspection_and_mosaic_toggle_independently: 破綻隔離とモザイクを独立してON/OFFできることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_inspection_and_mosaic_toggle_independently(self) -> None:
        plan = build_plan(build_default_specs(inspection_enabled=False))
        self.assertNotIn(PROCESSOR_FAILURE_INSPECTOR, plan.step_names)
        self.assertIn(PROCESSOR_MOSAIC, plan.step_names)
        self.assertEqual(plan.disabled, (PROCESSOR_FAILURE_INSPECTOR,))

        plan = build_plan(build_default_specs(mosaic_enabled=False))
        self.assertIn(PROCESSOR_FAILURE_INSPECTOR, plan.step_names)
        self.assertNotIn(PROCESSOR_MOSAIC, plan.step_names)

    # {
    #   責務: [test_mosaic_without_detector_is_rejected: NSFW検出OFFでモザイクONの計画が拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_mosaic_without_detector_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_plan(build_default_specs(nsfw_detection_enabled=False))

    # {
    #   責務: [test_disabled_dependent_does_not_require_its_dependency: 無効な依存元は依存先の有効化を要求しないことを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_disabled_dependent_does_not_require_its_dependency(self) -> None:
        plan = build_plan(build_default_specs(nsfw_detection_enabled=False, mosaic_enabled=False))
        self.assertNotIn(PROCESSOR_NSFW_DETECTOR, plan.step_names)

    # {
    #   責務: [test_new_processor_is_placed_by_stage_without_changing_defaults: 新規処理器が既定定義を変えず段階順に入ることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_new_processor_is_placed_by_stage_without_changing_defaults(self) -> None:
        specs = build_default_specs()
        specs.append(ProcessorSpec(name="quality_check", stage=STAGE_INSPECTION))
        plan = build_plan(specs)
        self.assertEqual(plan.step_names[0], PROCESSOR_FAILURE_INSPECTOR)
        self.assertEqual(plan.step_names[1], "quality_check")

    # {
    #   責務: [test_same_stage_keeps_definition_order: 同段階の処理器が定義順を保つことを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_same_stage_keeps_definition_order(self) -> None:
        specs = [
            ProcessorSpec(name="retouch_b", stage=STAGE_TRANSFORM),
            ProcessorSpec(name="retouch_a", stage=STAGE_TRANSFORM),
            ProcessorSpec(name="detect", stage=STAGE_DETECTION),
        ]
        self.assertEqual(build_plan(specs).step_names, ("detect", "retouch_b", "retouch_a"))

    # {
    #   責務: [test_duplicate_names_are_rejected: 処理器名の重複が拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_duplicate_names_are_rejected(self) -> None:
        specs = [
            ProcessorSpec(name="mosaic", stage=STAGE_TRANSFORM),
            ProcessorSpec(name="mosaic", stage=STAGE_TRANSFORM, enabled=False),
        ]
        with self.assertRaises(ValueError):
            build_plan(specs)

    # {
    #   責務: [test_dependency_must_come_before_dependent: 依存先が後段にある計画が拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_dependency_must_come_before_dependent(self) -> None:
        specs = [
            ProcessorSpec(name="mosaic", stage=STAGE_DETECTION, requires=("nsfw_detector",)),
            ProcessorSpec(name=PROCESSOR_NSFW_DETECTOR, stage=STAGE_TRANSFORM),
        ]
        with self.assertRaises(ValueError):
            build_plan(specs)

    # {
    #   責務: [test_unregistered_dependency_is_rejected: 未登録の依存先が拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_unregistered_dependency_is_rejected(self) -> None:
        specs = [ProcessorSpec(name="mosaic", stage=STAGE_TRANSFORM, requires=("ghost",))]
        with self.assertRaises(ValueError):
            build_plan(specs)

    # {
    #   責務: [test_non_spec_item_is_rejected: ProcessorSpec以外の要素が拒否されることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_non_spec_item_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_plan(["mosaic"])  # type: ignore[list-item]

    # {
    #   責務: [test_plan_metadata_is_json_serializable: 計画のmetadataがJSONへ直列化できることを確認する]
    #   処理: [1: 対象の入力で呼び出し、期待どおりに失敗または成功することを確認する]
    #   引数: [self: unittest.TestCase のインスタンス]
    #   戻り値: []
    # }
    def test_plan_metadata_is_json_serializable(self) -> None:
        plan = build_plan(build_default_specs(inspection_enabled=False))
        metadata = plan.to_metadata()
        self.assertEqual(metadata["disabled"], [PROCESSOR_FAILURE_INSPECTOR])
        self.assertEqual(metadata["steps"][1]["requires"], [PROCESSOR_NSFW_DETECTOR])
        json.dumps(metadata)


if __name__ == "__main__":
    unittest.main()
