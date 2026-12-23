from __future__ import annotations

import unittest

from comfyui_support_tools.shared.body_retouch_conflict import (
    find_opposing_intent_pairs,
    find_overlapping_region_pairs,
    plan_region_batches,
    rects_overlap,
)
from comfyui_support_tools.shared.contracts.body_retouch_intent import (
    BodyRetouchIntent,
    BodyRetouchOperation,
    BodyRetouchTarget,
)
from comfyui_support_tools.shared.contracts.body_retouch_region import (
    NormalizedRetouchRegion,
    PixelRect,
    RetouchEditMode,
)


def _region(left: int, top: int, right: int, bottom: int) -> NormalizedRetouchRegion:
    # テスト用に編集許可範囲だけを指定した正規化済みの範囲を作る
    rect = PixelRect(left=left, top=top, right=right, bottom=bottom)
    return NormalizedRetouchRegion(
        mode=RetouchEditMode.STRUCTURED,
        character_id="char-1",
        target_rect=rect,
        target_points=(),
        edit_allowed_rect=rect,
    )


class RectsOverlapTest(unittest.TestCase):
    def test_overlapping_rects_are_detected(self):
        self.assertTrue(
            rects_overlap(PixelRect(0, 0, 10, 10), PixelRect(5, 5, 15, 15))
        )

    def test_touching_edges_do_not_overlap(self):
        # 右端と左端が接するだけなら面積を共有しない
        self.assertFalse(
            rects_overlap(PixelRect(0, 0, 10, 10), PixelRect(10, 0, 20, 10))
        )
        self.assertFalse(
            rects_overlap(PixelRect(0, 0, 10, 10), PixelRect(0, 10, 10, 20))
        )

    def test_separated_rects_do_not_overlap(self):
        self.assertFalse(
            rects_overlap(PixelRect(0, 0, 10, 10), PixelRect(20, 20, 30, 30))
        )

    def test_contained_rect_overlaps(self):
        self.assertTrue(
            rects_overlap(PixelRect(0, 0, 100, 100), PixelRect(40, 40, 50, 50))
        )


class RegionBatchPlanTest(unittest.TestCase):
    def test_independent_regions_form_separate_batches(self):
        regions = (_region(0, 0, 10, 10), _region(50, 50, 60, 60))
        plan = plan_region_batches(regions)
        self.assertEqual(plan.batches, ((0,), (1,)))
        self.assertFalse(plan.needs_order_confirmation)

    def test_overlapping_regions_need_order_confirmation(self):
        regions = (_region(0, 0, 10, 10), _region(5, 5, 15, 15), _region(50, 50, 60, 60))
        plan = plan_region_batches(regions)
        self.assertEqual(plan.batches, ((0, 1), (2,)))
        self.assertTrue(plan.needs_order_confirmation)

    def test_chain_of_overlaps_is_one_batch(self):
        # 0と1、1と2が重なるなら、0と2が離れていても1つの組になる
        regions = (
            _region(0, 0, 10, 10),
            _region(8, 0, 20, 10),
            _region(18, 0, 30, 10),
        )
        plan = plan_region_batches(regions)
        self.assertEqual(plan.batches, ((0, 1, 2),))
        self.assertTrue(plan.needs_order_confirmation)

    def test_pair_list_is_sorted_and_empty_input_is_empty(self):
        regions = (_region(0, 0, 10, 10), _region(5, 5, 15, 15), _region(8, 8, 9, 9))
        self.assertEqual(find_overlapping_region_pairs(regions), ((0, 1), (0, 2), (1, 2)))
        empty = plan_region_batches(())
        self.assertEqual(empty.batches, ())
        self.assertFalse(empty.needs_order_confirmation)

    def test_plan_is_deterministic(self):
        regions = (_region(0, 0, 10, 10), _region(5, 5, 15, 15), _region(50, 50, 60, 60))
        self.assertEqual(plan_region_batches(regions), plan_region_batches(regions))


def _intent(
    target: BodyRetouchTarget, operation: BodyRetouchOperation
) -> BodyRetouchIntent:
    return BodyRetouchIntent(target=target, operation=operation)


class OpposingIntentTest(unittest.TestCase):
    def test_opposite_operations_on_same_target_are_paired(self):
        intents = (
            _intent(BodyRetouchTarget.CHEST_VOLUME, BodyRetouchOperation.INCREASE),
            _intent(BodyRetouchTarget.CHEST_VOLUME, BodyRetouchOperation.DECREASE),
        )
        self.assertEqual(find_opposing_intent_pairs(intents), ((0, 1),))

    def test_lengthen_and_shorten_are_opposite(self):
        intents = (
            _intent(BodyRetouchTarget.LEG_LENGTH, BodyRetouchOperation.SHORTEN),
            _intent(BodyRetouchTarget.LEG_LENGTH, BodyRetouchOperation.LENGTHEN),
        )
        self.assertEqual(find_opposing_intent_pairs(intents), ((0, 1),))

    def test_different_targets_are_not_opposing(self):
        intents = (
            _intent(BodyRetouchTarget.ARM_LENGTH, BodyRetouchOperation.INCREASE),
            _intent(BodyRetouchTarget.LEG_LENGTH, BodyRetouchOperation.DECREASE),
        )
        self.assertEqual(find_opposing_intent_pairs(intents), ())

    def test_same_direction_and_repair_are_not_opposing(self):
        intents = (
            _intent(BodyRetouchTarget.HAND, BodyRetouchOperation.REPAIR),
            _intent(BodyRetouchTarget.HAND, BodyRetouchOperation.REPAIR),
            _intent(BodyRetouchTarget.HAND, BodyRetouchOperation.INCREASE),
            _intent(BodyRetouchTarget.HAND, BodyRetouchOperation.INCREASE),
        )
        self.assertEqual(find_opposing_intent_pairs(intents), ())


if __name__ == "__main__":
    unittest.main()
