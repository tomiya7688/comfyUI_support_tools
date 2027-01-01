"""Transport Inspector messages without interpreting their contents."""
from comfyui_support_tools.applications.main_gui.process.messenger.inspector_messenger import InspectorProcessMessenger


# {
# 責務: [ Inspectorの要求を、内容を解釈せずInspectorProcessMessengerへ転送するMessengerです ]
# フィールド: [ _target: 転送先のInspectorProcessMessenger ]
# 処理: [ 1: 転送先を保持する, 2: 各要求を転送先へそのまま渡す ]
# }
class InspectorUiMessenger:
    # {
    # 責務: [ 転送先のInspectorProcessMessengerを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のInspectorProcessMessenger ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: InspectorProcessMessenger):
        self._target = target

    # {
    # 責務: [ Tagger設定の反映を転送する ]
    # 処理: [ 1: settingsを転送先のconfigureへ渡す, 2: 結果を返す ]
    # 引数: [ settings: Tagger設定 ]
    # 戻り値: [ 転送先のconfigureの戻り値 ]
    # }
    def configure(self, settings):
        return self._target.configure(settings)

    # {
    # 責務: [ 項目の選択要求を転送する ]
    # 処理: [ 1: itemsを転送先のselectへ渡す, 2: 結果を返す ]
    # 引数: [ items: 選択された項目の列 ]
    # 戻り値: [ 転送先のselectの戻り値 ]
    # }
    def select(self, items):
        return self._target.select(items)

    # {
    # 責務: [ Actionの一覧要求を転送する ]
    # 処理: [ 1: 転送先のoptionsを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のoptionsの戻り値 ]
    # }
    def options(self):
        return self._target.options()

    # {
    # 責務: [ 現在のメモの取得要求を転送する ]
    # 処理: [ 1: 転送先のnotesを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のnotesの戻り値 ]
    # }
    def notes(self):
        return self._target.notes()

    # {
    # 責務: [ メモの保存要求を転送する ]
    # 処理: [ 1: notesを転送先のsave_notesへ渡す, 2: 結果を返す ]
    # 引数: [ notes: 保存するメモ ]
    # 戻り値: [ 転送先のsave_notesの戻り値 ]
    # }
    def save_notes(self, notes):
        return self._target.save_notes(notes)

    # {
    # 責務: [ 状態の取得要求を転送する ]
    # 処理: [ 1: 転送先のstatusを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のstatusの戻り値 ]
    # }
    def status(self):
        return self._target.status()

    # {
    # 責務: [ Action開始要求を転送する ]
    # 処理: [ 1: kindを転送先のstartへ渡す, 2: 結果を返す ]
    # 引数: [ kind: Actionの種別 ]
    # 戻り値: [ 転送先のstartの戻り値 ]
    # }
    def start(self, kind):
        return self._target.start(kind)

    # {
    # 責務: [ Export要求を転送する ]
    # 処理: [ 1: settingsを転送先のexportへ渡す, 2: 結果を返す ]
    # 引数: [ settings: Export設定 ]
    # 戻り値: [ 転送先のexportの戻り値 ]
    # }
    def export(self, settings):
        return self._target.export(settings)

    # {
    # 責務: [ イベントの取り出し要求を転送する ]
    # 処理: [ 1: 転送先のpollを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のpollの戻り値 ]
    # }
    def poll(self):
        return self._target.poll()

    # {
    # 責務: [ 取消し要求を転送する ]
    # 処理: [ 1: 転送先のcancelを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のcancelの戻り値 ]
    # }
    def cancel(self):
        return self._target.cancel()

    # {
    # 責務: [ 終了要求を転送する ]
    # 処理: [ 1: 転送先のcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のcloseの戻り値 ]
    # }
    def close(self):
        return self._target.close()
