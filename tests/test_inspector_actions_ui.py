from dataclasses import replace
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import tkinter as tk
from unittest import mock
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from comfyui_support_tools.applications.main_gui.ui.processing.inspector_panel import InspectorPanel
from comfyui_support_tools.entrypoints.inspector import create_inspector
from comfyui_support_tools.shared.contracts.inspector_contracts import TaggerSettings, MediaNotes
from tests.inspector_http_fixture import TaggerFixture
from tests.test_inspector_actions import sample


# {
# 責務: [ pump: 指定の述語が真になるまでウィンドウのイベントを処理する補助関数を行う ]
# 処理: [ 1: イベントを処理する, 2: 述語を確認する, 3: 期限を過ぎたら AssertionError を送出する ]
# 引数: [ window: 対象のウィンドウ, predicate: 判定関数, timeout: 待機上限秒数 ]
# 戻り値: [ ]
# }
def pump(window, predicate, timeout=5):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        window.update()
        if predicate():
            return
        time.sleep(.01)
    raise AssertionError("Tk inspector timed out")


# {
# 責務: [ InspectorPanelTests: インスペクターパネルのボタン、確認ダイアログ、選択変更、メモ保存の UI 振る舞いを検証する ]
# フィールド: [ ]
# }
class InspectorPanelTests(unittest.TestCase):
    # {
    # 責務: [ setUpClass: UI テスト全体で使う Tk の環境を用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    @classmethod
    def setUpClass(cls):
        if sys.platform!='win32' and not os.environ.get('DISPLAY'):
            raise unittest.SkipTest('Tk display required; Windows CI exercises all tests')

    # {
    # 責務: [ setUp: 各テストの前にインスペクターパネルを生成する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.fixture=TaggerFixture()
        self.a=sample(Path(self.tmp.name))
        self.b=sample(Path(self.tmp.name), 'second.png')
        self.window=tk.Tk()
        self.window.geometry('260x760')
        self.errors=[]
        self.window.report_callback_exception=lambda *args:self.errors.append(args)
        self.logs=[]
        self.controller=create_inspector()
        self.panel=InspectorPanel(self.window,self.controller,self.logs.append)
        self.panel.pack(fill='both',expand=True)
        self.panel.select((self.a,))
        self.window.update()

    # {
    # 責務: [ tearDown: 各テストの後にパネルとウィンドウを破棄する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def tearDown(self):
        self.window.destroy()
        for worker in threading.enumerate():
            if worker.name=='inspector-action':
                worker.join(3)
                self.assertFalse(worker.is_alive())
        self.fixture.close()
        self.tmp.cleanup()
        self.assertEqual(self.errors,[])

    # {
    # 責務: [ connect: テスト用にタガーへの接続を完了させる ]
    # 処理: [ 1: 接続要求を送る, 2: 準備完了まで待つ ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def connect(self):
        self.controller.configure(TaggerSettings(self.fixture.url,'fixture-model'))
        self.controller.start('probe')
        pump(self.window,lambda:not self.controller.status().busy)
        self.panel.refresh()

    # {
    # 責務: [ test_initial_state_disabled_and_does_not_auto_connect: 初期状態では操作が無効で、自動接続されないことを確認する ]
    # 処理: [ 1: パネルを生成する, 2: 操作の有効状態を確認する, 3: 接続要求が出ていないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_initial_state_disabled_and_does_not_auto_connect(self):
        self.assertEqual(str(self.panel.run_button['state']),'disabled')
        self.panel.open_settings()
        self.window.update()
        self.assertEqual(self.fixture.requests,[])
        self.assertIn('未確認',self.panel.reason_text.get())

    # {
    # 責務: [ test_confirmation_cancel_makes_no_post: 確認ダイアログでキャンセルすると送信が行われないことを確認する ]
    # 処理: [ 1: 一括実行を開始する, 2: 確認でキャンセルする, 3: 送信が行われないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_confirmation_cancel_makes_no_post(self):
        self.connect()
        with mock.patch('tkinter.messagebox.askyesno',return_value=False) as confirm:
            self.panel.run_button.invoke()
        self.assertTrue(confirm.called)
        self.assertEqual([verb for verb,*_ in self.fixture.requests],['GET'])

    # {
    # 責務: [ test_real_button_posts_batch_and_keeps_style_prompt_separate: 実際のボタンで一括送信され、スタイルとプロンプトが分けて保たれることを確認する ]
    # 処理: [ 1: ボタンを押す, 2: 確認して送信する, 3: スタイルとプロンプトが分かれていることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_real_button_posts_batch_and_keeps_style_prompt_separate(self):
        self.connect()
        notes=MediaNotes(style_tags=('watercolor',),prompt='blue sky')
        self.controller.save_notes(notes)
        self.panel.select((self.a,self.b))
        with mock.patch('tkinter.messagebox.askyesno',return_value=True):
            self.panel.run_button.invoke()
        self.panel.select((self.b,))
        pump(self.window,lambda:not self.controller.status().busy)
        self.assertIn('成功2',self.panel.status_text.get())
        self.panel.select((self.a,))
        self.assertEqual(self.controller.notes().style_tags,('watercolor',))
        self.assertEqual(self.controller.notes().prompt,'blue sky')
        self.assertIn('landscape',self.panel.fields['content_tags'].get('1.0','end'))
        self.assertEqual(len([x for x in self.fixture.requests if x[0]=='POST']),2)

    # {
    # 責務: [ test_selection_change_during_confirmation_aborts_send: 確認中に選択が変わると送信が中止されることを確認する ]
    # 処理: [ 1: 確認ダイアログを開く, 2: 選択を変更する, 3: 送信が中止されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_selection_change_during_confirmation_aborts_send(self):
        self.connect()
        # {
        # 責務: [ confirm: 確認ダイアログの応答を模擬し、呼び出されたことを記録する ]
        # 処理: [ 1: 確認メッセージを受け取る, 2: 模擬の応答を返す ]
        # 引数: [ message: 確認メッセージ ]
        # 戻り値: [ result: 応答結果 ]
        # }
        def confirm(*_args,**_kwargs):
            self.panel.select((self.b,));return True
        with mock.patch('tkinter.messagebox.askyesno',side_effect=confirm):
            self.panel.run_action('tag')
        self.assertEqual(len(self.fixture.requests),1)
        self.assertTrue(any('選択または' in text for text in self.logs))

    # {
    # 責務: [ test_video_and_mixed_selection_disable_image_action: 動画と混在した選択では画像のアクションが無効になることを確認する ]
    # 処理: [ 1: 動画だけの選択と混在の選択を作る, 2: 画像アクションの有効状態を確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_video_and_mixed_selection_disable_image_action(self):
        self.connect()
        for values in ((replace(self.a,kind='video'),), (self.a,replace(self.b,kind='video'))):
            self.panel.select(values)
            self.assertEqual(str(self.panel.run_button['state']),'disabled')
            self.assertEqual(str(self.panel.save_button['state']),'disabled')
            self.assertIn('画像のみ',self.panel.reason_text.get())

    # {
    # 責務: [ test_notes_saved_only_to_selected_media_session: メモが選択中のメディアのセッションにだけ保存されることを確認する ]
    # 処理: [ 1: メモを入力する, 2: 別のメディアを選択する, 3: メモが他に漏れないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_notes_saved_only_to_selected_media_session(self):
        self.panel.fields['style_tags'].insert('1.0','ink, sketch')
        self.panel.fields['prompt'].insert('1.0','My prompt')
        self.window.update()
        self.panel.save_button.invoke()
        self.assertEqual(self.controller.notes().style_tags,('ink','sketch'))
        self.assertEqual(self.controller.notes().content_tags,())
        self.panel.select((self.b,))
        self.assertEqual(self.controller.notes(),MediaNotes())
        self.panel.select((self.a,))
        self.assertEqual(self.panel.fields['prompt'].get('1.0','end-1c'),'My prompt')
        self.assertEqual(len(list(Path(self.tmp.name).iterdir())),2)

    # {
    # 責務: [ test_unapplied_edits_do_not_leak_on_selection_change: 未適用の編集が選択変更で他のメディアへ漏れないことを確認する ]
    # 処理: [ 1: 未適用の編集を入力する, 2: 選択を変更する, 3: 編集が漏れないことを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_unapplied_edits_do_not_leak_on_selection_change(self):
        self.panel.fields['prompt'].insert('1.0','UNSAVED')
        self.window.update()
        self.panel.select((self.b,))
        self.assertEqual(self.panel.fields['prompt'].get('1.0','end-1c'),'')
        self.assertTrue(any('未反映' in line for line in self.logs))

    # {
    # 責務: [ test_menu_and_button_share_registry_and_capability_state: メニューとボタンが同じ登録情報と機能状態を共有することを確認する ]
    # 処理: [ 1: メニューの項目を取得する, 2: ボタンの状態と比較する, 3: 共有された状態であることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_menu_and_button_share_registry_and_capability_state(self):
        menu=tk.Menu(self.window,tearoff=False)
        self.panel.fill_menu(menu)
        self.assertEqual(menu.entrycget(0,'state'),'disabled')
        self.connect()
        self.panel.fill_menu(menu)
        self.assertEqual(menu.entrycget(0,'state'),'normal')
        self.assertEqual(menu.entrycget(1,'state'),'disabled')
        with mock.patch.object(self.panel,'run_action') as execute:
            menu.invoke(0)
        execute.assert_called_once_with('tag')


