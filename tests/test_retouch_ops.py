"""Tests for pure retouch operation validation and normalization."""

import unittest

from src.comfyui_support_tools.shared.retouch_ops import (
    RETOUCH_AMOUNT_MAX,
    RETOUCH_AMOUNT_MIN,
    RETOUCH_KIND_BRIGHTNESS,
    RETOUCH_KIND_COLOR_SHIFT,
    RETOUCH_KIND_CONTRAST,
    RetouchOp,
    normalize_retouch_ops,
    validate_retouch_op,
)


# {
#   責務: [ValidateRetouchOpTest: validate_retouch_op の範囲検査を確認する]
#   処理: [境界値の受理、範囲外・非整数・未知の種類の拒否を検証する]
#   フィールド: []
# }
class ValidateRetouchOpTest(unittest.TestCase):
    # {
    #   責務: [test_accepts_boundary_values: 操作量の両端と0を受理することを確認する]
    #   処理: [最小値・0・最大値でvalidate_retouch_opを呼び、結果を比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_accepts_boundary_values(self) -> None:
        for amount in (RETOUCH_AMOUNT_MIN, 0, RETOUCH_AMOUNT_MAX):
            with self.subTest(amount=amount):
                op = validate_retouch_op(RETOUCH_KIND_BRIGHTNESS, amount)
                self.assertEqual(op, RetouchOp(kind=RETOUCH_KIND_BRIGHTNESS, amount=amount))

    # {
    #   責務: [test_rejects_out_of_range_amount: 範囲外の操作量を拒否することを確認する]
    #   処理: [最小値未満と最大値超えでValueErrorが出ることを検証する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_out_of_range_amount(self) -> None:
        for amount in (RETOUCH_AMOUNT_MIN - 1, RETOUCH_AMOUNT_MAX + 1):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    validate_retouch_op(RETOUCH_KIND_CONTRAST, amount)

    # {
    #   責務: [test_rejects_non_int_amount: 整数以外の操作量を拒否することを確認する]
    #   処理: [bool・小数・文字列・NoneでValueErrorが出ることを検証する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_int_amount(self) -> None:
        for amount in (True, 1.0, "10", None):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    validate_retouch_op(RETOUCH_KIND_COLOR_SHIFT, amount)

    # {
    #   責務: [test_rejects_unknown_kind: 未知の操作種類を拒否することを確認する]
    #   処理: [定義外の種類でvalidate_retouch_opを呼びValueErrorを確認する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_unknown_kind(self) -> None:
        with self.assertRaises(ValueError):
            validate_retouch_op("sharpen", 10)


