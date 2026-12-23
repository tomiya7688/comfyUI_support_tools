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


# {
# 責務: [ _region: テスト用に編集許可範囲だけを指定した正規化済みの編集範囲を作る ]
# 処理: [ 1: 同じ矩形を対象範囲と編集許可範囲として持つ範囲を組み立てる, 2: 正規化済みの範囲を返す ]
# 引数: [ left: 左端, top: 上端, right: 右端（含まない）, bottom: 下端（含まない） ]
# 戻り値: [ NormalizedRetouchRegion: テスト用の編集範囲 ]
# }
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


# {
# 責務: [ RectsOverlapTest: 矩形の重なり判定が面積の共有だけを重なりとみなすことを検証する ]
# フィールド: [ なし ]
# }
class RectsOverlapTest(unittest.TestCase):
    # {
    # 責務: [ test_overlapping_rects_are_detected: 一部が重なる2つの矩形を重なりとして判定することを検証する ]
    # 処理: [ 1: 一部が重なる矩形の組を判定する, 2: 真になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_overlapping_rects_are_detected(self):
        self.assertTrue(rects_overlap(PixelRect(0, 0, 10, 10), PixelRect(5, 5, 15, 15)))

    # {
    # 責務: [ test_touching_edges_do_not_overlap: 辺が接するだけの矩形を重なりとしないことを検証する ]
    # 処理: [ 1: 右端と左端が接する組を判定する, 2: 下端と上端が接する組を判定する, 3: 両方とも偽になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_touching_edges_do_not_overlap(self):
        # 右端と左端が接するだけなら面積を共有しない
        self.assertFalse(rects_overlap(PixelRect(0, 0, 10, 10), PixelRect(10, 0, 20, 10)))
        self.assertFalse(rects_overlap(PixelRect(0, 0, 10, 10), PixelRect(0, 10, 10, 20)))

    # {
    # 責務: [ test_separated_rects_do_not_overlap: 離れた2つの矩形を重なりとしないことを検証する ]
    # 処理: [ 1: 離れた矩形の組を判定する, 2: 偽になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_separated_rects_do_not_overlap(self):
        self.assertFalse(rects_overlap(PixelRect(0, 0, 10, 10), PixelRect(20, 20, 30, 30)))

    # {
    # 責務: [ test_contained_rect_overlaps: 包含される矩形を重なりとして判定することを検証する ]
    # 処理: [ 1: 大きい矩形に含まれる小さい矩形の組を判定する, 2: 真になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_contained_rect_overlaps(self):
        self.assertTrue(rects_overlap(PixelRect(0, 0, 100, 100), PixelRect(40, 40, 50, 50)))


# {
# 責務: [ RegionBatchPlanTest: 編集範囲の一括実行計画が干渉の連結関係どおりに組を作ることを検証する ]
# フィールド: [ なし ]
# }
class RegionBatchPlanTest(unittest.TestCase):
    # {
    # 責務: [ test_independent_regions_form_separate_batches: 干渉しない範囲が別々の組になり確認不要となることを検証する ]
    # 処理: [ 1: 離れた2範囲の計画を作る, 2: 組の内容と確認の要否を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_independent_regions_form_separate_batches(self):
        regions = (_region(0, 0, 10, 10), _region(50, 50, 60, 60))
        plan = plan_region_batches(regions)
        self.assertEqual(plan.batches, ((0,), (1,)))
        self.assertFalse(plan.needs_order_confirmation)

    # {
    # 責務: [ test_overlapping_regions_need_order_confirmation: 重なる範囲を1組にまとめ操作順の確認を必要とすることを検証する ]
    # 処理: [ 1: 重なる2範囲と離れた1範囲の計画を作る, 2: 組の内容と確認の要否を確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_overlapping_regions_need_order_confirmation(self):
        regions = (_region(0, 0, 10, 10), _region(5, 5, 15, 15), _region(50, 50, 60, 60))
        plan = plan_region_batches(regions)
        self.assertEqual(plan.batches, ((0, 1), (2,)))
        self.assertTrue(plan.needs_order_confirmation)

    # {
    # 責務: [ test_chain_of_overlaps_is_one_batch: 重なりが連鎖する範囲が両端が離れていても1組になることを検証する ]
    # 処理: [ 1: 順に重なる3範囲の計画を作る, 2: 1つの組にまとまり確認が必要になることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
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

    # {
    # 責務: [ test_pair_list_is_sorted_and_empty_input_is_empty: 重なり組の列挙が昇順であり空入力が空結果になることを検証する ]
    # 処理: [ 1: 3範囲の重なり組を列挙して昇順を確認する, 2: 空入力の計画が空であることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_pair_list_is_sorted_and_empty_input_is_empty(self):
        regions = (_region(0, 0, 10, 10), _region(5, 5, 15, 15), _region(8, 8, 9, 9))
        self.assertEqual(find_overlapping_region_pairs(regions), ((0, 1), (0, 2), (1, 2)))
        empty = plan_region_batches(())
        self.assertEqual(empty.batches, ())
        self.assertFalse(empty.needs_order_confirmation)

    # {
    # 責務: [ test_plan_is_deterministic: 同じ入力から同じ実行計画が得られることを検証する ]
    # 処理: [ 1: 同じ入力で計画を2回作る, 2: 2つの結果が等しいことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_plan_is_deterministic(self):
        regions = (_region(0, 0, 10, 10), _region(5, 5, 15, 15), _region(50, 50, 60, 60))
        self.assertEqual(plan_region_batches(regions), plan_region_batches(regions))


