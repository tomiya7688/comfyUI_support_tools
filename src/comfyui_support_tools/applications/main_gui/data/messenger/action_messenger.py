"""Forward Action IO through the explicit UPD boundary."""
from comfyui_support_tools.applications.main_gui.data.commander.action_commander import ActionDataCommander


# {
# 責務: [ ActionIOへのリクエストを、内容を解釈せず転送するMessengerです ]
# フィールド: [ _target: 転送先のActionDataCommander ]
# 処理: [ 1: 転送先を保持する, 2: 各操作をCommanderへ転送する ]
# }
class ActionDataMessenger:
    # {
    # 責務: [ 転送先Commanderを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のActionDataCommander ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: ActionDataCommander):
        self._target = target

    # {
    # 責務: [ 処理の開始要求を転送する ]
    # 処理: [ 1: requestをCommanderのstartへ渡す, 2: 結果を返す ]
    # 引数: [ request: 開始要求 ]
    # 戻り値: [ Commander.startの戻り値 ]
    # }
    def start(self, request):
        return self._target.start(request)

    # {
    # 責務: [ 進捗の問い合わせを転送する ]
    # 処理: [ 1: Commanderのpollを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Commander.pollの戻り値 ]
    # }
    def poll(self):
        return self._target.poll()

    # {
    # 責務: [ 取消し要求を転送する ]
    # 処理: [ 1: Commanderのcancelを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Commander.cancelの戻り値 ]
    # }
    def cancel(self):
        return self._target.cancel()

    # {
    # 責務: [ 終了要求を転送する ]
    # 処理: [ 1: Commanderのcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Commander.closeの戻り値 ]
    # }
    def close(self):
        return self._target.close()