# {
#   責務: [NormalizeRetouchOpsTest: normalize_retouch_ops の統合・除去・並び順を確認する]
#   処理: [同種の統合、0の除去、範囲丸め、決定性、不正入力の拒否を検証する]
#   フィールド: []
# }
class NormalizeRetouchOpsTest(unittest.TestCase):
    # {
    #   責務: [test_merges_same_kind_and_removes_zero: 同種の操作を合算し0の操作を除去することを確認する]
    #   処理: [同種の操作と0の操作を含む列を正規化し、期待する1操作だけが残ることを比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_merges_same_kind_and_removes_zero(self) -> None:
        ops = [
            RetouchOp(RETOUCH_KIND_CONTRAST, 20),
            RetouchOp(RETOUCH_KIND_BRIGHTNESS, 0),
            RetouchOp(RETOUCH_KIND_CONTRAST, -20),
            RetouchOp(RETOUCH_KIND_COLOR_SHIFT, 5),
            RetouchOp(RETOUCH_KIND_COLOR_SHIFT, 5),
        ]
        self.assertEqual(
            normalize_retouch_ops(ops),
            (RetouchOp(RETOUCH_KIND_COLOR_SHIFT, 10),),
        )

    # {
    #   責務: [test_output_order_is_fixed_regardless_of_input_order: 入力順によらず出力順が固定されることを確認する]
    #   処理: [同じ操作を逆順で渡し、両方とも種類の定義順になることを比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_output_order_is_fixed_regardless_of_input_order(self) -> None:
        ops_a = [
            RetouchOp(RETOUCH_KIND_COLOR_SHIFT, 3),
            RetouchOp(RETOUCH_KIND_CONTRAST, -4),
            RetouchOp(RETOUCH_KIND_BRIGHTNESS, 7),
        ]
        ops_b = list(reversed(ops_a))
        expected = (
            RetouchOp(RETOUCH_KIND_BRIGHTNESS, 7),
            RetouchOp(RETOUCH_KIND_CONTRAST, -4),
            RetouchOp(RETOUCH_KIND_COLOR_SHIFT, 3),
        )
        self.assertEqual(normalize_retouch_ops(ops_a), expected)
        self.assertEqual(normalize_retouch_ops(ops_b), expected)

    # {
    #   責務: [test_sum_is_clamped_to_range: 合算値が許容範囲へ丸められることを確認する]
    #   処理: [範囲を超える合計を持つ同種操作を正規化し、両端の値になることを比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_sum_is_clamped_to_range(self) -> None:
        ops = [
            RetouchOp(RETOUCH_KIND_BRIGHTNESS, 80),
            RetouchOp(RETOUCH_KIND_BRIGHTNESS, 80),
            RetouchOp(RETOUCH_KIND_CONTRAST, -90),
            RetouchOp(RETOUCH_KIND_CONTRAST, -90),
        ]
        self.assertEqual(
            normalize_retouch_ops(ops),
            (
                RetouchOp(RETOUCH_KIND_BRIGHTNESS, RETOUCH_AMOUNT_MAX),
                RetouchOp(RETOUCH_KIND_CONTRAST, RETOUCH_AMOUNT_MIN),
            ),
        )

    # {
    #   責務: [test_empty_and_all_zero_yield_empty_tuple: 空列と全0の列が空タプルになることを確認する]
    #   処理: [空の入力と0のみの入力を正規化し、空タプルになることを比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_empty_and_all_zero_yield_empty_tuple(self) -> None:
        self.assertEqual(normalize_retouch_ops([]), ())
        self.assertEqual(
            normalize_retouch_ops([RetouchOp(RETOUCH_KIND_BRIGHTNESS, 0)]),
            (),
        )

    # {
    #   責務: [test_is_deterministic_and_idempotent: 正規化が決定的で冪等であることを確認する]
    #   処理: [同じ入力を2回正規化し、正規化結果を再度正規化しても変わらないことを比較する]
    #   引数: []
    #   戻り値: []
    # }
    def test_is_deterministic_and_idempotent(self) -> None:
        ops = [RetouchOp(RETOUCH_KIND_CONTRAST, 15), RetouchOp(RETOUCH_KIND_BRIGHTNESS, -5)]
        first = normalize_retouch_ops(ops)
        self.assertEqual(normalize_retouch_ops(ops), first)
        self.assertEqual(normalize_retouch_ops(first), first)

    # {
    #   責務: [test_rejects_non_retouch_op_element: RetouchOp以外の要素を拒否することを確認する]
    #   処理: [タプルを要素として渡し、ValueErrorが出ることを検証する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_non_retouch_op_element(self) -> None:
        with self.assertRaises(ValueError):
            normalize_retouch_ops([("brightness", 10)])  # type: ignore[list-item]

    # {
    #   責務: [test_rejects_directly_built_invalid_op: 直接生成された不正な操作を拒否することを確認する]
    #   処理: [未知の種類と範囲外の操作量を持つRetouchOpを渡し、ValueErrorを検証する]
    #   引数: []
    #   戻り値: []
    # }
    def test_rejects_directly_built_invalid_op(self) -> None:
        with self.assertRaises(ValueError):
            normalize_retouch_ops([RetouchOp("sharpen", 10)])
        with self.assertRaises(ValueError):
            normalize_retouch_ops([RetouchOp(RETOUCH_KIND_BRIGHTNESS, 101)])


if __name__ == "__main__":
    unittest.main()
