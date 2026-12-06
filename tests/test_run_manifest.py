"""Run Manifest契約とJSON出力の単体テスト。"""

import json
import tempfile
import unittest
from pathlib import Path

from comfyui_support_tools.shared.contracts.artifact_contracts import ConflictPolicy
from comfyui_support_tools.shared.contracts.run_manifest import (
    InputRef,
    OutputRef,
    PrivacyLevel,
    Reproducibility,
    RunManifest,
)
from comfyui_support_tools.shared.run_manifest_io import (
    apply_privacy,
    manifest_to_dict,
    write_manifest,
)


# {
# 責務: [ sample_manifest: テスト用のRunManifestを作る ]
# 処理: [ 1: 代表的な項目を埋めたRunManifestを返す ]
# 引数: []
# 戻り値: [ manifest: テスト用の実行記録 ]
# 副作用: [ なし ]
# }
def sample_manifest() -> RunManifest:
    return RunManifest(
        run_id="run-001",
        application_id="image_gen",
        application_version="1.2.3",
        schema_version="1",
        started_at="2026-12-06T00:00:00+00:00",
        finished_at="2026-12-06T00:00:05+00:00",
        status="complete",
        reproducibility=Reproducibility.BEST_EFFORT,
        seeds=(42, 7),
        inputs=(InputRef(ref_id="in/a.png", size_bytes=10, digest="abc"),),
        settings={"steps": 20, "prompt": "秘密のプロンプト"},
        backend_versions={"comfyui": "0.3.0"},
        outputs=(OutputRef(path="out/a.png", state="complete", group_id="g1"),),
        warnings=("low vram",),
        selected_refs=("out/a.png",),
        parent_run_id="run-000",
        overrides={"steps": 25},
    )


# {
# 責務: [ RunManifestContractTest: 契約の辞書化と保存粒度の適用を確認するテストの集まり ]
# 処理: [ 各テストメソッドが個別の確認を行う ]
# フィールド: [ なし ]
# 副作用: [ 一時フォルダにファイルを作る ]
# }
class RunManifestContractTest(unittest.TestCase):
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
    # 責務: [ test_dict_keeps_all_required_fields: 必須項目が辞書に残ることを確認する ]
    # 処理: [ 1: サンプルを辞書化する, 2: 必須項目とreproducibilityの文字列を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_dict_keeps_all_required_fields(self):
        data = manifest_to_dict(sample_manifest())
        for key in (
            "run_id",
            "application_id",
            "application_version",
            "schema_version",
            "started_at",
            "finished_at",
            "status",
            "seeds",
            "inputs",
            "outputs",
            "warnings",
            "errors",
            "decisions",
            "parent_run_id",
            "child_run_ids",
        ):
            self.assertIn(key, data)
        self.assertEqual(data["reproducibility"], "best_effort")
        self.assertEqual(data["inputs"][0]["ref_id"], "in/a.png")

    # {
    # 責務: [ test_privacy_none_removes_values_and_hash_hides_them: 保存粒度で設定値が隠れることを確認する ]
    # 処理: [ 1: NONEで省略記号になることを確認する, 2: HASHで元の文字列が出ないことを確認する, 3: FULLで元の値が残ることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_privacy_none_removes_values_and_hash_hides_them(self):
        none = manifest_to_dict(sample_manifest(), PrivacyLevel.NONE)
        self.assertEqual(none["settings"]["prompt"], "<omitted>")
        hashed = manifest_to_dict(sample_manifest(), PrivacyLevel.HASH)
        self.assertEqual(len(hashed["settings"]["prompt"]), 64)
        self.assertNotIn("秘密のプロンプト", json.dumps(hashed, ensure_ascii=False))
        full = manifest_to_dict(sample_manifest(), PrivacyLevel.FULL)
        self.assertEqual(full["settings"]["prompt"], "秘密のプロンプト")

    # {
    # 責務: [ test_summary_truncates_long_values: 要約粒度で長い値が切り詰められることを確認する ]
    # 処理: [ 1: 長い文字列を要約する, 2: 上限文字数以内になることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_summary_truncates_long_values(self):
        summarized = apply_privacy("あ" * 500, PrivacyLevel.SUMMARY)
        self.assertLessEqual(len(summarized), 200)

    # {
    # 責務: [ test_write_manifest_creates_valid_json_and_keeps_existing: 出力が有効なJSONで、FAILが既存を守ることを確認する ]
    # 処理: [ 1: 書き出して読み戻す, 2: 同じ名前へFAILで書くと例外になり内容が変わらないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_write_manifest_creates_valid_json_and_keeps_existing(self):
        target = self.dir / "run.json"
        ref = write_manifest(target, sample_manifest(), ConflictPolicy.FAIL)
        self.assertEqual(ref.path, target)
        loaded = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(loaded["run_id"], "run-001")
        before = target.read_bytes()
        with self.assertRaises(FileExistsError):
            write_manifest(target, sample_manifest(), ConflictPolicy.FAIL)
        self.assertEqual(target.read_bytes(), before)

    # {
    # 責務: [ test_write_manifest_version_policy_keeps_both: VERSION方針で別の番号に保存されることを確認する ]
    # 処理: [ 1: 同名で2回書く, 2: 2つ目が_v002になることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_write_manifest_version_policy_keeps_both(self):
        target = self.dir / "run.json"
        write_manifest(target, sample_manifest(), ConflictPolicy.FAIL)
        ref = write_manifest(target, sample_manifest(), ConflictPolicy.VERSION)
        self.assertEqual(ref.path.name, "run_v002.json")
        self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
