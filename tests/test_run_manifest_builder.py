"""Run Manifest builder の検証テスト。"""

import json
import unittest

from comfyui_support_tools.shared.contracts.run_manifest import Reproducibility, RunManifest
from comfyui_support_tools.shared.run_manifest_builder import (
    build_run_manifest,
    manifest_to_json,
)


# {
#   責務: [RunManifestBuilderTests: Run Manifest の組み立て検証とJSON化を検証する]
#   フィールド: []
#   処理: [正常系の生成、入力検証エラー、settingsの複製、JSONの決定性と列挙値を確認する]
# }
class RunManifestBuilderTests(unittest.TestCase):
    # {
    #   責務: [_build: テスト用の正常な入力でRunManifestを生成する]
    #   処理: [1: 既定の入力値を用意する, 2: 指定された上書き値で build_run_manifest を呼ぶ]
    #   引数: [self: test case, overrides: 上書きする引数]
    #   戻り値: [manifest: 生成されたRunManifest]
    # }
    def _build(self, **overrides) -> RunManifest:
        params = {
            "run_id": "run-001",
            "application_id": "sample_app",
            "application_version": "1.2.3",
            "started_at": "2026-12-21T10:00:00",
            "finished_at": "2026-12-21T10:05:00",
            "status": "completed",
            "reproducibility": Reproducibility.BEST_EFFORT,
            "seeds": (1, 2),
            "settings": {"steps": 20},
        }
        params.update(overrides)
        return build_run_manifest(**params)

    # {
    #   責務: [test_builds_valid_manifest: 正しい入力から期待どおりのRunManifestが生成されることを検証する]
    #   処理: [1: 正常な入力で生成する, 2: 主要フィールドと既定値を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_builds_valid_manifest(self):
        manifest = self._build()
        self.assertEqual(manifest.run_id, "run-001")
        self.assertEqual(manifest.application_id, "sample_app")
        self.assertEqual(manifest.application_version, "1.2.3")
        self.assertEqual(manifest.status, "completed")
        self.assertIs(manifest.reproducibility, Reproducibility.BEST_EFFORT)
        self.assertEqual(manifest.seeds, (1, 2))
        self.assertEqual(manifest.settings, {"steps": 20})
        self.assertEqual(manifest.schema_version, "1")

    # {
    #   責務: [test_empty_run_id_raises: 空のrun_idがValueErrorになることを検証する]
    #   処理: [1: 空白のみのrun_idで生成する, 2: ValueErrorを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_empty_run_id_raises(self):
        with self.assertRaises(ValueError):
            self._build(run_id="   ")

    # {
    #   責務: [test_bool_seed_raises: bool値のseedがValueErrorになることを検証する]
    #   処理: [1: True を含むseedsで生成する, 2: ValueErrorを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_bool_seed_raises(self):
        with self.assertRaises(ValueError):
            self._build(seeds=(1, True))

    # {
    #   責務: [test_finished_before_started_raises: 終了時刻が開始時刻より前だとValueErrorになることを検証する]
    #   処理: [1: finished_atをstarted_atより前にして生成する, 2: ValueErrorを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_finished_before_started_raises(self):
        with self.assertRaises(ValueError):
            self._build(started_at="2026-12-21T10:05:00", finished_at="2026-12-21T10:00:00")

    # {
    #   責務: [test_invalid_time_format_raises: ISO-8601でない時刻がValueErrorになることを検証する]
    #   処理: [1: 形式の不正なfinished_atで生成する, 2: ValueErrorを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_invalid_time_format_raises(self):
        with self.assertRaises(ValueError):
            self._build(finished_at="not-a-time")

    # {
    #   責務: [test_settings_is_copied: 呼び出し側のsettingsを変更しても生成結果が変わらないことを検証する]
    #   処理: [1: settingsを渡して生成する, 2: 元の辞書を変更する, 3: 生成結果が変わらないことを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_settings_is_copied(self):
        source = {"steps": 20}
        manifest = self._build(settings=source)
        source["steps"] = 99
        self.assertEqual(manifest.settings, {"steps": 20})
        self.assertIsNot(manifest.settings, source)

    # {
    #   責務: [test_json_is_deterministic_and_parseable: JSON出力が決定的で、json.loadsで読めることを検証する]
    #   処理: [1: 同じ入力から2回JSON化する, 2: 文字列が一致することを確認する, 3: json.loadsで読めることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_json_is_deterministic_and_parseable(self):
        first = manifest_to_json(self._build())
        second = manifest_to_json(self._build())
        self.assertEqual(first, second)
        data = json.loads(first)
        self.assertEqual(data["run_id"], "run-001")
        self.assertEqual(data["seeds"], [1, 2])

    # {
    #   責務: [test_json_serializes_enums_as_values: 列挙値が.valueの文字列としてJSONに出ることを検証する]
    #   処理: [1: JSON化する, 2: reproducibilityが値の文字列であることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_json_serializes_enums_as_values(self):
        data = json.loads(manifest_to_json(self._build()))
        self.assertEqual(data["reproducibility"], "best_effort")


if __name__ == "__main__":
    unittest.main()
