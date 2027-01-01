"""Transport Job UI requests to the Process Commander."""
from comfyui_support_tools.applications.main_gui.process.commander.job_queue_commander import JobQueueCommander


# {
# 責務: [ ジョブ一覧のUI要求をProcess Commanderへ転送するMessengerです ]
# フィールド: [ _target: 転送先のJobQueueCommander ]
# 処理: [ 1: 転送先を保持する, 2: 各要求を転送する ]
# }
class JobProcessMessenger:
    # {
    # 責務: [ 転送先のJobQueueCommanderを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のJobQueueCommander ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: JobQueueCommander):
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
    # 処理: [ 1: job_idを転送先のcancelへ渡す, 2: 結果を返す ]
    # 引数: [ job_id: 対象ジョブID ]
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
