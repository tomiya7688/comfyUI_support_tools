"""確定済み生成パラメータ集合の検証テスト。"""

import dataclasses
import json
import unittest

from src.comfyui_support_tools.shared.resolved_parameter_set import (
    ParameterValue,
    ResolvedParameterSet,
    from_legacy_settings,
)


# {
#   責務: [ResolvedParameterSetTests: 確定パラメータ集合の順序・直列化・legacy変換・不変性を検証する]
#   フィールド: []
#   処理: [各入力形式で期待どおりの組が作られることを確認する]
# }
class ResolvedParameterSetTests(unittest.TestCase):
    # {
    #   責務: [test_names_are_sorted_and_deterministic: 名前が入力順によらず整列されることを検証する]
    #   処理: [1: 異なる順序で作った2つの組を比べる / 2: 名前が昇順で同一になることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_names_are_sorted_and_deterministic(self) -> None:
        first = ResolvedParameterSet(
            items={
                "steps": ParameterValue(20, "integer", "default"),
                "cfg": ParameterValue(7.0, "number", "default"),
            }
        )
        second = ResolvedParameterSet(
            items=[
                ("cfg", ParameterValue(7.0, "number", "default")),
                ("steps", ParameterValue(20, "integer", "default")),
            ]
        )
        self.assertEqual(first.names(), ("cfg", "steps"))
        self.assertEqual(first, second)
        self.assertEqual(hash(first), hash(second))

    # {
    #   責務: [test_to_dict_round_trip: to_dictとfrom_dictの往復で同じ組に戻ることを検証する]
    #   処理: [1: 値を含む組をto_dictする / 2: JSON文字列を経由してfrom_dictする / 3: 元の組と等しいことを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_to_dict_round_trip(self) -> None:
        original = from_legacy_settings(
            {"cfg": 6.5, "steps": 30, "resolution": (512, 768), "sampler": "euler"}
        )
        encoded = json.dumps(original.to_dict())
        restored = ResolvedParameterSet.from_dict(json.loads(encoded))
        self.assertEqual(restored, original)
        self.assertEqual(restored.get("resolution").value, (512, 768))

    # {
    #   責務: [test_from_dict_rejects_missing_keys: 必須キーが欠けた入力を拒否することを検証する]
    #   処理: [1: kindを欠いたエントリを渡す / 2: ValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_from_dict_rejects_missing_keys(self) -> None:
        with self.assertRaises(ValueError):
            ResolvedParameterSet.from_dict({"cfg": {"value": 7.0, "source": "default"}})

    # {
    #   責務: [test_from_dict_rejects_wrong_types: 型や形式が不正な入力を拒否することを検証する]
    #   処理: [1: mapping以外、kindの非文字列、余分なキーを順に渡す / 2: それぞれValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_from_dict_rejects_wrong_types(self) -> None:
        with self.assertRaises(ValueError):
            ResolvedParameterSet.from_dict(["cfg"])
        with self.assertRaises(ValueError):
            ResolvedParameterSet.from_dict({"cfg": {"value": 7.0, "kind": 1, "source": "default"}})
        with self.assertRaises(ValueError):
            ResolvedParameterSet.from_dict(
                {"cfg": {"value": 7.0, "kind": "number", "source": "default", "x": 1}}
            )

    # {
    #   責務: [test_legacy_conversion_covers_all_keys: legacyの4キーがすべて種類つきで変換されることを検証する]
    #   処理: [1: cfg・steps・resolution（文字列）・samplerを変換する / 2: 各kindと値を確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_legacy_conversion_covers_all_keys(self) -> None:
        parameters = from_legacy_settings(
            {"cfg": 7, "steps": 20, "resolution": "1024x1024", "sampler": "dpmpp_2m"}
        )
        self.assertEqual(parameters.names(), ("cfg", "resolution", "sampler", "steps"))
        self.assertEqual(parameters.get("cfg"), ParameterValue(7, "number", "migrated"))
        self.assertEqual(parameters.get("steps"), ParameterValue(20, "integer", "migrated"))
        self.assertEqual(
            parameters.get("resolution"), ParameterValue("1024x1024", "resolution", "migrated")
        )
        self.assertEqual(
            parameters.get("sampler"), ParameterValue("dpmpp_2m", "choice", "migrated")
        )

    # {
    #   責務: [test_legacy_source_is_migrated: legacy由来の全エントリのsourceがmigratedになることを検証する]
    #   処理: [1: 部分集合のlegacy設定を変換する / 2: 全エントリのsourceを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_legacy_source_is_migrated(self) -> None:
        parameters = from_legacy_settings({"steps": 12, "cfg": 5.0})
        for name in parameters.names():
            self.assertEqual(parameters.get(name).source, "migrated")

    # {
    #   責務: [test_legacy_unknown_string_key_kept: 未知の文字列キーがstringとして残ることを検証する]
    #   処理: [1: 未知キーに文字列を入れて変換する / 2: kindがstringになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_legacy_unknown_string_key_kept(self) -> None:
        parameters = from_legacy_settings({"vae": "sdxl_vae"})
        self.assertEqual(parameters.get("vae"), ParameterValue("sdxl_vae", "string", "migrated"))

    # {
    #   責務: [test_non_json_value_rejected: JSON互換でない値を拒否することを検証する]
    #   処理: [1: setやobjectを値にして組とParameterValueを作る / 2: ValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_non_json_value_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ParameterValue({1, 2}, "choice", "default")
        with self.assertRaises(ValueError):
            ParameterValue(object(), "string", "default")
        with self.assertRaises(ValueError):
            from_legacy_settings({"unknown": 3})
        with self.assertRaises(ValueError):
            from_legacy_settings({"resolution": "wide"})

    # {
    #   責務: [test_get_missing_name_raises_key_error: 存在しない名前の取得がKeyErrorになることを検証する]
    #   処理: [1: 空でない組から存在しない名前を取り出す / 2: KeyErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_get_missing_name_raises_key_error(self) -> None:
        parameters = from_legacy_settings({"cfg": 7.0})
        with self.assertRaises(KeyError):
            parameters.get("steps")

    # {
    #   責務: [test_instances_are_immutable: 組と値が書き換えられないことを検証する]
    #   処理: [1: 組の属性へ代入を試みる / 2: FrozenInstanceErrorになることを確認する / 3: 値の属性も同様に確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_instances_are_immutable(self) -> None:
        parameters = from_legacy_settings({"cfg": 7.0})
        with self.assertRaises(dataclasses.FrozenInstanceError):
            parameters.items = ()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            parameters.get("cfg").value = 9.0

    # {
    #   責務: [test_duplicate_names_in_pairs_rejected: 組の列で名前が重複する入力を拒否することを検証する]
    #   処理: [1: 同名の2組を列で渡して組を作る / 2: ValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_duplicate_names_in_pairs_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ResolvedParameterSet(
                items=[
                    ("cfg", ParameterValue(7.0, "number", "default")),
                    ("cfg", ParameterValue(8.0, "number", "default")),
                ]
            )

    # {
    #   責務: [test_legacy_resolution_trailing_newline_rejected: 末尾改行つきのresolutionを拒否することを検証する]
    #   処理: [1: 末尾に改行を含む"512x512\n"をlegacy変換する / 2: ValueErrorになることを確認する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_legacy_resolution_trailing_newline_rejected(self) -> None:
        with self.assertRaises(ValueError):
            from_legacy_settings({"resolution": "512x512\n"})


if __name__ == "__main__":
    unittest.main()
