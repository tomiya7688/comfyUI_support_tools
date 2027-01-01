"""Forward Action IO through the explicit UPD boundary."""
from comfyui_support_tools.applications.main_gui.data.processing.action_io import ActionIO


# {
# 責務: [ ActionIOへ開始・ポーリング・取消・終了を中継するCommanderです ]
# フィールド: [ _target: 転送先のActionIO ]
# 処理: [ 1: 転送先を保持する, 2: 各操作をActionIOへそのまま委譲する ]
# }
class ActionDataCommander:
    # {
    # 責務: [ 転送先ActionIOを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のActionIO ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: ActionIO):
        self._target = target

    # {
    # 責務: [ 処理の開始要求をActionIOへ委譲する ]
    # 処理: [ 1: requestをActionIOのstartへ渡す, 2: 戻り値をそのまま返す ]
    # 引数: [ request: 開始要求 ]
    # 戻り値: [ ActionIO.startの戻り値 ]
    # }
    def start(self, request):
        return self._target.start(request)

    # {
    # 責務: [ 進捗の問い合わせをActionIOへ委譲する ]
    # 処理: [ 1: ActionIOのpollを呼ぶ, 2: 戻り値をそのまま返す ]
    # 引数: [ なし ]
    # 戻り値: [ ActionIO.pollの戻り値 ]
    # }
    def poll(self):
        return self._target.poll()

    # {
    # 責務: [ 実行中の処理の取消しをActionIOへ委譲する ]
    # 処理: [ 1: ActionIOのcancelを呼ぶ, 2: 戻り値をそのまま返す ]
    # 引数: [ なし ]
    # 戻り値: [ ActionIO.cancelの戻り値 ]
    # }
    def cancel(self):
        return self._target.cancel()

    # {
    # 責務: [ ActionIOの終了処理を委譲する ]
    # 処理: [ 1: ActionIOのcloseを呼ぶ, 2: 戻り値をそのまま返す ]
    # 引数: [ なし ]
    # 戻り値: [ ActionIO.closeの戻り値 ]
    # }
    def close(self):
        return self._target.close()
