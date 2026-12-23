"""パラメータの解決順と確定値の検証のテスト。"""

import unittest

from src.comfyui_support_tools.shared.parameter_registry import ParameterRegistry
from src.comfyui_support_tools.shared.parameter_spec import (
    CandidateSpec,
    ChoiceSpec,
    FixedSpec,
    IntegerRangeSpec,
    NumericRangeSpec,
)
from src.comfyui_support_tools.shared.parameter_verification import (
    resolution_order,
    resolve_verified,
    verify_resolved_set,
)
from src.comfyui_support_tools.shared.resolved_parameter_set import (
    ParameterValue,
    ResolvedParameterSet,
)


# {
#   責務: [_sample_registry: 固定・範囲・候補・選択肢を含む検証用の登録簿を作る]
#   処理: [1: 種類の異なる仕様を登録順に並べた登録簿を返す]
#   引数: []
#   戻り値: [ParameterRegistry: 5件の仕様を持つ登録簿]
# }
def _sample_registry() -> ParameterRegistry:
    registry = ParameterRegistry()
    registry = registry.register(
        NumericRangeSpec(name="cfg", minimum=1.0, maximum=20.0, default=7.0)
    )
    registry = registry.register(IntegerRangeSpec(name="steps", minimum=1, maximum=100, default=20))
    registry = registry.register(
        ChoiceSpec(name="sampler", choices=("euler", "dpm"), default="euler")
    )
    registry = registry.register(
        CandidateSpec(name="resolution", candidates=((512, 512), (768, 768)))
    )
    registry = registry.register(FixedSpec(name="vendor.mode", value="fast"))
    return registry


# {
#   責務: [_set: 名前と確定値の組から確定値の組を作る]
#   処理: [1: 名前と ParameterValue の組を ResolvedParameterSet にまとめる]
#   引数: [items: 名前と ParameterValue の列]
#   戻り値: [ResolvedParameterSet: 作成した確定値の組]
# }
def _set(items: list[tuple[str, ParameterValue]]) -> ResolvedParameterSet:
    return ResolvedParameterSet(items=tuple(items))


# {
#   責務: [ResolutionOrderTest: 解決順が登録順と一致することを検証する]
#   フィールド: []
#   処理: [1: 登録簿の解決順が登録順と一致するかを確かめる]
# }
class ResolutionOrderTest(unittest.TestCase):
    # {
    #   責務: [test_order_is_registration_order: 解決順が登録順のままであることを確かめる]
    #   処理: [1: 登録簿の解決順が登録した順と一致するか比べる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_order_is_registration_order(self) -> None:
        registry = _sample_registry()
        self.assertEqual(
            resolution_order(registry),
            ("cfg", "steps", "sampler", "resolution", "vendor.mode"),
        )

    # {
    #   責務: [test_output_does_not_depend_on_order: 登録順を変えても確定値の組が同じになることを確かめる]
    #   処理: [1: 通常順と逆順の登録簿で同じ設定を解決し、to_dictが一致するか比べる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_output_does_not_depend_on_order(self) -> None:
        registry = _sample_registry()
        reversed_registry = ParameterRegistry(specs=tuple(reversed(registry.specs)))
        configuration = {"cfg": 5.5, "steps": 30, "sampler": "dpm", "resolution": (512, 512)}
        self.assertEqual(
            registry.resolve_all(configuration).to_dict(),
            reversed_registry.resolve_all(configuration).to_dict(),
        )


# {
#   責務: [ResolveVerifiedTest: 検証付きの解決が正しい設定と不正な設定を扱うことを検証する]
#   フィールド: []
#   処理: [1: 正しい設定の解決と不正な設定の拒否を確かめる]
# }
class ResolveVerifiedTest(unittest.TestCase):
    # {
    #   責務: [test_valid_configuration_is_resolved_and_verified: 正しい設定が解決され、既存の resolve_all と同じ値になることを確かめる]
    #   処理: [1: 設定を resolve_verified で解決する / 2: resolve_all の結果と to_dict が一致するか比べる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_valid_configuration_is_resolved_and_verified(self) -> None:
        registry = _sample_registry()
        configuration = {"cfg": 5.5, "steps": 30, "sampler": "dpm", "resolution": (768, 768)}
        verified = resolve_verified(registry, configuration)
        self.assertEqual(verified.to_dict(), registry.resolve_all(configuration).to_dict())
        self.assertEqual(verified.get("cfg").source, "configuration")
        self.assertEqual(verified.get("steps").source, "configuration")
        self.assertEqual(verified.get("resolution").source, "configuration")

    # {
    #   責務: [test_tuple_candidate_passes: タプルの候補を持つ仕様の解決結果が検証を通ることを確かめる]
    #   処理: [1: タプル候補の仕様で解決し、確定値が検証を通ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_tuple_candidate_passes_after_normalization(self) -> None:
        registry = ParameterRegistry(
            specs=(CandidateSpec(name="resolution", candidates=((512, 512), (768, 768))),)
        )
        resolved = resolve_verified(registry, {"resolution": (768, 768)})
        self.assertEqual(resolved.get("resolution").value, (768, 768))

    # {
    #   責務: [test_list_candidate_passes_after_normalization: リスト候補の確定値が正規化後も検証を通ることを確かめる]
    #   処理: [1: リスト候補の仕様を resolve_verified で解決し、resolve_all と同じ確定値になり検証を通ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_list_candidate_passes_after_normalization(self) -> None:
        registry = ParameterRegistry(specs=(CandidateSpec("x", ([1], [2])),))
        resolved = resolve_verified(registry, {"x": [1]})
        self.assertEqual(resolved.to_dict(), registry.resolve_all({"x": [1]}).to_dict())
        self.assertEqual(resolved.get("x").value, (1,))

    # {
    #   責務: [test_list_fixed_value_passes_after_normalization: リスト型の固定値が正規化後も検証を通ることを確かめる]
    #   処理: [1: リスト型の固定値の仕様を resolve_verified で解決し、確定値が検証を通ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_list_fixed_value_passes_after_normalization(self) -> None:
        registry = ParameterRegistry(specs=(FixedSpec("x", [1, 2]),))
        resolved = resolve_verified(registry, {})
        self.assertEqual(resolved.get("x").value, (1, 2))


