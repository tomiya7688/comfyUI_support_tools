"""Transport Job UI requests across the UI/Process boundary."""
from comfyui_support_tools.applications.main_gui.process.messenger.job_queue_messenger import JobProcessMessenger


# {
# 責務: [ ジョブ一覧のUI要求を、内容を解釈せずJobProcessMessengerへ転送するMessengerです ]
# フィールド: [ _target: 転送先のJobProcessMessenger ]
# 処理: [ 1: 転送先を保持する, 2: 各要求を転送先へそのまま渡す ]
# }
class JobUiMessenger:
    # {
    # 責務: [ 転送先のJobProcessMessengerを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のJobProcessMessenger ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: JobProcessMessenger):
        self._target = target

    # {
    # 責務: [ ジョブ一覧の取得要求を転送する ]
    # 処理: [ 1: 転送先のsnapshotsを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のsnapshotsの戻り値 ]
    # }
    def snapshots(self):
        return self._target.snapshots()

    # {
    # 責務: [ 取消し要求を転送する ]
    # 処理: [ 1: 転送先のcancelを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のcancelの戻り値 ]
    # }
    def cancel(self, job_id):
        return self._target.cancel(job_id)

    # {
    # 責務: [ バックエンドのジョブID対応付け要求を転送する ]
    # 処理: [ 1: 両IDを転送先のset_backend_job_idへ渡す, 2: 結果を返す ]
    # 引数: [ job_id: 内部ジョブID, backend_job_id: バックエンドのジョブID ]
    # 戻り値: [ 転送先のset_backend_job_idの戻り値 ]
    # }
    def set_backend_job_id(self, job_id, backend_job_id):
        return self._target.set_backend_job_id(job_id, backend_job_id)

    # {
    # 責務: [ 終了要求を転送する ]
    # 処理: [ 1: 転送先のcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ 転送先のcloseの戻り値 ]
    # }
    def close(self):
        return self._target.close()
