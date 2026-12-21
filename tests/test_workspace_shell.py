"""Offline navigation, real Tk layout, and legacy-bridge regression tests."""
import ast
import importlib.util
import os
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from comfyui_support_tools.applications.main_gui.process.processing.navigation_processing import NavigationProcessing, SECTIONS
from comfyui_support_tools.applications.main_gui.ui.processing.library_panel import LABELS
from comfyui_support_tools.applications.main_gui.ui.processing.shell_window import ShellWindow
from comfyui_support_tools.entrypoints.workspace import create_navigation
from comfyui_support_tools.shared.contracts.tool_entry import ToolEntry
from scripts.tab_catalog import TAB_CATALOG, tab_index

TOOLS = (ToolEntry("tag", "Folder Tagger", "Tag"), ToolEntry("video", "動画変換", "Video"))


# {
# 責務: [ NavigationTests: ワークスペースのナビゲーションにおける一覧、検索、最近使用、履歴上限、カタログ整合を検証する ]
# フィールド: [ ]
# }
class NavigationTests(unittest.TestCase):
    # {
    # 責務: [ setUp: 各テストの前にナビゲーション状態とカタログを用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self):
        self.nav = create_navigation(TOOLS)

    # {
    # 責務: [ test_all_sections_and_categories_are_available: すべてのセクションとカテゴリがナビゲーションで利用できることを確認する ]
    # 処理: [ 1: セクションとカテゴリの一覧を取得する, 2: 期待する項目が含まれることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_all_sections_and_categories_are_available(self):
        self.assertEqual(tuple(LABELS), SECTIONS)
        self.assertEqual(self.nav.categories(), ("Tag", "Video"))
        for section in SECTIONS:
            self.nav.select_section(section)

    # {
    # 責務: [ test_search_is_case_insensitive_and_handles_japanese: 検索が大文字小文字を区別せず、日本語の語句でも一致することを確認する ]
    # 処理: [ 1: 英字の大文字小文字違いで検索する, 2: 日本語の語句で検索する, 3: 一致した項目を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_search_is_case_insensitive_and_handles_japanese(self):
        self.assertEqual(self.nav.filter_tools("  TAGGER  ", ""), (TOOLS[0],))
        self.assertEqual(self.nav.filter_tools("動画", "Video"), (TOOLS[1],))
        self.assertEqual(self.nav.filter_tools("tagger", "Video"), ())

    # {
    # 責務: [ test_recent_tools_are_unique_and_newest_first: 最近使用したツールが重複なしで新しい順に並ぶことを確認する ]
    # 処理: [ 1: ツールを順に開く, 2: 同じツールを再度開く, 3: 最近使用の並びを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_recent_tools_are_unique_and_newest_first(self):
        self.assertEqual(self.nav.select_section("recent"), ())
        self.nav.request_open("tag")
        self.nav.request_open("video")
        self.nav.request_open("tag")
        self.assertEqual(self.nav.visible_tools(), TOOLS)

    # {
    # 責務: [ test_history_is_bounded: 履歴が上限件数を超えて増えないことを確認する ]
    # 処理: [ 1: 上限を超える件数の操作を行う, 2: 履歴の件数が上限以内であることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_history_is_bounded(self):
        entries = tuple(ToolEntry(str(i), str(i), "Test") for i in range(20))
        nav = create_navigation(entries)
        for item in entries:
            nav.request_open(item.id)
        self.assertEqual(len(nav.select_section("recent")), 12)
        self.assertEqual(nav.visible_tools()[0].id, "19")

    # {
    # 責務: [ test_unknown_values_fail_without_mutating_state: 未知の値では失敗し、状態が変化しないことを確認する ]
    # 処理: [ 1: 未知のセクションや ID を指定する, 2: 失敗することを確認する, 3: 状態が変わらないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unknown_values_fail_without_mutating_state(self):
        for method, args in ((self.nav.select_section, ("unknown",)),
                             (self.nav.filter_tools, ("tagger", "unknown")),
                             (self.nav.request_open, ("unknown",))):
            with self.assertRaises(ValueError):
                method(*args)
        self.assertEqual(self.nav.visible_tools(), TOOLS)

    # {
    # 責務: [ test_duplicate_ids_rejected_and_empty_catalog_supported: ID の重複は拒否され、空のカタログも扱えることを確認する ]
    # 処理: [ 1: 重複 ID のカタログを作成して拒否されることを確認する, 2: 空のカタログを作成して扱えることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_duplicate_ids_rejected_and_empty_catalog_supported(self):
        with self.assertRaises(ValueError):
            NavigationProcessing((TOOLS[0], TOOLS[0]))
        nav = create_navigation(())
        self.assertEqual(nav.categories(), ())
        self.assertEqual(nav.visible_tools(), ())

    # {
    # 責務: [ test_legacy_catalog_identifiers_resolve: 旧形式のカタログ ID が現在の ID として解決されることを確認する ]
    # 処理: [ 1: 旧形式の ID を指定する, 2: 現在の ID に解決されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_legacy_catalog_identifiers_resolve(self):
        self.assertEqual(len({item[0] for item in TAB_CATALOG}), len(TAB_CATALOG))
        for index, item in enumerate(TAB_CATALOG):
            self.assertEqual(tab_index(item[0]), index)
        with self.assertRaises(ValueError):
            tab_index("not-a-tool")


