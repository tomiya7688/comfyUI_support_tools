import random
import unittest

from src.comfyui_support_tools.shared.contracts.resolved_generation_parameters import (
    ResolvedGenerationParameters,
)
from scripts.backend.generation_parameter_resolver import GenerationParameterResolver
from scripts.backend.generation_parameter_specs import ParameterSpec, default_parameter_registry


# {
# 責務: [ GenerationParameterResolverTests: 生成パラメーターの解決で、固定値、範囲、候補、不正な入力の扱いを検証する ]
# フィールド: [ ]
# }
class GenerationParameterResolverTests(unittest.TestCase):
    # {
    # 責務: [ test_resolves_fixed_values_without_changing_legacy_defaults: 固定値が解決され、旧来の既定値が変わらないことを確認する ]
    # 処理: [ 1: 固定値の設定を用意する, 2: 解決を実行する, 3: 旧来の既定値が保たれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_resolves_fixed_values_without_changing_legacy_defaults(self):
        resolver = GenerationParameterResolver(random.Random(1))
        result = resolver.resolve(
            {
                "cfg": {"mode": "fixed", "value": 7},
                "steps": {"mode": "fixed", "value": 25},
                "resolution": {"mode": "fixed", "value": {"width": 960, "height": 1280}},
                "sampler": {"mode": "fixed", "value": " Euler a "},
            }
        )
        self.assertIsInstance(result, ResolvedGenerationParameters)
        self.assertEqual(
            result.to_dict(),
            {
                "cfg": 7.0,
                "steps": 25,
                "resolution": {"width": 960, "height": 1280},
                "sampler": "Euler a",
            },
        )

    # {
    # 責務: [ test_resolves_ranges_and_candidates_once_per_call: 範囲と候補が一回の呼び出しごとに一度だけ解決されることを確認する ]
    # 処理: [ 1: 範囲と候補の設定を用意する, 2: 解決を一回実行する, 3: 一回の呼び出しで解決されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_resolves_ranges_and_candidates_once_per_call(self):
        resolver = GenerationParameterResolver(random.Random(4))
        config = {
            "cfg": {"mode": "range", "min": 4.0, "max": 9.0},
            "steps": {"mode": "range", "min": 10, "max": 20},
            "resolution": {
                "mode": "candidate",
                "values": [
                    {"width": 512, "height": 768},
                    {"width": 768, "height": 1024},
                ],
            },
            "sampler": {"mode": "candidate", "values": ["Euler a", "DPM++ 2M Karras"]},
        }
        results = [resolver.resolve(config) for _ in range(12)]
        self.assertTrue(all(4.0 <= item.cfg <= 9.0 for item in results))
        self.assertTrue(all(10 <= item.steps <= 20 for item in results))
        self.assertEqual({item.width for item in results}, {512, 768})
        self.assertEqual({item.sampler for item in results}, {"Euler a", "DPM++ 2M Karras"})

    # {
    # 責務: [ test_rejects_invalid_ranges_and_empty_candidates: 不正な範囲と空の候補が拒否されることを確認する ]
    # 処理: [ 1: 不正な範囲と空の候補を指定する, 2: 解決を試す, 3: 拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_rejects_invalid_ranges_and_empty_candidates(self):
        resolver = GenerationParameterResolver(random.Random(2))
        with self.assertRaisesRegex(ValueError, "minimum exceeds maximum"):
            resolver.resolve(self._configuration(cfg={"mode": "range", "min": 9, "max": 4}))
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            resolver.resolve(self._configuration(sampler={"mode": "candidate", "values": []}))
        with self.assertRaisesRegex(ValueError, "between 0.0 and 50.0"):
            resolver.resolve(self._configuration(cfg={"mode": "range", "min": -1, "max": 8}))
        with self.assertRaisesRegex(ValueError, "non-empty text"):
            resolver.resolve(
                self._configuration(sampler={"mode": "candidate", "values": ["Euler a", " "]})
            )

    # {
    # 責務: [ test_rejects_invalid_dimensions_and_unsupported_sampler_range: 不正な寸法と未対応のサンプラー範囲が拒否されることを確認する ]
    # 処理: [ 1: 不正な寸法と未対応のサンプラー範囲を指定する, 2: 解決を試す, 3: 拒否されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_rejects_invalid_dimensions_and_unsupported_sampler_range(self):
        resolver = GenerationParameterResolver(random.Random(3))
        with self.assertRaisesRegex(ValueError, "multiple of 8"):
            resolver.resolve(
                self._configuration(
                    resolution={
                        "mode": "fixed",
                        "value": {"width": 65, "height": 512},
                    }
                )
            )
        with self.assertRaisesRegex(ValueError, "sampler mode"):
            resolver.resolve(self._configuration(sampler={"mode": "range", "min": 1, "max": 2}))

    # {
    #   責務: [test_custom_parameter_is_added_through_registry_without_resolver_changes: 追加parameterをRegistryへ載せても resolver本体が変わらないことを確認する]
    #   処理: [
    #     1: foo_strengthを解決し、typed resultへ列が増えないことを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証のみ行い値を返さない]
    # }
    def test_custom_parameter_is_added_through_registry_without_resolver_changes(self):
        foo = ParameterSpec("foo_strength", "number", 0.0, 1.0, default=0.5, optional=True)
        registry = default_parameter_registry().extended(foo)
        resolver = GenerationParameterResolver(random.Random(5), registry=registry)
        configuration = self._configuration()
        parameters = resolver.resolve_parameters(configuration)
        self.assertEqual(parameters.get("foo_strength"), 0.5)
        self.assertEqual(parameters.value_types["foo_strength"], "number")
        typed = resolver.resolve(configuration)
        self.assertNotIn("foo_strength", typed.to_dict())
        self.assertEqual(typed.cfg, 7.0)

    # {
    #   責務: [test_seed_and_scheduler_fixtures_resolve_from_registry: seedとschedulerをRegistry追加だけで解決できることを確認する]
    #   処理: [
    #     1: range / candidateの結果が範囲内で型情報つきになることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証のみ行い値を返さない]
    # }
    def test_seed_and_scheduler_fixtures_resolve_from_registry(self):
        registry = default_parameter_registry().extended(
            ParameterSpec("seed", "integer", 0, 2**32 - 1, strategies=("fixed", "range")),
            ParameterSpec("scheduler", "text", strategies=("fixed", "candidate")),
        )
        resolver = GenerationParameterResolver(random.Random(6), registry=registry)
        configuration = self._configuration(
            seed={"mode": "range", "min": 10, "max": 20},
            scheduler={"mode": "candidate", "values": ["karras", "normal"]},
        )
        results = [resolver.resolve_parameters(configuration) for _ in range(10)]
        self.assertTrue(all(10 <= item.get("seed") <= 20 for item in results))
        self.assertTrue(all(item.get("scheduler") in {"karras", "normal"} for item in results))
        self.assertEqual(results[0].to_dict()["value_types"]["seed"], "integer")

    # {
    #   責務: [test_deterministic_seed_reproduces_resolved_set: 同じ乱数seedで解決結果が再現することを確認する]
    #   処理: [
    #     1: 同じ設定を2回解決して結果が一致することを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証のみ行い値を返さない]
    # }
    def test_deterministic_seed_reproduces_resolved_set(self):
        registry = default_parameter_registry().extended(
            ParameterSpec("seed", "integer", 0, 999, strategies=("fixed", "range")),
        )
        configuration = self._configuration(seed={"mode": "range", "min": 0, "max": 999})
        first = GenerationParameterResolver(random.Random(9), registry=registry).resolve_parameters(
            configuration
        )
        second = GenerationParameterResolver(
            random.Random(9), registry=registry
        ).resolve_parameters(configuration)
        self.assertEqual(first.to_dict(), second.to_dict())

    # {
    #   責務: [test_backend_specific_parameter_is_resolved_only_for_its_backend: backend固有parameterが指定backendでだけ解決されることを確認する]
    #   処理: [
    #     1: backend未指定では除外され、指定時だけ識別子付きキーで解決されることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証のみ行い値を返さない]
    # }
    def test_backend_specific_parameter_is_resolved_only_for_its_backend(self):
        registry = default_parameter_registry().extended(
            ParameterSpec(
                "hires_scale", "number", 1.0, 4.0, default=1.5, optional=True, backend="a1111"
            ),
        )
        resolver = GenerationParameterResolver(random.Random(7), registry=registry)
        configuration = self._configuration()
        self.assertNotIn("a1111.hires_scale", resolver.resolve_parameters(configuration).values)
        resolved = resolver.resolve_parameters(configuration, backend="a1111")
        self.assertEqual(resolved.get("a1111.hires_scale"), 1.5)

    # {
    #   責務: [test_registry_rejects_duplicate_keys_and_invalid_specs: Registryと ParameterSpec の不正な宣言を拒否することを確認する]
    #   処理: [
    #     1: 重複キー・不正な型・範囲欠落がValueErrorになることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証のみ行い値を返さない]
    # }
    def test_registry_rejects_duplicate_keys_and_invalid_specs(self):
        with self.assertRaisesRegex(ValueError, "duplicate parameter key"):
            default_parameter_registry().extended(ParameterSpec("cfg", "number", 0.0, 1.0))
        with self.assertRaisesRegex(ValueError, "value_type must be one of"):
            ParameterSpec("bad", "boolean")
        with self.assertRaisesRegex(ValueError, "requires minimum and maximum"):
            ParameterSpec("bad", "number")

    # {
    #   責務: [test_resolve_set_values_match_resolve: resolve_setの値がresolveの確定値と一致することを確認する]
    #   処理: [
    #     1: 固定設定を解決し、resolveの各項目とresolve_setの値・種類を比べる
    #     2: 全項目の由来がconfigurationになることを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証のみ行い値を返さない]
    # }
    def test_resolve_set_values_match_resolve(self):
        resolver = GenerationParameterResolver(random.Random(8))
        configuration = self._configuration(
            cfg={"mode": "fixed", "value": 7},
            steps={"mode": "fixed", "value": 25},
            resolution={"mode": "fixed", "value": {"width": 960, "height": 1280}},
            sampler={"mode": "fixed", "value": " Euler a "},
        )
        typed = resolver.resolve(configuration)
        parameters = resolver.resolve_set(configuration)
        self.assertEqual(parameters.names(), ("cfg", "resolution", "sampler", "steps"))
        self.assertEqual(parameters.get("cfg").value, typed.cfg)
        self.assertEqual(parameters.get("steps").value, typed.steps)
        self.assertEqual(parameters.get("resolution").value, (typed.width, typed.height))
        self.assertEqual(parameters.get("sampler").value, typed.sampler)
        self.assertEqual(parameters.get("cfg").kind, "number")
        self.assertEqual(parameters.get("steps").kind, "integer")
        self.assertEqual(parameters.get("resolution").kind, "resolution")
        self.assertEqual(parameters.get("sampler").kind, "text")
        self.assertTrue(all(item.source == "configuration" for _, item in parameters.items))
        self.assertEqual(parameters.to_dict()["resolution"]["value"], [960, 1280])

    # {
    #   責務: [test_resolve_set_marks_absent_key_with_default_as_default: 設定が無く既定値を使った項目の由来がdefaultになることを確認する]
    #   処理: [
    #     1: 既定値付きのfoo_strengthを追加したRegistryでresolve_setを実行する
    #     2: foo_strengthの値・種類・由来がdefaultになることを確認する
    #     3: 既定値も無く省略可のparameterは組に含まれないことを確認する
    #   ]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証のみ行い値を返さない]
    # }
    def test_resolve_set_marks_absent_key_with_default_as_default(self):
        foo = ParameterSpec("foo_strength", "number", 0.0, 1.0, default=0.5, optional=True)
        bar = ParameterSpec("bar_note", "text", optional=True, strategies=("fixed",))
        registry = default_parameter_registry().extended(foo, bar)
        resolver = GenerationParameterResolver(random.Random(10), registry=registry)
        parameters = resolver.resolve_set(self._configuration())
        self.assertEqual(parameters.get("foo_strength").value, 0.5)
        self.assertEqual(parameters.get("foo_strength").kind, "number")
        self.assertEqual(parameters.get("foo_strength").source, "default")
        self.assertEqual(parameters.get("cfg").source, "configuration")
        self.assertNotIn("bar_note", parameters.names())

    # {
    # 責務: [ _configuration: テスト用の生成パラメーター設定を既定値で組み立てる ]
    # 処理: [ 1: 既定の設定値を組み立てる, 2: 設定を返す ]
    # 引数: [ ]
    # 戻り値: [ config: 生成パラメーター設定 ]
    # }
    @staticmethod
    def _configuration(**overrides):
        result = {
            "cfg": {"mode": "fixed", "value": 7.0},
            "steps": {"mode": "fixed", "value": 25},
            "resolution": {"mode": "fixed", "value": {"width": 512, "height": 512}},
            "sampler": {"mode": "fixed", "value": "Euler a"},
        }
        result.update(overrides)
        return result


if __name__ == "__main__":
    unittest.main()
