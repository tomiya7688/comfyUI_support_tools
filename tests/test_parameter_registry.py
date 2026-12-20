"""パラメータ登録簿とバックエンド結び付けの検証テスト。"""

import unittest

from src.comfyui_support_tools.shared.parameter_registry import (
    BackendBinding,
    ParameterRegistry,
)
from src.comfyui_support_tools.shared.parameter_spec import (
    CandidateSpec,
    ChoiceSpec,
    FixedSpec,
    IntegerRangeSpec,
    NumericRangeSpec,
)


# {
#   責務: [_sample_registry: 検証に使う共通の登録簿を作る]
#   処理: [1: cfg・steps・sampler・vendor.modeの仕様を順に登録した登録簿を返す]
#   引数: []
#   戻り値: [ParameterRegistry: 4件の仕様を持つ登録簿]
# }
def _sample_registry() -> ParameterRegistry:
    registry = ParameterRegistry()
    registry = registry.register(
        NumericRangeSpec(name="cfg", minimum=1.0, maximum=30.0, default=7.0)
    )
    registry = registry.register(IntegerRangeSpec(name="steps", minimum=1, maximum=100, default=20))
    registry = registry.register(
        ChoiceSpec(name="sampler", choices=("euler", "dpm"), default="euler")
    )
    registry = registry.register(CandidateSpec(name="vendor.mode", candidates=("fast", "quality")))
    return registry


# {
#   責務: [ParameterRegistryTests: 登録簿の不変性・重複・解決・結び付けの規則を検証する]
#   フィールド: []
#   処理: [各規則について期待どおりの結果または例外になることを確認する]
# }
class ParameterRegistryTests(unittest.TestCase):
    # {
    #   責務: [test_register_returns_new_registry_and_keeps_original: registerが新しい登録簿を返し元を変えないことを検証する]
    #   処理: [1: 空の登録簿に仕様を登録する / 2: 元が空のままで新しい方に仕様があることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_register_returns_new_registry_and_keeps_original(self) -> None:
        original = ParameterRegistry()
        spec = FixedSpec(name="seed", value=1)
        updated = original.register(spec)
        self.assertIsNot(updated, original)
        self.assertEqual(original.names(), ())
        self.assertEqual(updated.names(), ("seed",))

    # {
    #   責務: [test_duplicate_name_raises: 同名の仕様の再登録がValueErrorになることを検証する]
    #   処理: [1: 同名の仕様を2回登録する / 2: 2回目でValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_duplicate_name_raises(self) -> None:
        registry = ParameterRegistry().register(FixedSpec(name="seed", value=1))
        with self.assertRaises(ValueError):
            registry.register(FixedSpec(name="seed", value=2))

    # {
    #   責務: [test_resolve_all_source_default_and_configuration: 由来がdefaultとconfigurationで分かれることを検証する]
    #   処理: [
    #     1: 設定が空の場合の解決結果を作る
    #     2: cfgだけ設定した場合の解決結果を作る
    #     3: 由来・種類・値を確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_resolve_all_source_default_and_configuration(self) -> None:
        registry = _sample_registry()
        # 候補仕様は既定値を持たないため、vendor.modeは常に設定で与える
        defaulted = registry.resolve_all({"vendor.mode": "fast"})
        self.assertEqual(defaulted.get("cfg").source, "default")
        self.assertEqual(defaulted.get("cfg").value, 7.0)
        self.assertEqual(defaulted.get("cfg").kind, "number")
        self.assertEqual(defaulted.get("steps").kind, "integer")
        self.assertEqual(defaulted.get("sampler").kind, "choice")

        configured = registry.resolve_all({"cfg": 12.5, "vendor.mode": "fast"})
        self.assertEqual(configured.get("cfg").source, "configuration")
        self.assertEqual(configured.get("cfg").value, 12.5)
        self.assertEqual(configured.get("steps").source, "default")

    # {
    #   責務: [test_resolve_all_out_of_range_configuration_uses_default: 範囲外の設定値が既定値へ退避したときの由来がdefaultになることを検証する]
    #   処理: [
    #     1: 範囲[1,30]・既定値7のcfgに範囲外の99を設定して解決する
    #     2: 値が既定値7になり由来がdefaultになることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_resolve_all_out_of_range_configuration_uses_default(self) -> None:
        registry = ParameterRegistry().register(
            NumericRangeSpec(name="cfg", minimum=1, maximum=30, default=7)
        )
        resolved = registry.resolve_all({"cfg": 99})
        self.assertEqual(resolved.get("cfg").value, 7)
        self.assertEqual(resolved.get("cfg").source, "default")

    # {
    #   責務: [test_binding_selects_subset: バインディングが使用名だけの部分登録簿を作ることを検証する]
    #   処理: [1: steps・samplerだけを使うバインディングで結び付ける / 2: 部分登録簿の名前が一致することを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_binding_selects_subset(self) -> None:
        binding = BackendBinding(
            backend_id="local",
            namespace="vendor",
            capabilities=frozenset({"sampling"}),
            parameter_names=("steps", "sampler"),
            core_names=frozenset({"steps", "sampler"}),
        )
        subset = binding.bind(_sample_registry())
        self.assertEqual(subset.names(), ("sampler", "steps"))

    # {
    #   責務: [test_missing_name_in_binding_raises: 登録に無い名前を結び付けるとValueErrorになることを検証する]
    #   処理: [1: 登録に無いseedを使うバインディングで結び付ける / 2: ValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_missing_name_in_binding_raises(self) -> None:
        binding = BackendBinding(
            backend_id="local",
            namespace="vendor",
            capabilities=frozenset(),
            parameter_names=("seed",),
            core_names=frozenset({"seed"}),
        )
        with self.assertRaises(ValueError):
            binding.bind(_sample_registry())

    # {
    #   責務: [test_vendor_namespaced_parameter_accepted: 名前空間つきの固有パラメータが受け入れられることを検証する]
    #   処理: [1: vendor.で始まる名前だけを使うバインディングで結び付ける / 2: 部分登録簿に含まれることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_vendor_namespaced_parameter_accepted(self) -> None:
        binding = BackendBinding(
            backend_id="vendor-backend",
            namespace="vendor",
            capabilities=frozenset({"mode"}),
            parameter_names=("vendor.mode",),
        )
        subset = binding.bind(_sample_registry())
        self.assertEqual(subset.names(), ("vendor.mode",))

    # {
    #   責務: [test_unnamespaced_non_core_name_raises: 名前空間が無い非core名がValueErrorになることを検証する]
    #   処理: [1: 接頭辞もcoreも無いcfgを使うバインディングで結び付ける / 2: ValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_unnamespaced_non_core_name_raises(self) -> None:
        binding = BackendBinding(
            backend_id="vendor-backend",
            namespace="vendor",
            capabilities=frozenset(),
            parameter_names=("cfg",),
        )
        with self.assertRaises(ValueError):
            binding.bind(_sample_registry())


if __name__ == "__main__":
    unittest.main()
