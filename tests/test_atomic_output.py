"""Tests for atomic output writes (Issue #441)."""

import errno
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from comfyui_support_tools.shared.atomic_output import (  # noqa: E402
    PARTIAL_MARKER,
    atomic_write_bytes,
)


# {
#   責務: [AtomicOutputTests: atomic_write_bytesの成功・上書き拒否・上書き許可・失敗時の後始末を検証する]
#   フィールド: []
#   処理: [一時ディレクトリ内で各書き出しパターンを実行し結果を確認する]
# }
class AtomicOutputTests(unittest.TestCase):
    # {
    #   責務: [setUp: テスト用の一時ディレクトリを用意する]
    #   処理: [1: 一時ディレクトリを作る, 2: 出力先のPathを作る]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    # {
    #   責務: [tearDown: テスト用の一時ディレクトリを削除する]
    #   処理: [1: 一時ディレクトリを破棄する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def tearDown(self):
        self._tmp.cleanup()

    # {
    #   責務: [test_success_writes_bytes_and_creates_parents: 親ディレクトリを作りながらバイト列が書かれることを検証する]
    #   処理: [1: 未作成の階層を含むパスへ書く, 2: 戻り値と内容を確認する, 3: 一時ファイルが残らないことを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_success_writes_bytes_and_creates_parents(self):
        target = self.dir / "a" / "b" / "out.bin"
        result = atomic_write_bytes(target, b"hello")
        self.assertEqual(result, target)
        self.assertEqual(target.read_bytes(), b"hello")
        self.assertEqual(self._temp_files(target.parent), [])

    # {
    #   責務: [test_refuses_overwrite_by_default: 既存ファイルがあると既定では上書きせず例外になることを検証する]
    #   処理: [1: 既存ファイルを作る, 2: overwriteなしで書く, 3: FileExistsErrorと内容不変を確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_refuses_overwrite_by_default(self):
        target = self.dir / "out.bin"
        target.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            atomic_write_bytes(target, b"new")
        self.assertEqual(target.read_bytes(), b"original")
        self.assertEqual(self._temp_files(self.dir), [])

    # {
    #   責務: [test_overwrite_true_replaces_existing: overwrite=Trueで既存ファイルが置き換わることを検証する]
    #   処理: [1: 既存ファイルを作る, 2: overwrite=Trueで書く, 3: 内容が新しい値になることを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_overwrite_true_replaces_existing(self):
        target = self.dir / "out.bin"
        target.write_bytes(b"original")
        atomic_write_bytes(target, b"new", overwrite=True)
        self.assertEqual(target.read_bytes(), b"new")
        self.assertEqual(self._temp_files(self.dir), [])

    # {
    #   責務: [test_failure_leaves_no_partial_target: 型違いの失敗で対象も一時ファイルも残らないことを検証する]
    #   処理: [1: str を data として渡す, 2: TypeErrorを確認する, 3: 対象と一時ファイルが無いことを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_failure_leaves_no_partial_target(self):
        target = self.dir / "sub" / "out.bin"
        with self.assertRaises(TypeError):
            atomic_write_bytes(target, "not bytes")  # type: ignore[arg-type]
        self.assertFalse(target.exists())
        self.assertEqual(self._temp_files(self.dir), [])

    # {
    #   責務: [test_failure_during_overwrite_keeps_original: 上書き中の失敗で既存ファイルが壊れないことを検証する]
    #   処理: [1: 既存ファイルを作る, 2: 型違いでoverwrite=True書きを失敗させる, 3: 元の内容と一時ファイル無しを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_failure_during_overwrite_keeps_original(self):
        target = self.dir / "out.bin"
        target.write_bytes(b"original")
        with self.assertRaises(TypeError):
            atomic_write_bytes(target, 123, overwrite=True)  # type: ignore[arg-type]
        self.assertEqual(target.read_bytes(), b"original")
        self.assertEqual(self._temp_files(self.dir), [])

    # {
    #   責務: [test_no_overwrite_when_target_created_after_check: 存在確認の後に別の書込みが宛先を作っても上書きしないことを検証する]
    #   処理: [1: 宛先が無い状態で存在確認を通す, 2: os.linkの直前に別の内容で宛先を作らせる, 3: FileExistsErrorと別の書込みの内容保持、一時ファイル無しを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_no_overwrite_when_target_created_after_check(self):
        target = self.dir / "out.bin"
        real_link = os.link

        # 存在確認の後に、別の書込みが宛先を作った状況を再現する
        # {
        #   責務: [racing_link: 別の書込みが宛先を作ってから実際のos.linkを呼ぶ]
        #   処理: [1: 宛先に別の内容を書く, 2: 実際のos.linkを呼ぶ（既存のため FileExistsError になる）]
        #   引数: [src: 一時ファイル, dst: 宛先, args/kwargs: os.linkへ渡す追加引数]
        #   戻り値: [None: 戻り値なし（実際のos.linkの結果は送出される）]
        # }
        def racing_link(src, dst, *args, **kwargs):
            Path(dst).write_bytes(b"racer")
            return real_link(src, dst, *args, **kwargs)

        with mock.patch.object(os, "link", side_effect=racing_link):
            with self.assertRaises(FileExistsError):
                atomic_write_bytes(target, b"new")
        self.assertEqual(target.read_bytes(), b"racer")
        self.assertEqual(self._temp_files(self.dir), [])

    # {
    #   責務: [test_no_link_failure_does_not_create_target: os.linkが使えない時に宛先を作らず例外になり、一時ファイルも残らないことを検証する]
    #   処理: [1: os.linkをEPERMのOSErrorにする, 2: 書き出しを試みてOSErrorを確認する, 3: 宛先が作られず一時ファイルも無いことを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_no_link_failure_does_not_create_target(self):
        target = self.dir / "out.bin"
        with mock.patch.object(os, "link", side_effect=OSError(errno.EPERM, "no link")):
            with self.assertRaises(OSError):
                atomic_write_bytes(target, b"no-link")
        self.assertFalse(target.exists())
        self.assertEqual(self._temp_files(self.dir), [])

    # {
    #   責務: [test_no_link_failure_keeps_racer_and_raises_oserror: os.link失敗時に別の書込みが作った宛先を触らず、OSErrorを送出することを検証する]
    #   処理: [1: os.linkの直前に別の内容で宛先を作らせてからOSErrorにする, 2: OSErrorと別の書込みの内容保持、一時ファイル無しを確認する]
    #   引数: [self: test case]
    #   戻り値: []
    # }
    def test_no_link_failure_keeps_racer_and_raises_oserror(self):
        target = self.dir / "out.bin"

        # linkが使えず失敗する直前に、別の書込みが宛先を作った状況を再現する
        # {
        #   責務: [racing_link: 別の書込みが宛先を作ってからlink非対応のOSErrorを出す]
        #   処理: [1: 宛先に別の内容を書く, 2: EPERMのOSErrorを送出する]
        #   引数: [src: 一時ファイル, dst: 宛先, args/kwargs: os.linkへ渡す追加引数（未使用）]
        #   戻り値: [None: 戻り値なし（常に例外を送出する）]
        # }
        def racing_link(src, dst, *args, **kwargs):
            Path(dst).write_bytes(b"racer")
            raise OSError(errno.EPERM, "no link")

        with mock.patch.object(os, "link", side_effect=racing_link):
            with self.assertRaises(OSError):
                atomic_write_bytes(target, b"new")
        self.assertEqual(target.read_bytes(), b"racer")
        self.assertEqual(self._temp_files(self.dir), [])

    # {
    #   責務: [_temp_files: ディレクトリ内に残った部分書き込みマーカー付きの一時ファイル一覧を返す]
    #   処理: [1: ディレクトリ内の名前を列挙する, 2: マーカーを含むものを抽出する]
    #   引数: [directory: 調べるディレクトリ]
    #   戻り値: [list: 残っている一時ファイル名の一覧]
    # }
    def _temp_files(self, directory):
        return [p.name for p in Path(directory).iterdir() if PARTIAL_MARKER in p.name]


if __name__ == "__main__":
    unittest.main()
