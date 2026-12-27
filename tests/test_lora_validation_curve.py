"""Tests for the deterministic LoRA loss curve evaluator (best step, overfit, underfit)."""

import dataclasses
import unittest

from src.comfyui_support_tools.shared.lora_validation_curve import (
    REASON_INSUFFICIENT,
    REASON_OVERFIT,
    REASON_UNDERFIT,
    STATUS_INSUFFICIENT,
    STATUS_OK,
    CurveAssessment,
    evaluate_loss_curve,
    validate_loss_series,
)


# {
# 責務: [ _steps: テスト用に等間隔のステップ番号付きの損失系列を作る ]
# 処理: [ 1: 各損失値に100刻みのステップを付ける ]
# 引数: [ values: 損失値の列 ]
# 戻り値: [ list: (ステップ, 損失値) の列 ]
# }
def _steps(values: list[float]) -> list[tuple[int, float]]:
    return [(100 * (i + 1), value) for i, value in enumerate(values)]


# {
# 責務: [ 損失系列の検証（正規化・型・ステップ順）の単体テストをまとめる ]
# フィールド: [ なし ]
# }
class ValidateLossSeriesTest(unittest.TestCase):
    # {
    # 責務: [ 空系列の受理と値のfloat正規化を確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_accepts_empty_and_normalizes_to_float(self) -> None:
        self.assertEqual(validate_loss_series([], "train_losses"), ())
        self.assertEqual(validate_loss_series([(0, 1)], "train_losses"), ((0, 1.0),))

    # {
    # 責務: [ ステップが昇順でない系列の拒否を確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_rejects_non_increasing_steps(self) -> None:
        with self.assertRaises(ValueError):
            validate_loss_series([(100, 0.5), (100, 0.4)], "validation_losses")

    # {
    # 責務: [ 非有限値とbool値の拒否を確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_rejects_non_finite_and_bool_values(self) -> None:
        with self.assertRaises(ValueError):
            validate_loss_series([(0, float("nan"))], "train_losses")
        with self.assertRaises(ValueError):
            validate_loss_series([(0, True)], "train_losses")

    # {
    # 責務: [ bool型ステップと形式不正の拒否を確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_rejects_bool_step_and_wrong_shape(self) -> None:
        with self.assertRaises(ValueError):
            validate_loss_series([(True, 0.5)], "train_losses")
        with self.assertRaises(ValueError):
            validate_loss_series([(0, 0.5, 1)], "train_losses")


