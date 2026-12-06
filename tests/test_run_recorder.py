"""RunRecorderと記録の検証・読み戻しの単体テスト。"""

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy
from comfyui_support_tools.shared.contracts.run_manifest import Reproducibility
from comfyui_support_tools.shared.run_manifest_io import (
    validate_manifest_dict,
    write_manifest,
)
from comfyui_support_tools.shared.run_recorder import RUN_SCHEMA_VERSION, RunRecorder


# {
# 責務: [ fixed_clock: テストで時刻を固定するための関数を作る ]
# 処理: [ 1: 呼ばれるたびに進む固定の時刻列を返す関数を作る ]
# 引数: []
# 戻り値: [ clock: 時刻文字列を返す関数 ]
# 副作用: [ なし ]
# }
def fixed_clock():
    ticks = iter(["2026-12-06T00:00:00+00:00", "2026-12-06T00:00:09+00:00"])
    return lambda: next(ticks)


# {
# 責務: [ RunRecorderTest: 記録の作成・凍結・検証の振る舞いを確認するテストの集まり ]
# 処理: [ 各テストメソッドが個別の確認を行う ]
# フィールド: [ なし ]
# 副作用: [ 一時フォルダにファイルを作る ]
# }
class RunRecorderTest(unittest.TestCase):
    # {
    # 責務: [ setUp: 一時フォルダを用意する ]
    # 処理: [ 1: 一時フォルダを作る, 2: テスト後に消せるよう保持する ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ 一時フォルダを作る ]
    # }
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    # {
    # 責務: [ tearDown: 一時フォルダを消す ]
    # 処理: [ 一時フォルダを削除する ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ 一時フォルダを削除する ]
    # }
    def tearDown(self):
        self._tmp.cleanup()

    # {
    # 責務: [ test_finish_freezes_recorded_facts: 終了時に記録された事実が凍結された記録になることを確認する ]
    # 処理: [ 1: 事実を追記して終了する, 2: 時刻・出力・警告・失敗が入ることを確認する, 3: 記録が変更できないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_finish_freezes_recorded_facts(self):
        recorder = RunRecorder(
            "image_gen", "1.2.3", clock=fixed_clock(), run_id="run-1", seeds=(7,)
        )
        recorder.add_input("in/a.png", size_bytes=10)
        recorder.add_output("out/a.png", "complete", group_id="g1")
        recorder.add_warning("low vram")
        recorder.add_error("timeout once")
        manifest = recorder.finish("complete")
        self.assertEqual(manifest.started_at, "2026-12-06T00:00:00+00:00")
        self.assertEqual(manifest.finished_at, "2026-12-06T00:00:09+00:00")
        self.assertEqual(manifest.outputs[0].path, "out/a.png")
        self.assertEqual(manifest.warnings, ("low vram",))
        self.assertEqual(manifest.errors, ("timeout once",))
        self.assertEqual(manifest.seeds, (7,))
        self.assertEqual(manifest.schema_version, RUN_SCHEMA_VERSION)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            manifest.status = "failed"

    # {
    # 責務: [ test_recorder_copies_dicts_so_later_changes_do_not_leak: 渡した辞書を後から変えても記録が変わらないことを確認する ]
    # 処理: [ 1: 設定辞書を渡す, 2: 元の辞書を書き換える, 3: 終了後の記録が元の値のままか確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_recorder_copies_dicts_so_later_changes_do_not_leak(self):
        settings = {"steps": 20}
        recorder = RunRecorder("image_gen", "1.2.3", settings=settings, clock=fixed_clock())
        settings["steps"] = 99
        manifest = recorder.finish("complete")
        self.assertEqual(manifest.settings, {"steps": 20})

    # {
    # 責務: [ test_nested_values_are_snapshotted_before_and_after_finish: 入れ子の値を変えても記録が変わらないことを確認する ]
    # 処理: [ 1: 入れ子の設定と上書きを渡す, 2: 終了前に元の入れ子を変える, 3: 終了後の記録が元の値のままで、終了後の変更も記録に混ざらないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_nested_values_are_snapshotted_before_and_after_finish(self):
        settings = {"sampler": {"steps": 20}}
        recorder = RunRecorder("image_gen", "1.2.3", settings=settings, clock=fixed_clock())
        overrides_value = {"steps": 25}
        recorder.record_override("sampler", overrides_value)
        settings["sampler"]["steps"] = 99
        overrides_value["steps"] = 99
        manifest = recorder.finish("complete")
        settings["sampler"]["steps"] = 1
        self.assertEqual(manifest.settings, {"sampler": {"steps": 20}})
        self.assertEqual(manifest.overrides, {"sampler": {"steps": 25}})

    # {
    # 責務: [ test_recording_after_finish_is_rejected: 終了後の追記と二重終了が拒否されることを確認する ]
    # 処理: [ 1: 終了させる, 2: 追記と再度の終了がRuntimeErrorになることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_recording_after_finish_is_rejected(self):
        recorder = RunRecorder("image_gen", "1.2.3", clock=fixed_clock())
        recorder.finish("complete")
        with self.assertRaises(RuntimeError):
            recorder.add_warning("late")
        with self.assertRaises(RuntimeError):
            recorder.finish("failed")

    # {
    # 責務: [ test_default_reproducibility_is_best_effort: 既定の再現性が完全再現と誤表示しない区分であることを確認する ]
    # 処理: [ 1: 既定で作る, 2: 終了した記録の区分がBEST_EFFORTであることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_default_reproducibility_is_best_effort(self):
        manifest = RunRecorder("image_gen", "1.2.3", clock=fixed_clock()).finish("complete")
        self.assertIs(manifest.reproducibility, Reproducibility.BEST_EFFORT)

    # {
    # 責務: [ test_written_manifest_round_trips_and_validates: 保存して読み戻した記録が検証を通ることを確認する ]
    # 処理: [ 1: 記録を書き出す, 2: JSONとして読み戻す, 3: 検証関数を通す ]
    # 引数: []
    # 戻り値: []
    # }
    def test_written_manifest_round_trips_and_validates(self):
        manifest = RunRecorder("image_gen", "1.2.3", clock=fixed_clock(), run_id="run-9").finish(
            "complete"
        )
        ref = write_manifest(self.dir / "run.json", manifest, ConflictPolicy.FAIL)
        loaded = json.loads(ref.path.read_text(encoding="utf-8"))
        self.assertEqual(validate_manifest_dict(loaded)["run_id"], "run-9")

    # {
    # 責務: [ test_validate_rejects_missing_keys_unknown_version_and_reproducibility: 不正な記録が拒否されることを確認する ]
    # 処理: [ 1: 必須項目の欠落、未対応の版、未知の区分をそれぞれ渡す, 2: いずれもValueErrorになることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_validate_rejects_missing_keys_unknown_version_and_reproducibility(self):
        base = RunRecorder("image_gen", "1.2.3", clock=fixed_clock()).finish("complete")
        good = json.loads(
            json.dumps(
                {
                    "run_id": base.run_id,
                    "application_id": "image_gen",
                    "application_version": "1.2.3",
                    "schema_version": RUN_SCHEMA_VERSION,
                    "started_at": base.started_at,
                    "finished_at": base.finished_at,
                    "status": "complete",
                    "reproducibility": "best_effort",
                }
            )
        )
        self.assertIs(validate_manifest_dict(good), good)
        with self.assertRaises(ValueError):
            validate_manifest_dict({k: v for k, v in good.items() if k != "status"})
        with self.assertRaises(ValueError):
            validate_manifest_dict({**good, "schema_version": "99"})
        with self.assertRaises(ValueError):
            validate_manifest_dict({**good, "reproducibility": "maybe"})


if __name__ == "__main__":
    unittest.main()
