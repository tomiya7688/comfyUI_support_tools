import dataclasses
import unittest

from src.comfyui_support_tools.shared.parameter_spec import (
    CandidateSpec,
    ChoiceSpec,
    FixedSpec,
    IntegerRangeSpec,
    NumericRangeSpec,
)


# {
#   責務: [ParameterSpecTests: 共有パラメータ仕様の解決と検証をunittestで確認する]
#   フィールド: [なし]
#   処理: [1: 各仕様の既定値・範囲外拒否・不変性を個別のテストで検証する]
# }
class ParameterSpecTests(unittest.TestCase):
    # {
    #   責務: [test_fixed_spec_returns_value_regardless_of_configuration: fixed spec returns value regardless of configuration を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_fixed_spec_returns_value_regardless_of_configuration(self):
        spec = FixedSpec(name="sampler", value="Euler a")
        self.assertEqual(spec.resolve({"sampler": "other"}), "Euler a")
        self.assertEqual(spec.resolve({}), "Euler a")

    # {
    #   責務: [test_numeric_range_uses_default_when_missing: numeric range uses default when missing を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_numeric_range_uses_default_when_missing(self):
        spec = NumericRangeSpec(name="cfg", minimum=4.0, maximum=9.0, default=7.0)
        self.assertEqual(spec.resolve({}), 7.0)

    # {
    #   責務: [test_numeric_range_uses_configured_value_inside_bounds: numeric range uses configured value inside bounds を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_numeric_range_uses_configured_value_inside_bounds(self):
        spec = NumericRangeSpec(name="cfg", minimum=4.0, maximum=9.0, default=7.0)
        self.assertEqual(spec.resolve({"cfg": 5.5}), 5.5)

    # {
    #   責務: [test_numeric_range_falls_back_to_default_when_configured_out_of_bounds: numeric range falls back to default when configured out of bounds を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_numeric_range_falls_back_to_default_when_configured_out_of_bounds(self):
        spec = NumericRangeSpec(name="cfg", minimum=4.0, maximum=9.0, default=7.0)
        self.assertEqual(spec.resolve({"cfg": 10.0}), 7.0)

    # {
    #   責務: [test_numeric_range_validate_value_raises_out_of_bounds: numeric range validate value raises out of bounds を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_numeric_range_validate_value_raises_out_of_bounds(self):
        spec = NumericRangeSpec(name="cfg", minimum=4.0, maximum=9.0, default=7.0)
        with self.assertRaises(ValueError):
            spec.validate_value(3.9)
        spec.validate_value(9.0)

    # {
    #   責務: [test_numeric_range_rejects_minimum_greater_than_maximum: numeric range rejects minimum greater than maximum を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_numeric_range_rejects_minimum_greater_than_maximum(self):
        with self.assertRaises(ValueError):
            NumericRangeSpec(name="cfg", minimum=9.0, maximum=4.0, default=7.0)

    # {
    #   責務: [test_numeric_range_rejects_default_out_of_bounds: numeric range rejects default out of bounds を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_numeric_range_rejects_default_out_of_bounds(self):
        with self.assertRaises(ValueError):
            NumericRangeSpec(name="cfg", minimum=4.0, maximum=9.0, default=10.0)

    # {
    #   責務: [test_integer_range_rejects_float_and_bool: integer range rejects float and bool を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_integer_range_rejects_float_and_bool(self):
        spec = IntegerRangeSpec(name="steps", minimum=10, maximum=20, default=15)
        with self.assertRaises(ValueError):
            spec.validate_value(12.0)
        with self.assertRaises(ValueError):
            spec.validate_value(True)
        self.assertEqual(spec.resolve({"steps": 12.0}), 15)
        self.assertEqual(spec.resolve({"steps": True}), 15)
        self.assertEqual(spec.resolve({"steps": 12}), 12)

    # {
    #   責務: [test_integer_range_rejects_non_integer_default: integer range rejects non integer default を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_integer_range_rejects_non_integer_default(self):
        with self.assertRaises(ValueError):
            IntegerRangeSpec(name="steps", minimum=10, maximum=20, default=15.0)

    # {
    #   責務: [test_candidate_returns_configured_candidate: candidate returns configured candidate を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_candidate_returns_configured_candidate(self):
        spec = CandidateSpec(name="resolution", candidates=(512, 768, 1024))
        self.assertEqual(spec.resolve({"resolution": 768}), 768)

    # {
    #   責務: [test_candidate_raises_when_value_not_in_candidates: candidate raises when value not in candidates を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_candidate_raises_when_value_not_in_candidates(self):
        spec = CandidateSpec(name="resolution", candidates=(512, 768, 1024))
        with self.assertRaises(ValueError):
            spec.resolve({"resolution": 640})
        with self.assertRaises(ValueError):
            spec.resolve({})

    # {
    #   責務: [test_candidate_rejects_bool_matching_int_candidate: candidate rejects bool matching int candidate を確認する]
    #   処理: [1: 整数候補の仕様を構築する / 2: boolのTrueを設定値として解決する / 3: 型不一致として ValueError になることを検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_candidate_rejects_bool_matching_int_candidate(self):
        spec = CandidateSpec("x", (1, 2))
        with self.assertRaises(ValueError):
            spec.resolve({"x": True})

    # {
    #   責務: [test_candidate_rejects_empty_candidates: candidate rejects empty candidates を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_candidate_rejects_empty_candidates(self):
        with self.assertRaises(ValueError):
            CandidateSpec(name="resolution", candidates=())

    # {
    #   責務: [test_candidate_rejects_duplicate_candidates: candidate rejects duplicate candidates を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_candidate_rejects_duplicate_candidates(self):
        with self.assertRaises(ValueError):
            CandidateSpec(name="resolution", candidates=(512, 512, 768))

    # {
    #   責務: [test_choice_uses_configured_string_in_choices: choice uses configured string in choices を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_choice_uses_configured_string_in_choices(self):
        spec = ChoiceSpec(name="mode", choices=("fast", "quality"), default="fast")
        self.assertEqual(spec.resolve({"mode": "quality"}), "quality")

    # {
    #   責務: [test_choice_falls_back_to_default_for_unknown_value: choice falls back to default for unknown value を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_choice_falls_back_to_default_for_unknown_value(self):
        spec = ChoiceSpec(name="mode", choices=("fast", "quality"), default="fast")
        self.assertEqual(spec.resolve({"mode": "slow"}), "fast")
        self.assertEqual(spec.resolve({}), "fast")

    # {
    #   責務: [test_choice_default_must_be_in_choices: choice default must be in choices を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_choice_default_must_be_in_choices(self):
        with self.assertRaises(ValueError):
            ChoiceSpec(name="mode", choices=("fast", "quality"), default="slow")

    # {
    #   責務: [test_candidate_accepts_unhashable_candidates: list等の hash 不可能な候補を構築でき、重複は ValueError になることを検証する]
    #   処理: [
    #     1: 異なるlist候補で構築できることを確認する
    #     2: 同じlist候補の重複で ValueError になることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_candidate_accepts_unhashable_candidates(self):
        spec = CandidateSpec("x", ([1], [2]))
        self.assertEqual(spec.candidates, ([1], [2]))
        with self.assertRaises(ValueError):
            CandidateSpec("x", ([1], [1]))

    # {
    #   責務: [test_specs_are_immutable: specs are immutable を確認する]
    #   処理: [1: テスト対象の仕様を構築する / 2: resolveまたはvalidate_valueを実行する / 3: 期待する結果を検証する]
    #   引数: [self: unittestのテストケース]
    #   戻り値: [None: 検証結果は assert で表す]
    # }
    def test_specs_are_immutable(self):
        spec = FixedSpec(name="sampler", value="Euler a")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            spec.value = "other"
        with self.assertRaises(dataclasses.FrozenInstanceError):
            spec.name = "other"


if __name__ == "__main__":
    unittest.main()
