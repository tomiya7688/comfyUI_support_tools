"""Forward Action IO through the explicit UPD boundary."""
from comfyui_support_tools.applications.main_gui.data.messenger.action_messenger import ActionDataMessenger


# {
# 責務: [ ActionのData層への要求を、内容を解釈せず中継するMessengerです ]
# フィールド: [ _target: 転送先のActionDataMessenger ]
# 処理: [ 1: 転送先を保持する, 2: 各要求を転送する ]
# }
class ActionDataRequests:
    # {
    # 責務: [ 転送先のActionDataMessengerを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のActionDataMessenger ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: ActionDataMessenger):
        self._target = target

    # {
    # 責務: [ 処理の開始要求を転送する ]
    # 処理: [ 1: requestを転送先のstartへ渡す, 2: 結果を返す ]
    # 引数: [ request: 開始要求 ]
    # 戻り値: [ 転送先のstartの戻り値 ]
    # }
    def start(self, request):
        return self._target.start(request)

    # {
    # 責務: [ 進捗の問い合わせを転送する ]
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
