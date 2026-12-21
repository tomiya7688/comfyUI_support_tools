import dataclasses
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from PIL import Image
from comfyui_support_tools.applications.main_gui.data.processing import media_io, media_scan
from comfyui_support_tools.applications.main_gui.data.processing.media_preview_reader import MediaPreviewReader
from comfyui_support_tools.entrypoints.media_smoke import create_samples


# {
# 責務: [ collect: フォルダを走査してメディア一覧を収集し、キャンセル時は結果を公開しない補助関数を行う ]
# 処理: [ 1: フォルダを再帰的に走査する, 2: キャンセルを確認する, 3: 収集結果を返す ]
# 引数: [ folder: 走査するフォルダ, collection: 対象のコレクション, cancel: キャンセル要求 ]
# 戻り値: [ result: 収集したメディア一覧 ]
# }
def collect(folder, collection="library", cancel=None):
    events = []
    media_scan.scan_folder(str(folder), collection, 1, cancel or threading.Event(), events.append)
    return tuple(item for event in events for item in event.items), events


# {
# 責務: [ MediaDataTests: メディアの走査、識別、キャッシュ、プレビュー、エラー処理を検証する ]
# フィールド: [ ]
# }
class MediaDataTests(unittest.TestCase):
    # {
    # 責務: [ setUp: 各テストの前に一時ディレクトリとメディアファイルを用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "日本語 dir"
        create_samples(self.root)

    # {
    # 責務: [ test_recursive_scan_and_supported_suffixes: 再帰的な走査で対応する拡張子のファイルだけが見つかることを確認する ]
    # 処理: [ 1: 入れ子のフォルダを作る, 2: 走査する, 3: 対応拡張子のファイルのみ含まれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_recursive_scan_and_supported_suffixes(self):
        nested = self.root / "nested"
        nested.mkdir()
        Image.new("RGB", (10, 10)).save(nested / "extra.PNG")
        (nested / "notes.txt").write_text("not media")
        items, events = collect(self.root, "dataset")
        self.assertEqual(len(items), 5)
        self.assertEqual({item.collection for item in items}, {"dataset"})
        self.assertEqual({item.kind for item in items}, {"image", "video"})
        self.assertEqual(events[-1].kind, "done")
        self.assertTrue(all(Path(item.path).is_absolute() for item in items))

    # {
    # 責務: [ test_stable_identity_across_scans_and_collection_changes: 走査やコレクションの変更をまたいでもメディアの ID が安定していることを確認する ]
    # 処理: [ 1: 走査を二回行う, 2: コレクションを変更する, 3: ID が変わらないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_stable_identity_across_scans_and_collection_changes(self):
        first, _ = collect(self.root)
        second, _ = collect(self.root, "generated")
        self.assertEqual({item.path: item.id for item in first}, {item.path: item.id for item in second})
        with self.assertRaises(dataclasses.FrozenInstanceError):
            first[0].name = "modified"

    # {
    # 責務: [ test_invalid_root_and_classification_are_errors: 不正な根と分類不能なファイルがエラーとして扱われることを確認する ]
    # 処理: [ 1: 存在しない根を指定する, 2: 分類不能なファイルを用意する, 3: エラーになることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_invalid_root_and_classification_are_errors(self):
        for folder, collection in ((self.root / "absent", "library"), (self.root, "bad"), ("", "library")):
            items, events = collect(folder, collection)
            self.assertEqual(items, ())
            self.assertEqual(events[-1].kind, "error")

    # {
    # 責務: [ test_cancelled_scan_publishes_nothing: キャンセルされた走査は結果を公開しないことを確認する ]
    # 処理: [ 1: 走査を開始する, 2: 途中でキャンセルする, 3: 結果が公開されないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_cancelled_scan_publishes_nothing(self):
        cancel = threading.Event()
        cancel.set()
        items, events = collect(self.root, cancel=cancel)
        self.assertEqual((items, events), ((), []))

    # {
    # 責務: [ test_scan_has_explicit_count_limit: 走査には明示的な件数上限があることを確認する ]
    # 処理: [ 1: 上限を超える件数のファイルを用意する, 2: 上限で打ち切られることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_scan_has_explicit_count_limit(self):
        with mock.patch.object(media_scan, "MAX_ITEMS", 2):
            items, events = collect(self.root)
        self.assertEqual(len(items), 2)
        self.assertIn("上限", events[-1].message)

    # {
    # 責務: [ test_symlinks_are_not_followed_without_needing_symlink_privileges: シンボリックリンクを辿らず、特別な権限を要求しないことを確認する ]
    # 処理: [ 1: リンクを含むフォルダを用意する, 2: 走査する, 3: リンク先が辿られないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_symlinks_are_not_followed_without_needing_symlink_privileges(self):
        entry = mock.Mock()
        entry.is_symlink.return_value = True
        context = mock.MagicMock()
        context.__enter__.return_value = iter([entry])
        with mock.patch.object(media_scan.os, "scandir", return_value=context):
            items, _ = collect(self.root)
        self.assertEqual(items, ())
        entry.is_dir.assert_not_called()

    # {
    # 責務: [ test_permission_errors_are_counted_and_do_not_abort_browser: 権限エラーが数えられ、ブラウザ全体の処理は中断されないことを確認する ]
    # 処理: [ 1: 読めないファイルを用意する, 2: 走査する, 3: エラー件数が数えられ処理が続くことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_permission_errors_are_counted_and_do_not_abort_browser(self):
        with mock.patch.object(media_scan.os, "scandir", side_effect=PermissionError("denied")):
            items, events = collect(self.root)
        self.assertEqual(items, ())
        self.assertEqual(events[-1].kind, "done")
        self.assertIn("読み取れない", events[-1].message)

    # {
    # 責務: [ test_image_thumbnail_and_corrupt_file: 画像のサムネイルが作られ、壊れたファイルは安全に扱われることを確認する ]
    # 処理: [ 1: 正常な画像と壊れた画像を用意する, 2: サムネイルを作る, 3: 壊れたファイルが安全に扱われることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_image_thumbnail_and_corrupt_file(self):
        items, _ = collect(self.root)
        reader = MediaPreviewReader()
        item = next(item for item in items if item.name == "画像 sample.png")
        result = reader.read(item, 128)
        self.assertFalse(result.error)
        self.assertEqual((result.width, result.height), (160, 100))
        with Image.open(BytesIO(result.png)) as image:
            self.assertLessEqual(max(image.size), 128)
        broken = next(item for item in items if item.name == "broken.png")
        self.assertTrue(reader.read(broken, 128).error)

    # {
    # 責務: [ test_video_decode_and_position_preview: 動画の復号と再生位置のプレビューが作られることを確認する ]
    # 処理: [ 1: 動画ファイルを用意する, 2: 位置を指定してプレビューを作る, 3: プレビューを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_video_decode_and_position_preview(self):
        item = next(item for item in collect(self.root)[0] if item.kind == "video")
        reader = MediaPreviewReader()
        first, last = reader.read(item, 128), reader.read(item, 480, 1.0)
        self.assertFalse(first.error, first.error)
        self.assertFalse(last.error, last.error)
        self.assertEqual((first.width, first.height), (64, 48))
        self.assertAlmostEqual(first.duration, 1.0, places=1)
        self.assertNotEqual(first.png, last.png)

    # {
    # 責務: [ test_cache_hit_invalidation_and_size_bounds: キャッシュのヒット、無効化、サイズ上限が正しく働くことを確認する ]
    # 処理: [ 1: キャッシュを作る, 2: 同じ要求でヒットを確認する, 3: ファイル変更で無効化されサイズ上限が守られることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_cache_hit_invalidation_and_size_bounds(self):
        item = next(item for item in collect(self.root)[0] if item.name == "画像 sample.png")
        reader = MediaPreviewReader(max_entries=1, max_bytes=100_000)
        first = reader.read(item, 128)
        self.assertIs(reader.read(item, 128), first)
        Image.new("RGB", (25, 30)).save(item.path)
        second = reader.read(item, 128)
        self.assertNotEqual(first.png, second.png)
        self.assertEqual(second.width, 25)
        self.assertLessEqual(len(reader.cache), 1)
        limited = MediaPreviewReader(max_bytes=1)
        limited.read(item, 128)
        self.assertEqual(limited.cache_bytes, 0)
        Path(item.path).unlink()
        self.assertTrue(reader.read(item, 128).error)

    # {
    # 責務: [ test_exif_orientation_and_pixel_limit: EXIF の向きが反映され、画素数の上限が守られることを確認する ]
    # 処理: [ 1: 向き情報付きの画像を用意する, 2: 読み込んで向きを確認する, 3: 画素数の上限を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_exif_orientation_and_pixel_limit(self):
        path = self.root / "rotation.jpg"
        exif = Image.Exif()
        exif[274] = 6
        Image.new("RGB", (80, 40)).save(path, exif=exif)
        item = next(item for item in collect(self.root)[0] if item.name == path.name)
        result = MediaPreviewReader().read(item, 128)
        self.assertEqual((result.width, result.height), (40, 80))
        from comfyui_support_tools.applications.main_gui.data.processing import media_preview_reader
        with mock.patch.object(media_preview_reader, "MAX_PIXELS", 100):
            self.assertTrue(MediaPreviewReader().read(item, 128).error)

    # {
    # 責務: [ test_preview_validation_fails_safely: プレビューの入力検証が安全に失敗することを確認する ]
    # 処理: [ 1: 不正なプレビュー指定を試す, 2: 安全に失敗することを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_preview_validation_fails_safely(self):
        item = collect(self.root)[0][0]
        reader = MediaPreviewReader()
        for edge, fraction in ((100000, 0), (128, float("nan")), (128, -1)):
            self.assertTrue(reader.read(item, edge, fraction).error)


