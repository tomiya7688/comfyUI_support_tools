"""データからのパラメータ仕様登録（スキーマ駆動）の検証テスト。"""

import unittest

from src.comfyui_support_tools.shared.parameter_registry import ParameterRegistry
from src.comfyui_support_tools.shared.parameter_schema import (
    DEFAULT_SPEC_KINDS,
    SpecKind,
    build_spec,
    registry_from_data,
)
from src.comfyui_support_tools.shared.parameter_spec import (
    CandidateSpec,
    ChoiceSpec,
    FixedSpec,
    IntegerRangeSpec,
    NumericRangeSpec,
)


# {
#   責務: [_sample_items: 標準の5種類を含む仕様データの列を作る]
#   処理: [1: cfg・steps・sampler・vendor.mode・fixed項目の仕様データを順に並べて返す]
#   引数: []
#   戻り値: [list: 5件の仕様データ]
# }
def _sample_items() -> list:
    return [
        {"kind": "number_range", "name": "cfg", "minimum": 1.0, "maximum": 30.0, "default": 7.0},
        {"kind": "integer_range", "name": "steps", "minimum": 1, "maximum": 100, "default": 20},
        {"kind": "choice", "name": "sampler", "choices": ["euler", "dpm"], "default": "euler"},
        {"kind": "candidate", "name": "vendor.mode", "candidates": ["fast", "quality"]},
        {"kind": "fixed", "name": "clip_skip", "value": 2},
    ]