# {
# 責務: [ CatalogParityTests: 新しいカタログが旧タブの順序と内容に一致することを検証する ]
# フィールド: [ ]
# }
class CatalogParityTests(unittest.TestCase):
    # {
    # 責務: [ test_catalog_matches_every_legacy_tab_in_order: カタログが旧タブのすべてを同じ順序で含むことを確認する ]
    # 処理: [ 1: 旧タブの一覧を取得する, 2: カタログの順序と比較する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_catalog_matches_every_legacy_tab_in_order(self):
        # Read source without importing legacy backends or opening their windows.
        tree = ast.parse((ROOT / "scripts/app.py").read_text(encoding="utf-8"))
        lists = [node.value for node in ast.walk(tree) if isinstance(node, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == "tab_titles" for t in node.targets)]
        self.assertEqual(len(lists), 1)
        self.assertEqual(tuple(item.elts[1].id for item in lists[0].elts),
                         tuple(item[0] for item in TAB_CATALOG))


# {
# 責務: [ ShellGuiTests: ワークスペースシェルの GUI 表示、選択、折りたたみ、ウィンドウ操作を検証する ]
# フィールド: [ ]
# }
class ShellGuiTests(unittest.TestCase):
    # {
    # 責務: [ setUpClass: GUI テスト全体で使う Tk の環境を用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    @classmethod
    def setUpClass(cls):
        if sys.platform != "win32" and not os.environ.get("DISPLAY"):
            raise unittest.SkipTest("Tk integration needs a display; Windows CI runs these tests")

    # {
    # 責務: [ setUp: 各テストの前にシェルの GUI を生成する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self):
        self.opened = []
        self.window = ShellWindow(create_navigation(TOOLS), self.opened.append)
        self.errors = []
        self.window.report_callback_exception = lambda *args: self.errors.append(args)
        self.window.update()

    # {
    # 責務: [ tearDown: 各テストの後に GUI を破棄する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def tearDown(self):
        self.window.destroy()
        self.assertEqual(self.errors, [])

    # {
    # 責務: [ test_five_regions_display: シェルに 5 つの領域が表示されることを確認する ]
    # 処理: [ 1: GUI を生成する, 2: 領域の数を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_five_regions_display(self):
        for name in ("toolbar", "library", "workspace", "inspector", "jobs"):
            self.assertTrue(getattr(self.window, name).winfo_ismapped(), name)
        self.assertGreater(self.window.workspace.winfo_width(), 300)

    # {
    # 責務: [ test_library_selection_event_changes_center_heading: ライブラリの選択イベントで中央見出しが変わることを確認する ]
    # 処理: [ 1: 選択イベントを発生させる, 2: 中央見出しの内容を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_library_selection_event_changes_center_heading(self):
        for section in SECTIONS:
            self.window.library.tree.selection_set(section)
            self.window.update()
            self.assertEqual(self.window.workspace.title.cget("text"), LABELS[section])

    # {
    # 責務: [ test_search_and_category_update_visible_tools: 検索とカテゴリの変更で表示されるツールが更新されることを確認する ]
    # 処理: [ 1: 検索語を入力する, 2: カテゴリを切り替える, 3: 表示中のツールを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_search_and_category_update_visible_tools(self):
        self.window.query.set("動画")
        self.window.update()
        self.assertEqual(self.window.workspace.tree.get_children(), ("video",))
        self.window.category.set("Tag")
        self.window.filter_tools()
        self.assertEqual(self.window.workspace.tree.get_children(), ())

    # {
    # 責務: [ test_selected_tool_activation_and_inspector: 選択したツールを起動でき、インスペクターに反映されることを確認する ]
    # 処理: [ 1: ツールを選択する, 2: 起動する, 3: インスペクターの表示を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_selected_tool_activation_and_inspector(self):
        self.window.workspace.tree.selection_set("tag")
        self.window.update()
        self.assertIn("Folder Tagger", self.window.inspector_text.cget("text"))
        self.window.workspace.open_button.invoke()
        self.assertEqual(self.opened, ["tag"])
        self.window.select_section("recent")
        self.assertEqual(self.window.workspace.tree.get_children(), ("tag",))

    # {
    # 責務: [ test_empty_selection_does_not_open_a_tool: 選択が空のとき、ツールが開かれないことを確認する ]
    # 処理: [ 1: 選択を空にする, 2: 起動を試す, 3: ツールが開かれないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_empty_selection_does_not_open_a_tool(self):
        self.window.workspace.open_button.invoke()
        self.assertEqual(self.opened, [])

    # {
    # 責務: [ test_all_collapse_combinations_and_restore_keep_order: すべての折りたたみの組み合わせと復元で領域の順序が保たれることを確認する ]
    # 処理: [ 1: 折りたたみの組み合わせを順に試す, 2: 復元する, 3: 領域の順序を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_all_collapse_combinations_and_restore_keep_order(self):
        for mask in range(8):
            for index, name in enumerate(("library", "inspector", "jobs")):
                self.window.set_pane_visible(name, bool(mask & (1 << index)))
            self.window.update()
            self.assertTrue(self.window.workspace.winfo_ismapped())
            for name in ("library", "inspector", "jobs"):
                self.window.set_pane_visible(name, True)
            self.window.update()
            self.assertEqual(self.window.horizontal.panes(),
                             tuple(str(getattr(self.window, name)) for name in ("library", "workspace", "inspector")))

    # {
    # 責務: [ test_small_window_and_draggable_sashes: 小さいウィンドウでも表示が崩れず、仕切りをドラッグできることを確認する ]
    # 処理: [ 1: ウィンドウを小さくする, 2: 仕切りをドラッグする, 3: 表示と仕切りの位置を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_small_window_and_draggable_sashes(self):
        self.window.geometry("900x600")
        self.window.update()
        self.window.horizontal.sashpos(0, 170)
        self.window.vertical.sashpos(0, 350)
        self.window.update()
        self.assertGreater(self.window.workspace.winfo_width(), 250)
        self.assertGreater(self.window.jobs.winfo_height(), 80)

    # {
    # 責務: [ test_legacy_home_requests_ui_only: 旧ホームの表示要求が UI 側の処理のみに限られることを確認する ]
    # 処理: [ 1: 旧ホームの表示を要求する, 2: 要求の内容が UI 処理に限られることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_legacy_home_requests_ui_only(self):
        self.window.open_legacy_home()
        self.assertEqual(self.opened, [""])

    # {
    # 責務: [ test_recent_state_survives_window_recreation: ウィンドウを作り直しても最近使用の状態が保たれることを確認する ]
    # 処理: [ 1: 最近使用を設定する, 2: ウィンドウを作り直す, 3: 状態が残っていることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_recent_state_survives_window_recreation(self):
        self.window.commander.request_open("video")
        self.window.commander.select_section("recent")
        other = ShellWindow(self.window.commander, self.opened.append)
        try:
            other.update()
            self.assertEqual(other.commander.select_section("recent"), (TOOLS[1],))
        finally:
            other.destroy()


