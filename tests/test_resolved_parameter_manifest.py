"""確定パラメータとRun Manifest settingsの相互変換アダプタの検証テスト。"""

import json
import unittest

from src.comfyui_support_tools.shared.contracts.run_manifest import Reproducibility, RunManifest
from src.comfyui_support_tools.shared.resolved_parameter_manifest import (
    from_manifest_settings,
    to_manifest_settings,
)
from src.comfyui_support_tools.shared.resolved_parameter_set import (
    ParameterValue,
    ResolvedParameterSet,
)


# {
#   責務: [_sample_set: 検証用の確定パラメータ集合を作る]
#   処理: [1: 数値・整数・解像度タプル・文字列を含むResolvedParameterSetを組み立てる]
#   引数: [なし]
#   戻り値: [ResolvedParameterSet: 検証用の組]
# }
def _sample_set() -> ResolvedParameterSet:
    return ResolvedParameterSet(
        items={
            "steps": ParameterValue(value=20, kind="integer", source="default"),
            "cfg": ParameterValue(value=7.5, kind="number", source="configuration"),
            "resolution": ParameterValue(value=(512, 768), kind="resolution", source="migrated"),
            "sampler": ParameterValue(value="euler", kind="choice", source="default"),
        }
    )


# {
#   責務: [ResolvedParameterManifestTests: 確定パラメータとRun Manifest settingsの相互変換を検証する]
#   フィールド: []
#   処理: [往復一致・JSON化・入力不変・キー欠落や型不正の失敗・RunManifestへの格納を確かめる]
# }
class ResolvedParameterManifestTests(unittest.TestCase):
    # {
    #   責務: [test_round_trip_is_equal: settingsへ変換して復元すると元と等しくなることを検証する]
    #   処理: [1: to_manifest_settingsで変換する / 2: from_manifest_settingsで復元する / 3: 元と等しいか比較する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_round_trip_is_equal(self) -> None:
        original = _sample_set()
        restored = from_manifest_settings(to_manifest_settings(original))
        self.assertEqual(restored, original)

    # {
    #   責務: [test_output_is_json_serializable: 出力がjson.dumpsできることを検証する]
    #   処理: [1: settingsをjson.dumpsする / 2: 例外が出ないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_output_is_json_serializable(self) -> None:
        settings = to_manifest_settings(_sample_set())
        encoded = json.dumps(settings)
        self.assertIn("resolved_parameters", encoded)

    # {
    #   責務: [test_output_keys_are_sorted: 出力のキーが名前順に並ぶことを検証する]
    #   処理: [1: 最上位と各エントリのキー列を取り出す / 2: 名前順と一致するか比較する]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_output_keys_are_sorted(self) -> None:
        settings = to_manifest_settings(_sample_set())
        resolved = settings["resolved_parameters"]
        self.assertEqual(list(resolved.keys()), sorted(resolved.keys()))
        for entry in resolved.values():
            self.assertEqual(list(entry.keys()), sorted(entry.keys()))

    # {
    #   責務: [test_input_is_not_mutated: 変換で入力の組とその直列化が変わらないことを検証する]
    #   処理: [1: 変換前後で組の直列化結果を比較する / 2: 変換後のsettingsを書き換えても組が変わらないことを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_input_is_not_mutated(self) -> None:
        original = _sample_set()
        before = original.to_dict()
        settings = to_manifest_settings(original)
        self.assertEqual(original.to_dict(), before)
        settings["resolved_parameters"]["steps"]["value"] = 999
        self.assertEqual(original.to_dict(), before)

    # {
    #   責務: [test_missing_key_raises: resolved_parametersキーが無い場合にValueErrorになることを検証する]
    #   処理: [1: 空のsettingsを渡す / 2: ValueErrorが出ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_missing_key_raises(self) -> None:
        with self.assertRaises(ValueError):
            from_manifest_settings({})

    # {
    #   責務: [test_non_mapping_value_raises: resolved_parametersの値がmappingでない場合に失敗することを検証する]
    #   処理: [1: 値に文字列を入れて渡す / 2: ValueErrorが出ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_non_mapping_value_raises(self) -> None:
        with self.assertRaises(ValueError):
            from_manifest_settings({"resolved_parameters": "not a mapping"})

    # {
    #   責務: [test_wrong_input_type_raises: ResolvedParameterSet以外を変換しようとすると失敗することを検証する]
    #   処理: [1: dictをto_manifest_settingsへ渡す / 2: ValueErrorが出ることを確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_wrong_input_type_raises(self) -> None:
        with self.assertRaises(ValueError):
            to_manifest_settings({"steps": 20})  # type: ignore[arg-type]

    # {
    #   責務: [test_settings_fit_run_manifest: 出力をRunManifestのsettingsへ格納できることを検証する]
    #   処理: [1: 必須項目を埋めてRunManifestを作る / 2: settingsに変換結果を入れる / 3: 復元して元と等しいか確かめる]
    #   引数: [self: テストケース]
    #   戻り値: [None: 検証結果はassertで示す]
    # }
    def test_settings_fit_run_manifest(self) -> None:
        original = _sample_set()
        manifest = RunManifest(
            run_id="run-1",
            application_id="app",
            application_version="0.1.0",
            schema_version="1",
            started_at="2026-12-20T00:00:00+09:00",
            finished_at="2026-12-20T00:01:00+09:00",
            status="complete",
            reproducibility=Reproducibility.BEST_EFFORT,
            settings=to_manifest_settings(original),
        )
        self.assertEqual(from_manifest_settings(manifest.settings), original)


if __name__ == "__main__":
    unittest.main()
