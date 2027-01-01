"""Coordinate Job list commands; execution remains inside Data adapters."""
from comfyui_support_tools.applications.main_gui.process.messenger.job_data_messenger import JobDataRequests


# {
# 責務: [ ジョブ一覧の命令を振り分けるCommanderです（実行はData層のアダプタが担当） ]
# フィールド: [ _data: ジョブ用のData依頼先（JobDataRequests） ]
# 処理: [ 1: 一覧・取消し・ID対応付け・終了をData層へ委譲する ]
# }
class JobQueueCommander:
    # {
    # 責務: [ ジョブ用のData依頼先を受け取り保持する ]
    # 処理: [ 1: dataを_dataへ保存する ]
    # 引数: [ data: ジョブ用のData依頼先 ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, data: JobDataRequests):
        self._data = data

    # {
    # 責務: [ ジョブ一覧のスナップショットを取得する ]
    # 処理: [ 1: Data層のsnapshotsを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ ジョブのスナップショット一覧 ]
    # }
    def snapshots(self):
        return self._data.snapshots()

    # {
    # 責務: [ 指定ジョブの取消しを依頼する ]
    # 処理: [ 1: job_idをData層のcancelへ渡す, 2: 結果を返す ]
    # 引数: [ job_id: 対象ジョブID ]
    # 戻り値: [ Data層のcancelの戻り値 ]
    # }
    def cancel(self, job_id):
        return self._data.cancel(job_id)

    # {
    # 責務: [ ジョブにバックエンド側のIDを対応付けるよう依頼する ]
    # 処理: [ 1: 両IDをData層のset_backend_job_idへ渡す, 2: 結果を返す ]
    # 引数: [ job_id: 内部ジョブID, backend_job_id: バックエンドのジョブID ]
    # 戻り値: [ Data層のset_backend_job_idの戻り値 ]
    # }
    def set_backend_job_id(self, job_id, backend_job_id):
        return self._data.set_backend_job_id(job_id, backend_job_id)

    # {
    # 責務: [ ジョブ管理の終了を依頼する ]
    # 処理: [ 1: Data層のcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ Data層のcloseの戻り値 ]
    # }
    def close(self):
        return self._data.close()
