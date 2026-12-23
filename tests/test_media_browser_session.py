from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from comfyui_support_tools.shared.contracts.media_event import MediaEvent
from comfyui_support_tools.shared.contracts.media_item import MediaItem
from comfyui_support_tools.applications.main_gui.process.processing.media_session import MediaSession


# {
# 責務: [ item: テスト用のメディア項目を指定の属性で組み立てる ]
# 処理: [ 1: 項目の属性を設定する, 2: MediaItem を組み立てて返す ]
# 引数: [ key: 識別子, name: 表示名, kind: 種類, collection: コレクション, size: サイズ, modified: 更新時刻 ]
# 戻り値: [ item: 組み立てた MediaItem ]
# }
def item(key, name, kind="image", collection="library", size=100, modified=1):
    return MediaItem(key, "/media/"+name, name, kind, collection, size, modified)


# {
# 責務: [ MediaSessionTests: メディア閲覧のセッションで、検索、並び替え、選択、古い走査、ページ分割を検証する ]
# フィールド: [ ]
# }
class MediaSessionTests(unittest.TestCase):
    # {
    # 責務: [ setUp: 各テストの前に空のメディアセッションを用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self):
        self.session = MediaSession()
        self.records = (item("a", "猫.PNG", collection="dataset", size=10, modified=3),
                        item("b", "Film.avi", kind="video", size=30, modified=2),
                        item("c", "Z-image.png", collection="generated", size=20))
        self.session.begin(1)
        self.session.accept((MediaEvent("batch", 1, self.records), MediaEvent("done", 1)))

    # {
    # 責務: [ test_unicode_case_search_and_type_collection_filters: Unicode の大文字小文字を無視した検索と種類・コレクションの絞り込みが働くことを確認する ]
    # 処理: [ 1: 項目を用意する, 2: 検索と絞り込みを行う, 3: 結果を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unicode_case_search_and_type_collection_filters(self):
        for section, text, expected in (("all", "猫", {"a"}), ("all", "FILM", {"b"}),
                                       ("images", "", {"a", "c"}), ("videos", "", {"b"}),
                                       ("dataset", "", {"a"}), ("generated", "", {"c"})):
            self.session.query(section, text, "name", False)
            self.assertEqual({r.id for r in self.session.page_items()}, expected)

    # {
    # 責務: [ test_size_modified_sort_and_direction: サイズと更新時刻による並び替えと向きが正しいことを確認する ]
    # 処理: [ 1: 項目を用意する, 2: サイズと更新時刻で並び替える, 3: 向きを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_size_modified_sort_and_direction(self):
        self.session.query("all", "", "size", True)
        self.assertEqual([r.id for r in self.session.page_items()], ["b", "c", "a"])
        self.session.query("all", "", "modified", False)
        self.assertEqual([r.id for r in self.session.page_items()], ["c", "b", "a"])

    # {
    # 責務: [ test_selection_is_unique_visible_and_immutable: 選択が一意で、表示中のものに限られ、不変であることを確認する ]
    # 処理: [ 1: 項目を選択する, 2: 重複や非表示の項目を試す, 3: 選択が変わらないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_selection_is_unique_visible_and_immutable(self):
        self.session.select(("a", "a", "b", "unknown"))
        self.assertEqual(self.session.selection(), self.records[:2])
        self.session.query("videos", "", "name", False)
        self.assertEqual(self.session.selection(), (self.records[1],))

    # {
    # 責務: [ test_selection_recent_and_session_favorites: 選択、最近使用、セッション内のお気に入りが正しく保たれることを確認する ]
    # 処理: [ 1: 選択を行う, 2: 最近使用とお気に入りを更新する, 3: 状態を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_selection_recent_and_session_favorites(self):
        self.session.select(("a", "c"))
        self.session.toggle_favorites()
        self.session.query("favorites", "", "name", False)
        self.assertEqual({r.id for r in self.session.page_items()}, {"a", "c"})
        self.session.toggle_favorites()
        self.assertEqual(self.session.page_items(), ())
        self.assertEqual(self.session.selection(), ())
        self.session.query("recent", "", "name", False)
        self.assertEqual({r.id for r in self.session.page_items()}, {"a", "c"})

    # {
    # 責務: [ test_stale_scan_cannot_replace_new_folder: 古い走査が新しいフォルダの内容を置き換えられないことを確認する ]
    # 処理: [ 1: 新しいフォルダを開く, 2: 古い走査の結果を届ける, 3: 新しい内容が残ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_stale_scan_cannot_replace_new_folder(self):
        self.session.begin(2)
        self.session.accept((MediaEvent("batch", 1, self.records), MediaEvent("done", 1)))
        self.assertEqual(self.session.page_items(), ())
        self.assertTrue(self.session.loading)
        self.session.accept((MediaEvent("error", 2, message="missing"),))
        self.assertFalse(self.session.loading)

    # {
    # 責務: [ test_ten_thousand_items_use_sixty_item_pages: 一万件の項目が六十件ずつのページに分かれることを確認する ]
    # 処理: [ 1: 一万件の項目を用意する, 2: ページを取得する, 3: 一ページあたり六十件であることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_ten_thousand_items_use_sixty_item_pages(self):
        records = tuple(item(str(i), f"{i:05}.png") for i in range(10_000))
        self.session.begin(2)
        self.session.accept((MediaEvent("batch", 2, records),))
        self.assertEqual(len(self.session.page_items()), 60)
        self.assertEqual(self.session.summary()["pages"], 167)
        self.session.select(("0", "1"))
        self.session.move_page(1)
        self.assertEqual(self.session.selection(), ())
        self.assertEqual(self.session.page_items()[0].id, "60")
        self.session.move_page(10000)
        self.assertEqual(len(self.session.page_items()), 40)
        self.session.move_page(-10000)
        self.assertEqual(self.session.page_items()[0].id, "0")

    # {
    # 責務: [ test_invalid_query_keeps_previous_state: 不正な検索条件では以前の状態が保たれることを確認する ]
    # 処理: [ 1: 有効な検索を行う, 2: 不正な検索を行う, 3: 以前の状態が残ることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_invalid_query_keeps_previous_state(self):
        before = self.session.page_items()
        with self.assertRaises(ValueError):
            self.session.query("bad", "", "name", False)
        with self.assertRaises(ValueError):
            self.session.query("all", "", "bad", False)
        self.assertEqual(self.session.page_items(), before)


if __name__ == "__main__":
    unittest.main()