# {
# 責務: [ _intent: テスト用に部位と操作を指定した編集意図を作る ]
# 処理: [ 1: 部位と操作を組み合わせて編集意図を作る, 2: 編集意図を返す ]
# 引数: [ target: 対象部位, operation: 編集操作 ]
# 戻り値: [ BodyRetouchIntent: テスト用の編集意図 ]
# }
def _intent(target: BodyRetouchTarget, operation: BodyRetouchOperation) -> BodyRetouchIntent:
    return BodyRetouchIntent(target=target, operation=operation)


# {
# 責務: [ OpposingIntentTest: 逆向きの操作が同じ部位に同時に指定された組だけを列挙することを検証する ]
# フィールド: [ なし ]
# }
class OpposingIntentTest(unittest.TestCase):
    # {
    # 責務: [ test_opposite_operations_on_same_target_are_paired: 同じ部位の増加と減少の組を列挙することを検証する ]
    # 処理: [ 1: 同じ部位の増加と減少の意図を作る, 2: 組の添字が列挙されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_opposite_operations_on_same_target_are_paired(self):
        intents = (
            _intent(BodyRetouchTarget.CHEST_VOLUME, BodyRetouchOperation.INCREASE),
            _intent(BodyRetouchTarget.CHEST_VOLUME, BodyRetouchOperation.DECREASE),
        )
        self.assertEqual(find_opposing_intent_pairs(intents), ((0, 1),))

    # {
    # 責務: [ test_lengthen_and_shorten_are_opposite: 延長と短縮が逆向きの組として列挙されることを検証する ]
    # 処理: [ 1: 同じ部位の短縮と延長の意図を作る, 2: 組の添字が列挙されることを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_lengthen_and_shorten_are_opposite(self):
        intents = (
            _intent(BodyRetouchTarget.LEG_LENGTH, BodyRetouchOperation.SHORTEN),
            _intent(BodyRetouchTarget.LEG_LENGTH, BodyRetouchOperation.LENGTHEN),
        )
        self.assertEqual(find_opposing_intent_pairs(intents), ((0, 1),))

    # {
    # 責務: [ test_different_targets_are_not_opposing: 部位が異なる逆向きの操作を組にしないことを検証する ]
    # 処理: [ 1: 部位の違う増加と減少の意図を作る, 2: 組が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
    def test_different_targets_are_not_opposing(self):
        intents = (
            _intent(BodyRetouchTarget.ARM_LENGTH, BodyRetouchOperation.INCREASE),
            _intent(BodyRetouchTarget.LEG_LENGTH, BodyRetouchOperation.DECREASE),
        )
        self.assertEqual(find_opposing_intent_pairs(intents), ())

    # {
    # 責務: [ test_same_direction_and_repair_are_not_opposing: 同方向の操作と修復を逆向きの組にしないことを検証する ]
    # 処理: [ 1: 同じ部位の修復と同方向の操作の意図を作る, 2: 組が無いことを確認する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ なし ]
    # }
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