# {
# 責務: [ MediaWorkerTests: メディアの非同期読込、最新のみの差し替え、停止、待ち行列の上限を検証する ]
# フィールド: [ ]
# }
class MediaWorkerTests(unittest.TestCase):
    # {
    # 責務: [ test_load_is_async_replacement_is_latest_only_and_shutdown_works: 非同期の読込は最新の要求だけが反映され、停止できることを確認する ]
    # 処理: [ 1: 読込を二回要求する, 2: 最新の結果だけが反映されることを確認する, 3: 停止できることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_load_is_async_replacement_is_latest_only_and_shutdown_works(self):
        io = media_io.MediaIO()
        entered, release = threading.Event(), threading.Event()
        seen = []
        # {
        # 責務: [ scan: 非同期読込テスト用に、フォルダを走査して結果を通知する ]
        # 処理: [ 1: folder: 走査するフォルダ, 2: collection: 対象のコレクション, 3: token: 世代トークン, 4: cancel: キャンセル要求, 5: emit: 結果を通知する関数 ]
        # 引数: [ ]
        # 戻り値: [ ]
        # }
        def scan(folder, collection, token, cancel, emit):
            seen.append(folder)
            entered.set()
            release.wait(3)
        try:
            with mock.patch.object(media_io, "scan_folder", side_effect=scan):
                io.scan("first", "library")
                self.assertTrue(entered.wait(2))
                for i in range(10):
                    io.scan(str(i), "library")
                release.set()
                deadline = time.monotonic()+3
                while len(seen) < 2 and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertEqual(seen, ["first", "9"])
                self.assertEqual(len(io._threads), 2)
        finally:
            release.set()
            io.close()
            for worker in io._threads:
                worker.join(3)
                self.assertFalse(worker.is_alive())
        with self.assertRaises(RuntimeError):
            io.scan("after-close", "library")

    # {
    # 責務: [ test_worker_queues_and_pending_decode_are_bounded: ワーカーの待ち行列と復号待ちが上限で制限されることを確認する ]
    # 処理: [ 1: 上限を超える要求を投入する, 2: 待ち行列の件数が上限以内であることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_worker_queues_and_pending_decode_are_bounded(self):
        io = media_io.MediaIO()
        with mock.patch.object(io, "_start_workers"):
            io.thumbnails(1, tuple(range(10_000)))
        self.assertEqual(len(io._thumbnails), 60)
        self.assertEqual(io._scan_events.maxsize, 8)
        self.assertEqual(io._preview_events.maxsize, 72)
        io.close()


if __name__ == "__main__":
    unittest.main()
