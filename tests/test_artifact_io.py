import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.artifact_io import (  # noqa: E402
    TEMP_PREFIX,
    atomic_write_bytes,
    find_stale_temp_files,
    resolve_target,
    safe_stem,
    validate_json,
    validate_nonempty,
)
from comfyui_support_tools.shared.contracts.artifact_contracts import (  # noqa: E402
    ArtifactState,
    ConflictPolicy,
)


# {
# 責務: [ ArtifactIoTests: 成果物出力の共通policy（衝突・原子的書込み・検証・命名）を検証する ]
# 処理: [ 一時フォルダ内で各方針の結果を確認する ]
# フィールド: [ dir: テストごとの一時フォルダ, _tmp: 一時フォルダの後始末用オブジェクト ]
# 補足: [ 実ファイルを使い、完成名に壊れたファイルが残らないことまで確認する ]
# }
class ArtifactIoTests(unittest.TestCase):
    # {
    # 責務: [ setUp: 各テスト用の一時フォルダを作る ]
    # 処理: [ 1: 一時フォルダを作る, 2: そのパスをdirへ保持する ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ 一時フォルダを作成する ]
    # }
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    # {
    # 責務: [ tearDown: 各テスト後に一時フォルダを削除する ]
    # 処理: [ 一時フォルダを後始末する ]
    # 引数: []
    # 戻り値: []
    # 副作用: [ 一時フォルダを削除する ]
    # }
    def tearDown(self):
        self._tmp.cleanup()

    # {
    # 責務: [ test_fail_policy_raises_when_target_exists: FAIL方針で既存ファイルを上書きしないことを確認する ]
    # 処理: [ 既存ファイルを作り、FAILで書込みを試みる ]
    # 引数: []
    # 戻り値: []
    # }
    def test_fail_policy_raises_when_target_exists(self):
        target = self.dir / "a.json"
        target.write_bytes(b"old")
        with self.assertRaises(FileExistsError):
            atomic_write_bytes(target, b"new", ConflictPolicy.FAIL)
        self.assertEqual(target.read_bytes(), b"old")

    # {
    # 責務: [ test_skip_policy_returns_none_and_keeps_file: SKIP方針で何も書かないことを確認する ]
    # 処理: [ 既存ファイルを作り、SKIPで書込みを行う ]
    # 引数: []
    # 戻り値: []
    # }
    def test_skip_policy_returns_none_and_keeps_file(self):
        target = self.dir / "a.txt"
        target.write_bytes(b"old")
        self.assertIsNone(atomic_write_bytes(target, b"new", ConflictPolicy.SKIP))
        self.assertEqual(target.read_bytes(), b"old")

    # {
    # 責務: [ test_overwrite_policy_replaces_content: OVERWRITE方針で内容を置き換えることを確認する ]
    # 処理: [ 既存ファイルを作り、OVERWRITEで書き込む ]
    # 引数: []
    # 戻り値: []
    # }
    def test_overwrite_policy_replaces_content(self):
        target = self.dir / "a.txt"
        target.write_bytes(b"old")
        ref = atomic_write_bytes(target, b"new", ConflictPolicy.OVERWRITE)
        self.assertEqual(target.read_bytes(), b"new")
        self.assertEqual(ref.state, ArtifactState.COMPLETE)

    # {
    # 責務: [ test_rename_and_version_policies_find_free_names: RENAME/VERSIONが空き名を選ぶことを確認する ]
    # 処理: [ 既存のa.txtとa (2).txtを作り、次の空き名を求める ]
    # 引数: []
    # 戻り値: []
    # }
    def test_rename_and_version_policies_find_free_names(self):
        target = self.dir / "a.txt"
        target.write_bytes(b"1")
        (self.dir / "a (2).txt").write_bytes(b"2")
        self.assertEqual(resolve_target(target, ConflictPolicy.RENAME), self.dir / "a (3).txt")
        self.assertEqual(resolve_target(target, ConflictPolicy.VERSION), self.dir / "a_v002.txt")

    # {
    # 責務: [ test_atomic_write_creates_file_and_no_temp_left: 正常時に完成名だけが残ることを確認する ]
    # 処理: [ 新規に書き込み、一時ファイルが残らないことを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_atomic_write_creates_file_and_no_temp_left(self):
        target = self.dir / "sub" / "out.json"
        ref = atomic_write_bytes(target, b'{"ok": true}', validate=validate_json)
        self.assertEqual(target.read_bytes(), b'{"ok": true}')
        self.assertEqual(ref.path, target)
        self.assertEqual(find_stale_temp_files(target.parent), [])

    # {
    # 責務: [ test_failed_validation_leaves_no_final_file: 検証失敗時に完成名も一時ファイルも残らないことを確認する ]
    # 処理: [ 不正なJSONをJSON検証付きで書き込み、例外と残存なしを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_failed_validation_leaves_no_final_file(self):
        target = self.dir / "bad.json"
        with self.assertRaises(ValueError):
            atomic_write_bytes(target, b"{not json", validate=validate_json)
        self.assertFalse(target.exists())
        self.assertEqual(find_stale_temp_files(self.dir), [])

    # {
    # 責務: [ test_same_source_and_target_is_rejected: 入力と出力先が同じ場合に書込みを拒否することを確認する ]
    # 処理: [ 同じpathをsourceとtargetに指定して例外を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_same_source_and_target_is_rejected(self):
        target = self.dir / "input.txt"
        target.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            atomic_write_bytes(target, b"new", ConflictPolicy.OVERWRITE, source=target)
        self.assertEqual(target.read_bytes(), b"keep")

    # {
    # 責務: [ test_stale_temp_files_are_detected_not_deleted: 残った一時ファイルを検出するが削除しないことを確認する ]
    # 処理: [ 一時名のファイルを置き、検出結果と存在を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_stale_temp_files_are_detected_not_deleted(self):
        stale = self.dir / f"{TEMP_PREFIX}abc.part"
        stale.write_bytes(b"partial")
        self.assertEqual(find_stale_temp_files(self.dir), [stale])
        self.assertTrue(stale.exists())

    # {
    # 責務: [ test_validate_nonempty_rejects_empty_file: 0バイトの出力を検出することを確認する ]
    # 処理: [ 空ファイルを作り、validate_nonemptyで例外を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_validate_nonempty_rejects_empty_file(self):
        empty = self.dir / "empty.bin"
        empty.write_bytes(b"")
        with self.assertRaises(ValueError):
            validate_nonempty(empty)

    # {
    # 責務: [ test_safe_stem_handles_reserved_and_invalid_names: 予約名・不正文字・日本語の扱いを確認する ]
    # 処理: [ 代表的な入力をsafe_stemへ渡し、結果を比較する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_safe_stem_handles_reserved_and_invalid_names(self):
        self.assertEqual(safe_stem("CON"), "_CON")
        self.assertEqual(safe_stem("a/b:c*d"), "a_b_c_d")
        self.assertEqual(safe_stem("キャラ画像 01"), "キャラ画像 01")
        self.assertEqual(safe_stem("name. "), "name")
        self.assertEqual(safe_stem(" . "), "artifact")


if __name__ == "__main__":
    unittest.main()
