"""差し替え工程計画の純粋関数 build_replacement_plan を検証するテスト。"""

import unittest

from comfyui_support_tools.shared.replacement_plan import (
    DEFAULT_CONSISTENCY_THRESHOLD,
    STATUS_ACCEPTED,
    STATUS_NEEDS_RETRY,
    STATUS_NEEDS_TARGET,
    STATUS_PLANNED,
    STEP_DETECT,
    STEP_MASK,
    STEP_REPLACE,
    STEP_VERIFY,
    ReplacementPlan,
    build_replacement_plan,
)


# {
#   責務: [BuildReplacementPlanTest: build_replacement_plan の工程順・状態・入力検証を確認するテストケース群]
#   処理: [各テストメソッドが1つの入力条件について計画の内容を比較する]
#   フィールド: []
# }
class BuildReplacementPlanTest(unittest.TestCase):
    # {
    #   責務: [test_no_target_returns_detect_only: 対象が無い時は検出だけの計画になることを確認する]
    #   処理: [has_target=False で needs_target と detect のみを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_no_target_returns_detect_only(self):
        plan = build_replacement_plan(has_target=False, has_mask=False)
        self.assertEqual(plan, ReplacementPlan(STATUS_NEEDS_TARGET, (STEP_DETECT,)))

    # {
    #   責務: [test_target_without_mask_adds_mask_step: マスク無しなら mask 工程が検出後に入ることを確認する]
    #   処理: [has_target=True, has_mask=False で全工程の順序を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_target_without_mask_adds_mask_step(self):
        plan = build_replacement_plan(has_target=True, has_mask=False)
        self.assertEqual(plan.steps, (STEP_DETECT, STEP_MASK, STEP_REPLACE, STEP_VERIFY))
        self.assertEqual(plan.status, STATUS_PLANNED)

    # {
    #   責務: [test_target_with_mask_skips_mask_step: マスクが既にあれば mask 工程を省くことを確認する]
    #   処理: [has_target=True, has_mask=True で mask が含まれないことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_target_with_mask_skips_mask_step(self):
        plan = build_replacement_plan(has_target=True, has_mask=True)
        self.assertEqual(plan.steps, (STEP_DETECT, STEP_REPLACE, STEP_VERIFY))
        self.assertEqual(plan.status, STATUS_PLANNED)

    # {
    #   責務: [test_score_at_or_above_threshold_is_accepted: 閾値以上の整合スコアが合格になることを確認する]
    #   処理: [閾値ちょうどと閾値より高い値の両方で accepted を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_score_at_or_above_threshold_is_accepted(self):
        for score in (DEFAULT_CONSISTENCY_THRESHOLD, 0.95, 1.0):
            with self.subTest(score=score):
                plan = build_replacement_plan(True, True, consistency_score=score)
                self.assertEqual(plan.status, STATUS_ACCEPTED)

    # {
    #   責務: [test_score_below_threshold_needs_retry: 閾値未満の整合スコアが再試行になることを確認する]
    #   処理: [閾値より低い値と0.0で needs_retry を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_score_below_threshold_needs_retry(self):
        for score in (0.0, 0.69):
            with self.subTest(score=score):
                plan = build_replacement_plan(True, False, consistency_score=score)
                self.assertEqual(plan.status, STATUS_NEEDS_RETRY)
                self.assertEqual(plan.steps, (STEP_DETECT, STEP_MASK, STEP_REPLACE, STEP_VERIFY))

    # {
    #   責務: [test_custom_threshold_is_used: 指定閾値で合否が切り替わることを確認する]
    #   処理: [threshold=0.5 で0.5が合格、0.4が再試行になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_custom_threshold_is_used(self):
        self.assertEqual(
            build_replacement_plan(True, True, 0.5, threshold=0.5).status,
            STATUS_ACCEPTED,
        )
        self.assertEqual(
            build_replacement_plan(True, True, 0.4, threshold=0.5).status,
            STATUS_NEEDS_RETRY,
        )

    # {
    #   責務: [test_integer_score_is_accepted: 整数の整合スコアも数値として扱うことを確認する]
    #   処理: [score=1 で accepted になることを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_integer_score_is_accepted(self):
        plan = build_replacement_plan(True, True, consistency_score=1)
        self.assertEqual(plan.status, STATUS_ACCEPTED)

    # {
    #   責務: [test_same_input_gives_same_plan: 同じ入力から同じ計画が得られることを確認する]
    #   処理: [同一引数で2回呼び、結果が等しいことを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_same_input_gives_same_plan(self):
        first = build_replacement_plan(True, False, 0.3)
        second = build_replacement_plan(True, False, 0.3)
        self.assertEqual(first, second)

    # {
    #   責務: [test_invalid_flags_raise_type_error: 真偽入力に bool 以外を渡すと拒否されることを確認する]
    #   処理: [has_target と has_mask に整数や文字列を渡して TypeError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_flags_raise_type_error(self):
        with self.assertRaises(TypeError):
            build_replacement_plan(has_target=1, has_mask=False)
        with self.assertRaises(TypeError):
            build_replacement_plan(has_target=True, has_mask="yes")

    # {
    #   責務: [test_invalid_score_raises_value_error: 不正な整合スコアが拒否されることを確認する]
    #   処理: [範囲外、NaN、無限大、bool、文字列で ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_score_raises_value_error(self):
        for score in (-0.1, 1.1, float("nan"), float("inf"), True, "0.9"):
            with self.subTest(score=score):
                with self.assertRaises(ValueError):
                    build_replacement_plan(True, True, consistency_score=score)

    # {
    #   責務: [test_invalid_threshold_raises_value_error: 不正な閾値が拒否されることを確認する]
    #   処理: [範囲外の閾値で ValueError を確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_invalid_threshold_raises_value_error(self):
        with self.assertRaises(ValueError):
            build_replacement_plan(True, True, 0.5, threshold=1.5)


if __name__ == "__main__":
    unittest.main()
