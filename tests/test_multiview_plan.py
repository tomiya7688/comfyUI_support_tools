from __future__ import annotations

import unittest

from comfyui_support_tools.shared.multiview_plan import (
    WARNING_DUPLICATE_NAME,
    WARNING_ESTIMATED_MAJORITY,
    WARNING_LOW_CONFIDENCE,
    WARNING_MISSING_REQUIRED,
    ViewRecord,
    collect_view_warnings,
    plan_view_completion,
)

# 必要視点の既定の並び。
REQUIRED = ("front", "side", "back")


# {
#   責務: [MultiviewPlanTests: 複数視点の補完計画と警告一覧の純粋関数を確認する]
#   フィールド: [なし: unittestのcase状態は各testで作る]
# }
class MultiviewPlanTests(unittest.TestCase):
    # {
    #   責務: [test_real_views_are_preferred_and_only_missing_are_targets: 実画像を優先し欠損視点だけを補完対象にすることを確認する]
    #   処理: [
    #     1: front・sideに実画像、backに推定画像だけを用意する
    #     2: front・sideはuse_realに入り、backだけが補完対象になることを確認する
    #     3: 推定画像があるbackはreusable_estimatedにも入ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_real_views_are_preferred_and_only_missing_are_targets(self) -> None:
        views = [
            ViewRecord("front", True, 0.9, 0.4),
            ViewRecord("side", True, 0.8, 0.3),
            ViewRecord("back", False, 0.7, 0.35),
        ]
        plan = plan_view_completion(views, REQUIRED)
        self.assertEqual(plan.use_real, ("front", "side"))
        self.assertEqual(plan.complete_targets, ("back",))
        self.assertEqual(plan.reusable_estimated, ("back",))

    # {
    #   責務: [test_estimated_does_not_replace_real: 推定画像が実画像より信頼度が高くても実画像を優先することを確認する]
    #   処理: [
    #     1: frontに信頼度の低い実画像と高い推定画像を用意する
    #     2: frontがuse_realに入り、補完対象に入らないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_estimated_does_not_replace_real(self) -> None:
        views = [
            ViewRecord("front", True, 0.2, 0.4),
            ViewRecord("front", False, 0.99, 0.4),
        ]
        plan = plan_view_completion(views, ("front",))
        self.assertEqual(plan.use_real, ("front",))
        self.assertEqual(plan.complete_targets, ())

    # {
    #   責務: [test_best_real_by_confidence_tie_keeps_first: 同じ視点の実画像は信頼度最大を選び、同点は先頭を残すことを確認する]
    #   処理: [
    #     1: frontに信頼度の異なる実画像を2件用意する
    #     2: 同点の2件では先に現れた記述が残ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_best_real_by_confidence_tie_keeps_first(self) -> None:
        views = [
            ViewRecord("front", True, 0.5, 0.1),
            ViewRecord("front", True, 0.9, 0.2),
        ]
        self.assertEqual(plan_view_completion(views, ("front",)).use_real, ("front",))
        views_tie = [
            ViewRecord("front", True, 0.9, 0.1),
            ViewRecord("front", True, 0.9, 0.2),
        ]
        self.assertEqual(plan_view_completion(views_tie, ("front",)).use_real, ("front",))

    # {
    #   責務: [test_plan_order_follows_required_views: 計画の並びが必要視点の入力順になることを確認する]
    #   処理: [
    #     1: 入力の視点順と異なる必要視点順を指定する
    #     2: 結果が必要視点順になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_order_follows_required_views(self) -> None:
        views = [ViewRecord("side", True, 0.9, 0.3), ViewRecord("front", True, 0.9, 0.3)]
        plan = plan_view_completion(views, ("back", "front", "side"))
        self.assertEqual(plan.use_real, ("front", "side"))
        self.assertEqual(plan.complete_targets, ("back",))
        self.assertEqual(plan.reusable_estimated, ())

    # {
    #   責務: [test_plan_rejects_invalid_required_views: 必要視点名が空・重複・空列の場合に拒否することを確認する]
    #   処理: [
    #     1: 空の列を渡して拒否されることを確認する
    #     2: 重複した名前を渡して拒否されることを確認する
    #     3: 空文字を渡して拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_plan_rejects_invalid_required_views(self) -> None:
        with self.assertRaises(ValueError):
            plan_view_completion([], ())
        with self.assertRaises(ValueError):
            plan_view_completion([], ("front", "front"))
        with self.assertRaises(ValueError):
            plan_view_completion([], ("front", " "))

    # {
    #   責務: [test_view_record_rejects_invalid_values: 視点記述の不正な値を生成時に拒否することを確認する]
    #   処理: [
    #     1: 空の名前・bool型の信頼度・範囲外の信頼度・NaNのマスク面積比を渡す
    #     2: いずれも ValueError になることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_view_record_rejects_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            ViewRecord("", True, 0.5, 0.5)
        with self.assertRaises(ValueError):
            ViewRecord("front", True, True, 0.5)
        with self.assertRaises(ValueError):
            ViewRecord("front", True, 1.5, 0.5)
        with self.assertRaises(ValueError):
            ViewRecord("front", True, 0.5, float("nan"))
        with self.assertRaises(ValueError):
            ViewRecord("front", 1, 0.5, 0.5)  # type: ignore[arg-type]

    # {
    #   責務: [test_warnings_detect_duplicate_and_missing_names: 視点名の重複と必要視点の欠落を警告にすることを確認する]
    #   処理: [
    #     1: frontを2件・sideを欠いた入力を用意する
    #     2: 重複と欠落の警告が出ることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_warnings_detect_duplicate_and_missing_names(self) -> None:
        views = [
            ViewRecord("front", True, 0.9, 0.3),
            ViewRecord("front", True, 0.9, 0.3),
            ViewRecord("back", True, 0.9, 0.3),
        ]
        warnings = collect_view_warnings(views, REQUIRED)
        pairs = {(w.code, w.view_name) for w in warnings}
        self.assertIn((WARNING_DUPLICATE_NAME, "front"), pairs)
        self.assertIn((WARNING_MISSING_REQUIRED, "side"), pairs)
        self.assertNotIn((WARNING_MISSING_REQUIRED, "back"), pairs)

    # {
    #   責務: [test_warnings_detect_low_confidence: 信頼度が閾値未満の視点を低信頼として警告することを確認する]
    #   処理: [
    #     1: 信頼度0.3の視点と0.5の視点を用意する
    #     2: 閾値0.5では0.3だけが低信頼になり、0.5は含まれないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_warnings_detect_low_confidence(self) -> None:
        views = [
            ViewRecord("front", True, 0.3, 0.3),
            ViewRecord("side", True, 0.5, 0.3),
        ]
        warnings = collect_view_warnings(views, ("front", "side"), min_confidence=0.5)
        low = [w.view_name for w in warnings if w.code == WARNING_LOW_CONFIDENCE]
        self.assertEqual(low, ["front"])

    # {
    #   責務: [test_warnings_detect_estimated_majority: 推定画像の割合が上限を超えた時だけ全体警告を出すことを確認する]
    #   処理: [
    #     1: 推定2件と実画像1件の入力（推定割合0.67）で上限0.5を超えることを確認する
    #     2: 推定1件と実画像1件（割合0.5）では警告が出ないことを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_warnings_detect_estimated_majority(self) -> None:
        majority = [
            ViewRecord("front", True, 0.9, 0.3),
            ViewRecord("side", False, 0.9, 0.3),
            ViewRecord("back", False, 0.9, 0.3),
        ]
        codes = [w.code for w in collect_view_warnings(majority, ("front", "side", "back"))]
        self.assertIn(WARNING_ESTIMATED_MAJORITY, codes)

        equal = [ViewRecord("front", True, 0.9, 0.3), ViewRecord("side", False, 0.9, 0.3)]
        codes_equal = [w.code for w in collect_view_warnings(equal, ("front", "side"))]
        self.assertNotIn(WARNING_ESTIMATED_MAJORITY, codes_equal)

    # {
    #   責務: [test_no_warnings_for_consistent_input: 矛盾の無い入力では警告が空になることを確認する]
    #   処理: [
    #     1: 必要視点が揃い、信頼度が高く、実画像中心の入力を用意する
    #     2: 警告一覧が空であることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_warnings_for_consistent_input(self) -> None:
        views = [
            ViewRecord("front", True, 0.9, 0.3),
            ViewRecord("side", True, 0.9, 0.3),
            ViewRecord("back", True, 0.9, 0.3),
        ]
        self.assertEqual(collect_view_warnings(views, REQUIRED), ())

    # {
    #   責務: [test_warnings_reject_invalid_thresholds: 不正な閾値と必要視点名を拒否することを確認する]
    #   処理: [
    #     1: 範囲外の最低信頼度を渡して拒否されることを確認する
    #     2: 空の必要視点名を渡して拒否されることを確認する
    #   ]
    #   引数: []
    #   戻り値: []
    # }
    def test_warnings_reject_invalid_thresholds(self) -> None:
        with self.assertRaises(ValueError):
            collect_view_warnings([], REQUIRED, min_confidence=2.0)
        with self.assertRaises(ValueError):
            collect_view_warnings([], ())


if __name__ == "__main__":
    unittest.main()