# {
#   責務: [ParameterSchemaTests: データからの仕様生成・拒否規則・種類の拡張を検証する]
#   フィールド: []
#   処理: [各規則について期待どおりの仕様または ValueError になることを確認する]
# }
class ParameterSchemaTests(unittest.TestCase):
    # {
    #   責務: [test_each_default_kind_builds_expected_spec: 標準の各種類が対応する仕様型になることを確認する]
    #   処理: [1: サンプルの仕様データを1件ずつ build_spec する / 2: 型と項目値を照合する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_each_default_kind_builds_expected_spec(self) -> None:
        items = _sample_items()
        built = [build_spec(item) for item in items]

        self.assertIsInstance(built[0], NumericRangeSpec)
        self.assertEqual(built[0].default, 7.0)
        self.assertIsInstance(built[1], IntegerRangeSpec)
        self.assertEqual(built[1].maximum, 100)
        self.assertIsInstance(built[2], ChoiceSpec)
        self.assertEqual(built[2].choices, ("euler", "dpm"))
        self.assertIsInstance(built[3], CandidateSpec)
        self.assertEqual(built[3].candidates, ("fast", "quality"))
        self.assertIsInstance(built[4], FixedSpec)
        self.assertEqual(built[4].value, 2)

    # {
    #   責務: [test_registry_from_data_matches_manual_registry: データ経由の登録簿が手作りの登録簿と同じ解決結果になることを確認する]
    #   処理: [1: データから登録簿を作る / 2: 同じ仕様を手で登録した登録簿と解決結果を比べる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_registry_from_data_matches_manual_registry(self) -> None:
        from_data = registry_from_data(_sample_items())
        manual = (
            ParameterRegistry()
            .register(NumericRangeSpec(name="cfg", minimum=1.0, maximum=30.0, default=7.0))
            .register(IntegerRangeSpec(name="steps", minimum=1, maximum=100, default=20))
            .register(ChoiceSpec(name="sampler", choices=("euler", "dpm"), default="euler"))
            .register(CandidateSpec(name="vendor.mode", candidates=("fast", "quality")))
            .register(FixedSpec(name="clip_skip", value=2))
        )
        configuration = {"steps": 30, "vendor.mode": "quality"}

        self.assertEqual(from_data.names(), manual.names())
        self.assertEqual(
            from_data.resolve_all(configuration),
            manual.resolve_all(configuration),
        )

    # {
    #   責務: [test_custom_parameter_from_data_needs_no_core_change: 新規パラメータをデータだけで登録し解決できることを確認する]
    #   処理: [1: vendor.foo_strength の仕様データを登録する / 2: 設定値と既定値の由来を照合する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_custom_parameter_from_data_needs_no_core_change(self) -> None:
        registry = registry_from_data(
            [
                {
                    "kind": "number_range",
                    "name": "vendor.foo_strength",
                    "minimum": 0.0,
                    "maximum": 1.0,
                    "default": 0.5,
                }
            ]
        )

        resolved = registry.resolve_all({"vendor.foo_strength": 0.25})
        self.assertEqual(resolved.get("vendor.foo_strength").value, 0.25)
        self.assertEqual(resolved.get("vendor.foo_strength").source, "configuration")

        fallback = registry.resolve_all({"vendor.foo_strength": 9.0})
        self.assertEqual(fallback.get("vendor.foo_strength").value, 0.5)
        self.assertEqual(fallback.get("vendor.foo_strength").source, "default")

    # {
    #   責務: [test_rejects_non_mapping_item: mapping でない仕様データを拒否することを確認する]
    #   処理: [1: 文字列と list を build_spec に渡す / 2: 両方で ValueError になるか確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_rejects_non_mapping_item(self) -> None:
        with self.assertRaises(ValueError):
            build_spec("cfg")
        with self.assertRaises(ValueError):
            build_spec(["kind", "cfg"])

    # {
    #   責務: [test_rejects_bad_name: 名前が無い・空・文字列でない仕様を拒否することを確認する]
    #   処理: [1: 名前の無い仕様、空文字、数値の名前をそれぞれ build_spec する / 2: ValueError を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_rejects_bad_name(self) -> None:
        bad_items = [
            {"kind": "fixed", "value": 1},
            {"kind": "fixed", "name": "", "value": 1},
            {"kind": "fixed", "name": 3, "value": 1},
        ]
        for item in bad_items:
            with self.subTest(item=item):
                with self.assertRaises(ValueError):
                    build_spec(item)

    # {
    #   責務: [test_rejects_unknown_kind: 表に無い種類を拒否することを確認する]
    #   処理: [1: 未知の kind と kind 欠落の仕様を build_spec する / 2: ValueError を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_rejects_unknown_kind(self) -> None:
        with self.assertRaises(ValueError):
            build_spec({"kind": "unknown", "name": "x", "value": 1})
        with self.assertRaises(ValueError):
            build_spec({"name": "x", "value": 1})
        with self.assertRaises(ValueError):
            build_spec({"kind": 7, "name": "x", "value": 1})

    # {
    #   責務: [test_rejects_missing_and_unknown_fields: 必須項目の欠落と未知の項目を拒否することを確認する]
    #   処理: [1: 既定値が無い範囲仕様と余分な項目を持つ固定値仕様を build_spec する / 2: ValueError を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_rejects_missing_and_unknown_fields(self) -> None:
        with self.assertRaises(ValueError):
            build_spec({"kind": "integer_range", "name": "steps", "minimum": 1, "maximum": 9})
        with self.assertRaises(ValueError):
            build_spec({"kind": "fixed", "name": "clip_skip", "value": 2, "extra": 1})

    # {
    #   責務: [test_rejects_string_as_sequence: 候補と選択肢に文字列を渡しても分解されず拒否されることを確認する]
    #   処理: [1: candidates と choices に文字列を渡す / 2: ValueError を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_rejects_string_as_sequence(self) -> None:
        with self.assertRaises(ValueError):
            build_spec({"kind": "candidate", "name": "vendor.mode", "candidates": "fast"})
        with self.assertRaises(ValueError):
            build_spec(
                {"kind": "choice", "name": "sampler", "choices": "euler", "default": "euler"}
            )

    # {
    #   責務: [test_rejects_invalid_values: 仕様の整合性違反を仕様側の ValueError として伝えることを確認する]
    #   処理: [1: bool の整数範囲、下限超過、既定値が範囲外の選択肢をそれぞれ build_spec する / 2: ValueError を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_rejects_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            build_spec(
                {
                    "kind": "integer_range",
                    "name": "steps",
                    "minimum": 1,
                    "maximum": 9,
                    "default": True,
                }
            )
        with self.assertRaises(ValueError):
            build_spec(
                {"kind": "number_range", "name": "cfg", "minimum": 9, "maximum": 1, "default": 5}
            )
        with self.assertRaises(ValueError):
            build_spec({"kind": "choice", "name": "sampler", "choices": ["a"], "default": "b"})

    # {
    #   責務: [test_registry_from_data_rejects_duplicates_and_bad_container: 重複名と列の形式不正を拒否することを確認する]
    #   処理: [1: 同名の仕様を2件含む列と mapping を渡す / 2: ValueError を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_registry_from_data_rejects_duplicates_and_bad_container(self) -> None:
        duplicated = [
            {"kind": "fixed", "name": "clip_skip", "value": 1},
            {"kind": "fixed", "name": "clip_skip", "value": 2},
        ]
        with self.assertRaises(ValueError):
            registry_from_data(duplicated)
        with self.assertRaises(ValueError):
            registry_from_data({"kind": "fixed", "name": "clip_skip", "value": 1})

    # {
    #   責務: [test_kinds_table_is_extensible_without_core_change: 呼び出し側が種類の表を足すだけで新しい種類を扱えることを確認する]
    #   処理: [1: 標準の表に独自の種類を1件足した新しい表を作る / 2: その種類の仕様データを build_spec し固定値になることを確認する / 3: 標準の表は変わらないことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はアサーションで示す]
    # }
    def test_kinds_table_is_extensible_without_core_change(self) -> None:
        # {
        #   責務: [_build_flag: flag項目の真偽値を固定値の仕様にする独自の生成関数]
        #   処理: [1: flag項目をboolにしてFixedSpecを作る]
        #   引数: [name: パラメータ名, data: 検査済みの仕様データ]
        #   戻り値: [FixedSpec: 固定値の仕様]
        # }
        def _build_flag(name, data):
            return FixedSpec(name=name, value=bool(data["flag"]))

        extended = {**DEFAULT_SPEC_KINDS, "flag": SpecKind(frozenset({"flag"}), _build_flag)}
        spec = build_spec({"kind": "flag", "name": "vendor.flag", "flag": 1}, extended)

        self.assertIsInstance(spec, FixedSpec)
        self.assertIs(spec.value, True)
        self.assertNotIn("flag", DEFAULT_SPEC_KINDS)
        with self.assertRaises(ValueError):
            build_spec({"kind": "flag", "name": "vendor.flag", "flag": 1})


if __name__ == "__main__":
    unittest.main()
