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

    # {
    # 責務: [ test_safe_stem_never_returns_reserved_name_after_truncation: 切り詰めで予約名になる語幹を避けることを確認する ]
    # 処理: [ 1: 切り詰めるとCONやCOM1になる入力を渡す, 2: 返り値が予約名にならず、上限バイト数以内であることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_safe_stem_never_returns_reserved_name_after_truncation(self):
        for name, limit in (("CONcept", 3), ("COM10", 4)):
            stem = safe_stem(name, max_bytes=limit)
            self.assertNotIn(stem.split(".")[0].upper(), {"CON", "COM1"})
            self.assertLessEqual(len(stem.encode("utf-8")), limit)
        self.assertEqual(safe_stem("CONcept", max_bytes=3), "_CO")

    # {
    # 責務: [ test_long_japanese_name_fits_filesystem_limit: 日本語の長い名前をバイト数で切り、書き込めることを確認する ]
    # 処理: [ 1: 画を120文字並べた名前を作る, 2: safe_stemで語幹を作る, 3: 拡張子を付けて書き込み、語幹のバイト数を確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_long_japanese_name_fits_filesystem_limit(self):
        stem = safe_stem("画" * 120)
        self.assertLessEqual(len(stem.encode("utf-8")), 120)
        ref = atomic_write_bytes(self.dir / f"{stem}.png", b"img", ConflictPolicy.FAIL)
        self.assertEqual(ref.path.read_bytes(), b"img")

    # {
    # 責務: [ test_fail_publication_does_not_replace_writer_created_after_check: 存在確認後に別書込みが入ってもFAILで置き換えないことを確認する ]
    # 処理: [ 検証中に別の書込みが同名ファイルを作る状況を再現し、FAILで例外になり内容が保持されることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_fail_publication_does_not_replace_writer_created_after_check(self):
        target = self.dir / "race.txt"

        # {
        # 責務: [ other_writer_wins: 検証中に別の書込みが同名ファイルを作る状況を再現する ]
        # 処理: [ 同名のtargetへ別内容を書く ]
        # 引数: [ temp: 検証中の一時ファイル（未使用） ]
        # 戻り値: []
        # 副作用: [ targetを作成する ]
        # }
        def other_writer_wins(temp: Path) -> None:
            target.write_bytes(b"other writer")

        with self.assertRaises(FileExistsError):
            atomic_write_bytes(target, b"mine", ConflictPolicy.FAIL, validate=other_writer_wins)
        self.assertEqual(target.read_bytes(), b"other writer")
        self.assertEqual(find_stale_temp_files(self.dir), [])

    # {
    # 責務: [ test_skip_publication_keeps_writer_created_after_check: SKIPで先に作られた同名ファイルを保持することを確認する ]
    # 処理: [ 検証中に別の書込みが同名ファイルを作る状況を再現し、SKIPでNoneになり内容が保持されることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_skip_publication_keeps_writer_created_after_check(self):
        target = self.dir / "race.txt"

        # {
        # 責務: [ other_writer_wins: 検証中に別の書込みが同名ファイルを作る状況を再現する ]
        # 処理: [ 同名のtargetへ別内容を書く ]
        # 引数: [ temp: 検証中の一時ファイル（未使用） ]
        # 戻り値: []
        # 副作用: [ targetを作成する ]
        # }
        def other_writer_wins(temp: Path) -> None:
            target.write_bytes(b"other writer")

        self.assertIsNone(
            atomic_write_bytes(target, b"mine", ConflictPolicy.SKIP, validate=other_writer_wins)
        )
        self.assertEqual(target.read_bytes(), b"other writer")

    # {
    # 責務: [ test_rename_publication_moves_to_next_free_name_after_race: RENAMEで競合時に次の空き名へ公開することを確認する ]
    # 処理: [ 検証中に同名ファイルが作られる状況を再現し、a (2).txtへ公開されることを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_rename_publication_moves_to_next_free_name_after_race(self):
        target = self.dir / "race.txt"

        # {
        # 責務: [ other_writer_wins: 検証中に別の書込みが同名ファイルを作る状況を再現する ]
        # 処理: [ 同名のtargetへ別内容を書く ]
        # 引数: [ temp: 検証中の一時ファイル（未使用） ]
        # 戻り値: []
        # 副作用: [ targetを作成する ]
        # }
        def other_writer_wins(temp: Path) -> None:
            target.write_bytes(b"other writer")

        ref = atomic_write_bytes(target, b"mine", ConflictPolicy.RENAME, validate=other_writer_wins)
        self.assertEqual(ref.path, self.dir / "race (2).txt")
        self.assertEqual(ref.path.read_bytes(), b"mine")
        self.assertEqual(target.read_bytes(), b"other writer")

    # {
    # 責務: [ test_publication_fails_explicitly_without_hard_links: ハードリンク非対応では、完成名を作らずに明示的に失敗することを確認する ]
    # 処理: [ 1: os.linkをEOPNOTSUPPで失敗させる, 2: FAILの書込みがOSErrorになることを確認する, 3: 完成名も一時ファイルも残らないことを確認する, 4: OVERWRITEは従来どおり成功することを確認する ]
    # 引数: []
    # 戻り値: []
    # }
    def test_publication_fails_explicitly_without_hard_links(self):
        import errno
        from unittest import mock

        from comfyui_support_tools.shared import artifact_io

        # {
        # 責務: [ unsupported: ハードリンク非対応のファイルシステムを再現する ]
        # 処理: [ 常にEOPNOTSUPPのOSErrorを送出する ]
        # 引数: [ src: 元のパス, dst: 先のパス, args: 追加の位置引数, kwargs: 追加のキーワード引数 ]
        # 戻り値: []
        # エラー: [ OSError: 常に送出する ]
        # }
        def unsupported(src, dst, *args, **kwargs):
            raise OSError(errno.EOPNOTSUPP, "hard links not supported")

        with mock.patch.object(artifact_io.os, "link", side_effect=unsupported):
            with self.assertRaises(OSError):
                atomic_write_bytes(self.dir / "exfat.txt", b"data", ConflictPolicy.FAIL)
            self.assertFalse((self.dir / "exfat.txt").exists())
            self.assertEqual(find_stale_temp_files(self.dir), [])
            ref = atomic_write_bytes(self.dir / "exfat.txt", b"data", ConflictPolicy.OVERWRITE)
            self.assertEqual(ref.path.read_bytes(), b"data")


if __name__ == "__main__":
    unittest.main()