# {
# 責務: [ LegacyBridgeTests: 旧タブへの橋渡しが別プロセスを使わずに、要求されたタブを選択し戻れることを検証する ]
# フィールド: [ ]
# }
class LegacyBridgeTests(unittest.TestCase):
    # {
    # 責務: [ test_selects_requested_tab_and_can_return_without_subprocess: 要求されたタブが選択され、サブプロセスを使わずに元へ戻れることを確認する ]
    # 処理: [ 1: 旧タブの選択を要求する, 2: 選択されたタブを確認する, 3: 戻る操作を行う, 4: サブプロセスを起動していないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_selects_requested_tab_and_can_return_without_subprocess(self):
        spec = importlib.util.spec_from_file_location("workspace_launcher", ROOT / "tabbed_tools_gui.py")
        launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(launcher)
        fake = ModuleType("scripts.app")
        app = mock.Mock()
        fake.TabbedToolsApp = mock.Mock(return_value=app)
        callbacks = []
        app.winfo_children.return_value = [mock.Mock()]

        # {
        # 責務: [ button: テスト用に押下されたボタンを模擬する ]
        # 処理: [  ]
        # 引数: [ ]
        # 戻り値: [ ]
        # }
        def button(*_args, **kwargs):
            callbacks.append(kwargs["command"])
            return mock.Mock()

        app.mainloop.side_effect = lambda: callbacks[0]()
        with mock.patch.dict(sys.modules, {"scripts.app": fake}), mock.patch("tkinter.ttk.Button", side_effect=button):
            self.assertTrue(launcher._legacy_window("FolderTaggerTab"))
        app.show_tab.assert_called_once_with(tab_index("FolderTaggerTab"))
        app._close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