# {
#   責務: [VerifyResolvedSetTest: 確定値の組の検証（欠落・型・範囲・由来）を検証する]
#   フィールド: []
#   処理: [1: 欠落、種類の不一致、範囲外、未知の由来が拒否されるかを確かめる]
# }
class VerifyResolvedSetTest(unittest.TestCase):
    # {
    #   責務: [test_missing_name_is_rejected: 登録されている名前の確定値が欠けている場合に拒否されることを確かめる]
    #   処理: [1: cfg だけを持つ組を検証し、不足のValueErrorになるか確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_missing_name_is_rejected(self) -> None:
        registry = ParameterRegistry(specs=(FixedSpec(name="a", value=1),))
        with self.assertRaisesRegex(ValueError, "不足"):
            verify_resolved_set(registry, _set([]))

    # {
    #   責務: [test_extra_name_is_rejected: 登録されていない名前の確定値がある場合に拒否されることを確かめる]
    #   処理: [1: 余分な名前を含む組を検証し、余分のValueErrorになるか確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_extra_name_is_rejected(self) -> None:
        registry = ParameterRegistry(specs=(FixedSpec(name="a", value=1),))
        resolved = _set(
            [
                ("a", ParameterValue(value=1, kind="integer", source="default")),
                ("b", ParameterValue(value=2, kind="integer", source="default")),
            ]
        )
        with self.assertRaisesRegex(ValueError, "登録されていない"):
            verify_resolved_set(registry, resolved)

    # {
    #   責務: [test_kind_mismatch_is_rejected: 仕様から決まる種類と違う確定値を拒否することを確かめる]
    #   処理: [1: 整数範囲の仕様に number 種類の値を入れ、種類の不一致で拒否されるか確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_kind_mismatch_is_rejected(self) -> None:
        registry = ParameterRegistry(
            specs=(IntegerRangeSpec(name="steps", minimum=1, maximum=10, default=5),)
        )
        resolved = _set([("steps", ParameterValue(value=5, kind="number", source="default"))])
        with self.assertRaisesRegex(ValueError, "種類"):
            verify_resolved_set(registry, resolved)

    # {
    #   責務: [test_out_of_range_value_is_rejected: 範囲外の確定値を拒否することを確かめる]
    #   処理: [1: 範囲外の整数を持つ組を検証し、確定値が無効のValueErrorになるか確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_out_of_range_value_is_rejected(self) -> None:
        registry = ParameterRegistry(
            specs=(IntegerRangeSpec(name="steps", minimum=1, maximum=10, default=5),)
        )
        resolved = _set(
            [("steps", ParameterValue(value=50, kind="integer", source="configuration"))]
        )
        with self.assertRaisesRegex(ValueError, "無効"):
            verify_resolved_set(registry, resolved)

    # {
    #   責務: [test_unknown_source_is_rejected: 許可されていない由来を拒否することを確かめる]
    #   処理: [1: 由来が unknown の値を検証し、由来の未対応で拒否されるか確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_unknown_source_is_rejected(self) -> None:
        registry = ParameterRegistry(
            specs=(ChoiceSpec(name="sampler", choices=("euler",), default="euler"),)
        )
        resolved = _set(
            [("sampler", ParameterValue(value="euler", kind="choice", source="unknown"))]
        )
        with self.assertRaisesRegex(ValueError, "由来"):
            verify_resolved_set(registry, resolved)

    # {
    #   責務: [test_custom_fixed_spec_is_verified: 新しい固定値の仕様を核心の検証を変えずに検証できることを確かめる]
    #   処理: [1: 真偽値の固定値を仕様に持つ組を検証し、種類 choice で通ることを確かめる / 2: 異なる値は拒否されることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証は assert で行う]
    # }
    def test_custom_fixed_spec_is_verified(self) -> None:
        registry = ParameterRegistry(specs=(FixedSpec(name="vendor.flag", value=True),))
        verify_resolved_set(
            registry,
            _set([("vendor.flag", ParameterValue(value=True, kind="choice", source="default"))]),
        )
        with self.assertRaisesRegex(ValueError, "無効"):
            verify_resolved_set(
                registry,
                _set(
                    [("vendor.flag", ParameterValue(value=False, kind="choice", source="default"))]
                ),
            )


if __name__ == "__main__":
    unittest.main()
