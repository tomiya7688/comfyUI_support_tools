"""Route commands; session rules and IO belong to their Processing components."""
from comfyui_support_tools.applications.main_gui.process.processing.inspector_state import InspectorState
from comfyui_support_tools.applications.main_gui.process.messenger.action_data_messenger import ActionDataRequests


# {
# 責務: [ Inspectorの命令を振り分けるCommanderです（セッション規則とIOは担当のProcessing部品が持つ） ]
# フィールド: [ _state: Inspectorのセッション状態（InspectorState）, _data: Action用のData依頼先（ActionDataRequests） ]
# 処理: [ 1: 状態管理へ設定・選択・保存を委譲する, 2: Action開始・結果受取・取消しをData層へ依頼する ]
# }
class InspectorCommander:
    # {
    # 責務: [ セッション状態とData依頼先を受け取り保持する ]
    # 処理: [ 1: stateを_stateへ保存する, 2: dataを_dataへ保存する ]
    # 引数: [ state: Inspectorのセッション状態, data: Action用のData依頼先 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, state: InspectorState, data: ActionDataRequests):
        self._state = state
        self._data = data

    # {
    # 責務: [ Inspectorの接続設定を反映する ]
    # 処理: [ 1: 設定を状態管理へ渡す, 2: 結果を返す ]
    # 引数: [ settings: Tagger設定 ]
    # 戻り値: [ 状態管理のconfigureの戻り値 ]
    # }
    def configure(self, settings):
        return self._state.configure(settings)

    # {
    # 責務: [ 選択された項目を状態管理へ渡す ]
    # 処理: [ 1: 項目を状態管理のselectへ渡す, 2: 結果を返す ]
    # 引数: [ items: 選択された項目の列 ]
    # 戻り値: [ 状態管理のselectの戻り値 ]
    # }
    def select(self, items):
        return self._state.select(items)

    # {
    # 責務: [ 実行可能なActionの一覧を状態管理から得る ]
    # 処理: [ 1: 状態管理のoptionsを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ ActionAvailabilityの配列 ]
    # }
    def options(self):
        return self._state.options()

    # {
    # 責務: [ 現在の選択に対応するメモを状態管理から得る ]
    # 処理: [ 1: 状態管理のcurrent_notesを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 現在のメモ ]
    # }
    def notes(self):
        return self._state.current_notes()

    # {
    # 責務: [ 編集したメモを保存する ]
    # 処理: [ 1: メモを状態管理のsave_notesへ渡す, 2: 結果を返す ]
    # 引数: [ notes: 保存するメモ ]
    # 戻り値: [ 状態管理のsave_notesの戻り値 ]
    # }
    def save_notes(self, notes):
        return self._state.save_notes(notes)

    # {
    # 責務: [ Inspectorの現在の状態を得る ]
    # 処理: [ 1: 状態管理のstatusを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 状態管理のstatusの戻り値 ]
    # }
    def status(self):
        return self._state.status()

    # {
    # 責務: [ 指定種別のActionを開始する ]
    # 処理: [ 1: 状態管理のbeginで依頼を作る, 2: _start_requestでData層へ渡す ]
    # 引数: [ kind: Actionの種別 ]
    # 戻り値: [ 開始依頼に対するData層の戻り値 ]
    # }
    def start(self, kind):
        return self._start_request(self._state.begin(kind))

    # {
    # 責務: [ Export依頼を作ってData層へ開始する ]
    # 処理: [ 1: 状態管理のbegin_exportで依頼を作る, 2: _start_requestでData層へ渡す ]
    # 引数: [ settings: Export設定 ]
    # 戻り値: [ 開始依頼に対するData層の戻り値 ]
    # }
    def export(self, settings):
        return self._start_request(self._state.begin_export(settings))

    # {
    # 責務: [ 開始依頼をData層へ渡し、失敗時は状態を失敗に戻す ]
    # 処理: [ 1: Data層のstartを呼ぶ, 2: 例外なら状態管理へ失敗を通知して再送出する ]
    # 引数: [ request: 開始依頼 ]
    # 戻り値: [ なし ]
    # }
    def _start_request(self, request):
        try:
            self._data.start(request)
        except Exception:
            self._state.failed_start()
            raise

    # {
    # 責務: [ Data層のイベントを状態管理へ渡し、状態の変化を受け取る ]
    # 処理: [ 1: Data層のpollでイベントを取り出す, 2: 状態管理のacceptへ渡す ]
    # 引数: [ なし ]
    # 戻り値: [ 状態管理のacceptの戻り値 ]
    # }
    def poll(self):
        return self._state.accept(self._data.poll())

    # {
    # 責務: [ 実行中のActionの取消しをData層へ依頼する ]
    # 処理: [ 1: Data層のcancelを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Data層のcancelの戻り値 ]
    # }
    def cancel(self):
        return self._data.cancel()

    # {
    # 責務: [ Action用のData層を終了する ]
    # 処理: [ 1: Data層のcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Data層のcloseの戻り値 ]
    # }
    def close(self):
        return self._data.close()
