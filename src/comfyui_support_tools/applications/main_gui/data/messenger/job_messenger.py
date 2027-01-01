"""Transport Job model requests without backend-specific interpretation."""
from comfyui_support_tools.applications.main_gui.data.commander.job_commander import JobDataCommander


# {
# 責務: [ ジョブモデルの要求を、バックエンド固有の解釈なしで転送するMessengerです ]
# フィールド: [ _target: 転送先のJobDataCommander ]
# 処理: [ 1: 転送先を保持する, 2: 各操作をCommanderへ転送する ]
# }
class JobDataMessenger:
    # {
    # 責務: [ 転送先Commanderを受け取り保持する ]
    # 処理: [ 1: targetを_targetへ保存する ]
    # 引数: [ target: 転送先のJobDataCommander ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, target: JobDataCommander):
        self._target = target

    # {
    # 責務: [ ジョブ一覧の取得要求を転送する ]
    # 処理: [ 1: Commanderのsnapshotsを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Commander.snapshotsの戻り値 ]
    # }
    def snapshots(self):
        return self._target.snapshots()

    # {
    # 責務: [ 取消し要求を転送する ]
    # 処理: [ 1: job_idをCommanderのcancelへ渡す, 2: 結果を返す ]
    # 引数: [ job_id: 対象ジョブID ]
    # 戻り値: [ Commander.cancelの戻り値 ]
    # }
    def cancel(self, job_id):
        return self._target.cancel(job_id)

    # {
    # 責務: [ バックエンドのジョブID対応付け要求を転送する ]
    # 処理: [ 1: 両IDをCommanderへ渡す, 2: 結果を返す ]
    # 引数: [ job_id: 内部ジョブID, backend_job_id: バックエンドのジョブID ]
    # 戻り値: [ Commander.set_backend_job_idの戻り値 ]
    # }
    def set_backend_job_id(self, job_id, backend_job_id):
        return self._target.set_backend_job_id(job_id, backend_job_id)

    # {
    # 責務: [ 終了要求を転送する ]
    # 処理: [ 1: Commanderのcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Commander.closeの戻り値 ]
    # }
    def close(self):
        return self._target.close()