# {
# 責務: [ 損失曲線判定（最良・過学習・未学習・不変性）の単体テストをまとめる ]
# フィールド: [ なし ]
# }
class EvaluateLossCurveTest(unittest.TestCase):
    # {
    # 責務: [ 検証点が少ない場合に点数不足と判定されることを確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_short_validation_series_is_insufficient(self) -> None:
        result = evaluate_loss_curve(_steps([1.0, 0.9]), _steps([0.8, 0.7]))

        self.assertEqual(result.status, STATUS_INSUFFICIENT)
        self.assertIsNone(result.best_step)
        self.assertIsNone(result.best_loss)
        self.assertFalse(result.overfit_detected)
        self.assertFalse(result.underfit_suspected)
        self.assertEqual(result.reasons, (REASON_INSUFFICIENT,))

    # {
    # 責務: [ 検証系列が空の場合に点数不足と判定されることを確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_empty_validation_series_is_insufficient(self) -> None:
        result = evaluate_loss_curve(_steps([1.0, 0.5, 0.2]), [])

        self.assertEqual(result.status, STATUS_INSUFFICIENT)
        self.assertEqual(result.reasons, (REASON_INSUFFICIENT,))

    # {
    # 責務: [ 単調減少の系列で最良が末尾になり過学習と判定されないことを確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_monotonic_decrease_picks_last_step_without_overfit(self) -> None:
        train = _steps([1.0, 0.6, 0.3, 0.1])
        validation = _steps([0.9, 0.5, 0.3, 0.2])

        result = evaluate_loss_curve(train, validation)

        self.assertEqual(result.status, STATUS_OK)
        self.assertTrue(result.validation_monotonic_decreasing)
        self.assertEqual(result.best_step, 400)
        self.assertEqual(result.best_loss, 0.2)
        self.assertFalse(result.overfit_detected)
        self.assertIsNone(result.overfit_start_step)
        self.assertFalse(result.underfit_suspected)
        self.assertEqual(result.reasons, ())

    # {
    # 責務: [ 過学習の形で最良ステップと上昇の起点が報告されることを確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_overfit_shape_reports_start_step_and_best_step(self) -> None:
        # 検証損失は300で最小になり、その後3回連続で上昇する（過学習の形）
        train = _steps([1.0, 0.5, 0.2, 0.1, 0.05, 0.02])
        validation = _steps([0.9, 0.6, 0.4, 0.5, 0.6, 0.7])

        result = evaluate_loss_curve(train, validation)

        self.assertEqual(result.status, STATUS_OK)
        self.assertFalse(result.validation_monotonic_decreasing)
        self.assertEqual(result.best_step, 300)
        self.assertEqual(result.best_loss, 0.4)
        self.assertTrue(result.overfit_detected)
        self.assertEqual(result.overfit_start_step, 300)
        self.assertIn(REASON_OVERFIT, result.reasons)

    # {
    # 責務: [ 上昇回数が閾値未満なら過学習としないことを確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_rise_shorter_than_patience_is_not_overfit(self) -> None:
        validation = _steps([0.9, 0.6, 0.4, 0.5, 0.6])

        result = evaluate_loss_curve(_steps([1.0, 0.5, 0.2, 0.1, 0.05]), validation)

        self.assertFalse(result.overfit_detected)
        self.assertIsNone(result.overfit_start_step)
        self.assertNotIn(REASON_OVERFIT, result.reasons)

    # {
    # 責務: [ 学習損失の改善が小さい場合に未学習の疑いとなることを確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_flat_train_loss_is_underfit(self) -> None:
        train = _steps([1.0, 0.99, 0.985, 0.98])
        validation = _steps([1.0, 0.99, 0.98, 0.97])

        result = evaluate_loss_curve(train, validation)

        self.assertTrue(result.underfit_suspected)
        self.assertIn(REASON_UNDERFIT, result.reasons)

    # {
    # 責務: [ 検証損失が同値の場合に先のステップが最良になることを確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_best_tie_prefers_earlier_step(self) -> None:
        result = evaluate_loss_curve(_steps([1.0, 0.5, 0.2]), _steps([0.5, 0.3, 0.3]))

        self.assertEqual(result.best_step, 200)
        self.assertEqual(result.best_loss, 0.3)

    # {
    # 責務: [ 同じ入力で同じ結果になり、結果が不変であることを確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_result_is_deterministic_and_immutable(self) -> None:
        train = _steps([1.0, 0.5, 0.2])
        validation = _steps([0.9, 0.6, 0.4])

        first = evaluate_loss_curve(train, validation)
        second = evaluate_loss_curve(train, validation)

        self.assertEqual(first, second)
        self.assertIsInstance(first, CurveAssessment)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            first.best_step = 0  # type: ignore[misc]

    # {
    # 責務: [ 範囲外の閾値が拒否されることを確認する ]
    # 処理: [ 1: テスト用の入力を作る, 2: 対象の関数を呼ぶ, 3: 結果を検証する ]
    # 引数: [ self: テストケース ]
    # 戻り値: [ None ]
    # }
    def test_rejects_invalid_threshold(self) -> None:
        with self.assertRaises(ValueError):
            evaluate_loss_curve([], [], overfit_patience=0)
        with self.assertRaises(ValueError):
            evaluate_loss_curve([], [], min_validation_points=0)


if __name__ == "__main__":
    unittest.main()
