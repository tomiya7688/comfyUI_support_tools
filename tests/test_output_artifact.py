"""出力artifactの衝突解決、atomic書き込み、安全なファイル名のテスト。"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from comfyui_support_tools.shared import output_artifact
from comfyui_support_tools.shared.output_artifact import (
    ArtifactState,
    ConflictPolicy,
    atomic_write_bytes,
    resolve_conflict,
    safe_filename,
)


# {
# 責務: [ OutputArtifactTests: 衝突解決・atomic書き込み・safe_filenameの振る舞いを検証する ]
# フィールド: [ root: テスト用の一時directory ]
# 処理: [ 1: 一時ディレクトリを作る, 2: 各policyの結果を確認する, 3: 一時ファイルの残存が無いことを確認する ]
# }
class OutputArtifactTests(unittest.TestCase):
    # {
    # 責務: [ setUp: テストごとに専用の一時ディレクトリを用意する ]
    # 処理: [ 1: TemporaryDirectoryを開始する, 2: 終了時に削除を登録する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    # {
    # 責務: [ _leftover_temporaries: 指定directoryに残った一時ファイルを列挙する ]
    # 処理: [ 1: 名前が.tmpで終わるentryを集める ]
    # 引数: [ directory: 確認対象directory ]
    # 戻り値: [ names: 残存一時ファイル名のlist ]
    # }
    def _leftover_temporaries(self, directory: Path) -> list[str]:
        return sorted(p.name for p in directory.iterdir() if p.name.endswith(".tmp"))

    # {
    # 責務: [ test_resolve_conflict_returns_target_when_absent: 未存在pathはそのまま返すことを検証する ]
    # 処理: [ 1: 存在しないtargetを各policyで解決する, 2: targetがそのまま返ることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_resolve_conflict_returns_target_when_absent(self) -> None:
        target = self.root / "out.txt"
        for policy in ConflictPolicy:
            with self.subTest(policy=policy):
                self.assertEqual(resolve_conflict(target, policy), target.absolute())

    # {
    # 責務: [ test_resolve_conflict_fail_raises: FAIL policyで衝突時に例外を送出することを検証する ]
    # 処理: [ 1: 既存fileを作る, 2: FAILで解決しFileExistsErrorを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_resolve_conflict_fail_raises(self) -> None:
        target = self.root / "out.txt"
        target.write_bytes(b"old")
        with self.assertRaises(FileExistsError):
            resolve_conflict(target, ConflictPolicy.FAIL)

    # {
    # 責務: [ test_resolve_conflict_skip_returns_none: SKIP policyで衝突時にNoneを返すことを検証する ]
    # 処理: [ 1: 既存fileを作る, 2: SKIPで解決しNoneを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_resolve_conflict_skip_returns_none(self) -> None:
        target = self.root / "out.txt"
        target.write_bytes(b"old")
        self.assertIsNone(resolve_conflict(target, ConflictPolicy.SKIP))

    # {
    # 責務: [ test_resolve_conflict_overwrite_returns_target: OVERWRITE policyで同じtargetを返すことを検証する ]
    # 処理: [ 1: 既存fileを作る, 2: OVERWRITEで解決しtargetを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_resolve_conflict_overwrite_returns_target(self) -> None:
        target = self.root / "out.txt"
        target.write_bytes(b"old")
        self.assertEqual(resolve_conflict(target, ConflictPolicy.OVERWRITE), target.absolute())

    # {
    # 責務: [ test_resolve_conflict_rename_uses_numbered_suffix: RENAME policyが連番suffixを選ぶことを検証する ]
    # 処理: [ 1: targetと(1)を既存にする, 2: RENAMEで解決し(2)を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_resolve_conflict_rename_uses_numbered_suffix(self) -> None:
        target = self.root / "out.txt"
        target.write_bytes(b"old")
        (self.root / "out (1).txt").write_bytes(b"old1")
        resolved = resolve_conflict(target, ConflictPolicy.RENAME)
        self.assertEqual(resolved, (self.root / "out (2).txt").absolute())

    # {
    # 責務: [ test_resolve_conflict_versioned_uses_v_suffix: VERSIONED policyがvNNN suffixを選ぶことを検証する ]
    # 処理: [ 1: targetを既存にする, 2: VERSIONEDで解決し.v001を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_resolve_conflict_versioned_uses_v_suffix(self) -> None:
        target = self.root / "out.txt"
        target.write_bytes(b"old")
        resolved = resolve_conflict(target, ConflictPolicy.VERSIONED)
        self.assertEqual(resolved, (self.root / "out.v001.txt").absolute())

    # {
    # 責務: [ test_resolve_conflict_rejects_source_collision: 入力pathと同じ出力先を拒否することを検証する ]
    # 処理: [ 1: targetを入力sourceに指定する, 2: ValueErrorを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_resolve_conflict_rejects_source_collision(self) -> None:
        target = self.root / "out.txt"
        with self.assertRaises(ValueError):
            resolve_conflict(target, ConflictPolicy.RENAME, source_paths=[target])

    # {
    # 責務: [ test_atomic_write_writes_new_file: 衝突が無い時に内容を書き込み一時ファイルを残さないことを検証する ]
    # 処理: [ 1: 新規targetへatomic書き込みする, 2: 内容と状態を確認する, 3: 一時ファイルが0件であることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_atomic_write_writes_new_file(self) -> None:
        target = self.root / "new.bin"
        artifact = atomic_write_bytes(target, b"payload", policy=ConflictPolicy.RENAME)
        self.assertIsNotNone(artifact)
        self.assertEqual(artifact.target, target.absolute())
        self.assertEqual(artifact.state, ArtifactState.COMPLETE)
        self.assertEqual(target.read_bytes(), b"payload")
        self.assertEqual(self._leftover_temporaries(self.root), [])

    # {
    # 責務: [ test_atomic_write_rename_race_leaves_no_temporary: RENAMEの名前衝突時に一時ファイルが残らないことを検証する ]
    # 処理: [ 1: link直前に競合fileを作るpatchを入れる, 2: RENAMEで書き込む, 3: (1)へ書かれ元fileが保持されることを確認する, 4: tmp残存が0件であることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_atomic_write_rename_race_leaves_no_temporary(self) -> None:
        target = self.root / "report.txt"
        real_link = os.link
        raced = {"done": False}

        # {
        # 責務: [ racing_link: os.link直前に競合fileを作り実linkへ委譲する ]
        # 処理: [ 1: 初回のみdstへ競合fileを書く, 2: 実os.linkを呼ぶ ]
        # 引数: [ src: link元path, dst: link先path ]
        # 戻り値: [ 実os.linkの戻り値 ]
        # }
        def racing_link(src, dst, *args, **kwargs):
            if not raced["done"]:
                raced["done"] = True
                Path(dst).write_bytes(b"other")
            return real_link(src, dst, *args, **kwargs)

        with mock.patch.object(output_artifact.os, "link", side_effect=racing_link):
            artifact = atomic_write_bytes(target, b"new", policy=ConflictPolicy.RENAME)

        self.assertTrue(raced["done"])
        self.assertEqual(artifact.target, (self.root / "report (1).txt").absolute())
        self.assertEqual(target.read_bytes(), b"other")
        self.assertEqual((self.root / "report (1).txt").read_bytes(), b"new")
        self.assertEqual(self._leftover_temporaries(self.root), [])

    # {
    # 責務: [ test_atomic_write_versioned_race_leaves_no_temporary: VERSIONEDの名前衝突時に一時ファイルが残らないことを検証する ]
    # 処理: [ 1: link直前に競合fileを作るpatchを入れる, 2: VERSIONEDで書き込む, 3: .v001へ書かれることを確認する, 4: tmp残存が0件であることを確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_atomic_write_versioned_race_leaves_no_temporary(self) -> None:
        target = self.root / "data.json"
        real_link = os.link
        raced = {"done": False}

        # {
        # 責務: [ racing_link: os.link直前に競合fileを作り実linkへ委譲する ]
        # 処理: [ 1: 初回のみdstへ競合fileを書く, 2: 実os.linkを呼ぶ ]
        # 引数: [ src: link元path, dst: link先path ]
        # 戻り値: [ 実os.linkの戻り値 ]
        # }
        def racing_link(src, dst, *args, **kwargs):
            if not raced["done"]:
                raced["done"] = True
                Path(dst).write_bytes(b"other")
            return real_link(src, dst, *args, **kwargs)

        with mock.patch.object(output_artifact.os, "link", side_effect=racing_link):
            artifact = atomic_write_bytes(target, b"new", policy=ConflictPolicy.VERSIONED)

        self.assertEqual(artifact.target, (self.root / "data.v001.json").absolute())
        self.assertEqual((self.root / "data.v001.json").read_bytes(), b"new")
        self.assertEqual(self._leftover_temporaries(self.root), [])

    # {
    # 責務: [ test_atomic_write_fail_policy_cleans_temporary: FAIL衝突時に例外と一時ファイル削除が行われることを検証する ]
    # 処理: [ 1: 既存targetを作る, 2: FAILで書き込みFileExistsErrorを確認する, 3: 既存内容と一時ファイル0件を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_atomic_write_fail_policy_cleans_temporary(self) -> None:
        target = self.root / "keep.txt"
        target.write_bytes(b"old")
        with self.assertRaises(FileExistsError):
            atomic_write_bytes(target, b"new", policy=ConflictPolicy.FAIL)
        self.assertEqual(target.read_bytes(), b"old")
        self.assertEqual(self._leftover_temporaries(self.root), [])

    # {
    # 責務: [ test_atomic_write_skip_policy_returns_none: SKIP衝突時にNoneを返し一時ファイルを残さないことを検証する ]
    # 処理: [ 1: 既存targetを作る, 2: SKIPで書き込み、Noneを確認する, 3: 既存内容と一時ファイル0件を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_atomic_write_skip_policy_returns_none(self) -> None:
        target = self.root / "skip.txt"
        target.write_bytes(b"old")
        self.assertIsNone(atomic_write_bytes(target, b"new", policy=ConflictPolicy.SKIP))
        self.assertEqual(target.read_bytes(), b"old")
        self.assertEqual(self._leftover_temporaries(self.root), [])

    # {
    # 責務: [ test_atomic_write_overwrite_replaces_content: OVERWRITEで既存fileを置換することを検証する ]
    # 処理: [ 1: 既存targetを作る, 2: OVERWRITEで書き込む, 3: 新内容と一時ファイル0件を確認する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_atomic_write_overwrite_replaces_content(self) -> None:
        target = self.root / "over.txt"
        target.write_bytes(b"old")
        atomic_write_bytes(target, b"new", policy=ConflictPolicy.OVERWRITE)
        self.assertEqual(target.read_bytes(), b"new")
        self.assertEqual(self._leftover_temporaries(self.root), [])

    # {
    # 責務: [ test_safe_filename_basic: 安全なstem変換の基本動作を検証する ]
    # 処理: [ 1: 通常名を確認する, 2: 予約文字を置換する, 3: 空名をartifactにする, 4: 予約名を回避する ]
    # 引数: [ なし ]
    # 戻り値: [ None ]
    # }
    def test_safe_filename_basic(self) -> None:
        self.assertEqual(safe_filename("plain_name"), "plain_name")
        self.assertEqual(safe_filename('a<b>c:"d"/e\\f|g?h*i'), "a_b_c__d__e_f_g_h_i")
        self.assertEqual(safe_filename("ctrl\x01char"), "ctrl_char")
        self.assertEqual(safe_filename("  . "), "artifact")
        self.assertEqual(safe_filename("CON"), "_CON")
        self.assertEqual(safe_filename("lpt1.txt"), "_lpt1.txt")
        # NFD(濁点分解)はNFCへ正規化される
        self.assertEqual(safe_filename("\u304b\u3099"), "\u304c")


if __name__ == "__main__":
    unittest.main()
