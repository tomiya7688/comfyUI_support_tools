"""登録簿とBackendBindingだけで新規パラメータを追加できることを検証する拡張性フィクスチャテスト。"""

import json
import unittest

from src.comfyui_support_tools.shared.parameter_registry import (
    BackendBinding,
    ParameterRegistry,
)
from src.comfyui_support_tools.shared.parameter_spec import (
    ChoiceSpec,
    IntegerRangeSpec,
    NumericRangeSpec,
)


# {
#   責務: [_extension_registry: 新規パラメータ3件とcfgを登録した自己完結型の登録簿を作る]
#   処理: [
#     1: cfgの数値範囲仕様を登録する
#     2: seedの整数範囲仕様を登録する
#     3: schedulerの選択肢仕様を登録する
#     4: vendor.foo_strengthの数値範囲仕様を登録する
#   ]
#   引数: []
#   戻り値: [ParameterRegistry: 4件の仕様を持つ登録簿]
# }
def _extension_registry() -> ParameterRegistry:
    registry = ParameterRegistry()
    registry = registry.register(
        NumericRangeSpec(name="cfg", minimum=1.0, maximum=30.0, default=7.0)
    )
    registry = registry.register(
        IntegerRangeSpec(name="seed", minimum=0, maximum=2**32 - 1, default=0)
    )
    registry = registry.register(
        ChoiceSpec(name="scheduler", choices=("normal", "karras"), default="normal")
    )
    registry = registry.register(
        NumericRangeSpec(name="vendor.foo_strength", minimum=0.0, maximum=1.0, default=0.5)
    )
    return registry


# {
#   責務: [_vendor_x_binding: vendor-xバックエンドの結び付け設定を作る]
#   処理: [1: vendor-xの名前空間・機能・使用名・core名を持つBackendBindingを返す]
#   引数: []
#   戻り値: [BackendBinding: vendor-x向けの結び付け設定]
# }
def _vendor_x_binding() -> BackendBinding:
    return BackendBinding(
        backend_id="vendor-x",
        namespace="vendor",
        capabilities=frozenset({"foo"}),
        parameter_names=("cfg", "vendor.foo_strength"),
        core_names=frozenset({"cfg"}),
    )


# {
#   責務: [ParameterExtensionFixtureTests: 新規パラメータが登録とBackendBindingだけで扱えることを検証する]
#   フィールド: []
#   処理: [1: 解決結果の値・種類・由来を確認する / 2: バインディングの絞り込みを確認する / 3: 決定性とJSON化を確認する]
# }
class ParameterExtensionFixtureTests(unittest.TestCase):
    # {
    #   責務: [test_resolve_all_yields_values_and_sources: 新規パラメータの値と由来が正しく解決されることを確認する]
    #   処理: [1: seedとschedulerを設定し他は既定値に任せて解決する / 2: 値・種類・由来を照合する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_resolve_all_yields_values_and_sources(self) -> None:
        registry = _extension_registry()
        resolved = registry.resolve_all({"seed": 42, "scheduler": "karras"})

        self.assertEqual(resolved.get("seed").value, 42)
        self.assertEqual(resolved.get("seed").kind, "integer")
        self.assertEqual(resolved.get("seed").source, "configuration")

        self.assertEqual(resolved.get("scheduler").value, "karras")
        self.assertEqual(resolved.get("scheduler").kind, "choice")
        self.assertEqual(resolved.get("scheduler").source, "configuration")

        self.assertEqual(resolved.get("vendor.foo_strength").value, 0.5)
        self.assertEqual(resolved.get("vendor.foo_strength").kind, "number")
        self.assertEqual(resolved.get("vendor.foo_strength").source, "default")

        self.assertEqual(resolved.get("cfg").value, 7.0)
        self.assertEqual(resolved.get("cfg").source, "default")

    # {
    #   責務: [test_binding_keeps_only_named_parameters: バインディングが使用名の仕様だけを残すことを確認する]
    #   処理: [1: vendor-xの結び付けで部分登録簿を作る / 2: 残った名前が使用名と一致するか確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_binding_keeps_only_named_parameters(self) -> None:
        bound = _vendor_x_binding().bind(_extension_registry())

        self.assertEqual(bound.names(), ("cfg", "vendor.foo_strength"))
        self.assertNotIn("seed", bound.names())
        self.assertNotIn("scheduler", bound.names())

    # {
    #   責務: [test_binding_rejects_unknown_name: 登録に無い名前の結び付けを拒否することを確認する]
    #   処理: [1: 登録されていない名前を含む結び付けを作る / 2: bindがValueErrorを送出することを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_binding_rejects_unknown_name(self) -> None:
        binding = BackendBinding(
            backend_id="vendor-x",
            namespace="vendor",
            capabilities=frozenset({"foo"}),
            parameter_names=("cfg", "vendor.unknown"),
            core_names=frozenset({"cfg"}),
        )

        with self.assertRaises(ValueError):
            binding.bind(_extension_registry())

    # {
    #   責務: [test_resolve_is_deterministic_and_json_safe: 同じ入力の解決結果が等しくJSON化できることを確認する]
    #   処理: [1: 同じ設定で2回解決して等しいか確認する / 2: to_dictをJSON化できるか確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_resolve_is_deterministic_and_json_safe(self) -> None:
        registry = _extension_registry()
        configuration = {"seed": 42, "scheduler": "karras", "vendor.foo_strength": 0.25}

        first = registry.resolve_all(configuration)
        second = registry.resolve_all(configuration)

        self.assertEqual(first, second)
        dumped = json.dumps(first.to_dict(), sort_keys=True)
        self.assertIn('"scheduler"', dumped)


if __name__ == "__main__":
    unittest.main()