# {
# 責務: [ InspectorShellIntegrationTests: シェルでの切り替えがインスペクターの操作とメモの復元に正しく反映されることを検証する ]
# フィールド: [ ]
# }
class InspectorShellIntegrationTests(unittest.TestCase):
    # {
    # 責務: [ setUpClass: シェル統合テスト全体で使う Tk の環境を用意する ]
    # 処理: [  ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    @classmethod
    def setUpClass(cls):
        if sys.platform!='win32' and not os.environ.get('DISPLAY'):
            raise unittest.SkipTest('Tk display required')

    # {
    # 責務: [ test_real_shell_switching_clears_actions_and_restores_media_notes: 実際のシェルで切り替えるとアクションがクリアされ、メディアのメモが復元されることを確認する ]
    # 処理: [ 1: メディアを切り替える, 2: アクションがクリアされることを確認する, 3: メモが復元されることを確認する ]
    # 引数: [ ]
    # 戻り値: [ ]
    # }
    def test_real_shell_switching_clears_actions_and_restores_media_notes(self):
        from comfyui_support_tools.applications.main_gui.ui.processing.inspector_shell import InspectorShellWindow
        from comfyui_support_tools.entrypoints.workspace import create_navigation
        from comfyui_support_tools.entrypoints.media_browser import create_media_browser
        from comfyui_support_tools.shared.contracts.tool_entry import ToolEntry
        window=InspectorShellWindow(create_navigation((ToolEntry('t','Test','Utility'),)),lambda _:None,
                                    create_media_browser(),create_inspector())
        errors=[]
        window.report_callback_exception=lambda *args:errors.append(args)
        with tempfile.TemporaryDirectory() as temp:
            record=sample(Path(temp))
            try:
                window.update()
                browser=window.workspace.media
                browser.load_folder(temp)
                pump(window,lambda:not browser.commander.view()[1]['loading'])
                records,_=browser.commander.view()
                browser.select((records[0].id,))
                self.assertEqual(window.action_panel.selection,(records[0],))
                window.workspace.show_tools();window.update()
                self.assertEqual(window.action_panel.selection,())
                window.action_panel.fill_menu(window.action_menu)
                self.assertEqual(window.action_menu.entrycget(0,'state'),'disabled')
                window.workspace.show_media();window.update()
                self.assertEqual(len(window.action_panel.selection),1)
                window.geometry('900x600');window.update()
                self.assertGreater(window.workspace.winfo_width(),250)
                with mock.patch.object(window,'_popup',return_value='break'):
                    from types import SimpleNamespace
                    browser.mode.set('リスト');browser._render();window.update()
                    window._list_context(SimpleNamespace(y=99999,x_root=1,y_root=1))
                    self.assertEqual(window.action_panel.selection,())
            finally:
                window.destroy()
                for worker in threading.enumerate():
                    if worker.name in ('media-scan','media-preview','inspector-action'):
                        worker.join(5)
        self.assertEqual(errors,[])


if __name__=='__main__':
    unittest.main()
