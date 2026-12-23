"""Expose the shared Data-layer JobRuntime through its boundary."""
from comfyui_support_tools.applications.main_gui.data.processing.job_runtime import JobRuntime


# {
# 責務: [ 共有JobRuntimeをData層の境界として公開するCommanderです ]
# フィールド: [ _runtime: 転送先のJobRuntime ]
# 処理: [ 1: JobRuntimeを保持する, 2: ジョブ操作をJobRuntimeへ委譲する ]
# }
class JobDataCommander:
    # {
    # 責務: [ JobRuntimeを受け取り保持する ]
    # 処理: [ 1: runtimeを_runtimeへ保存する ]
    # 引数: [ runtime: 転送先のJobRuntime ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, runtime: JobRuntime):
        self._runtime = runtime

    # {
    # 責務: [ ジョブ一覧のスナップショットを取得する ]
    # 処理: [ 1: JobRuntimeのsnapshotsを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ ジョブのスナップショット一覧 ]
    # }
    def snapshots(self):
        return self._runtime.snapshots()

    # {
    # 責務: [ 指定ジョブの取消しを依頼する ]
    # 処理: [ 1: job_idをJobRuntimeのcancelへ渡す, 2: 結果を返す ]
    # 引数: [ job_id: 対象ジョブID ]
    # 戻り値: [ JobRuntime.cancelの戻り値 ]
    # }
    def cancel(self, job_id):
        return self._runtime.cancel(job_id)

    # {
    # 責務: [ ジョブにバックエンド側のジョブIDを対応付ける ]
    # 処理: [ 1: 両IDをJobRuntimeへ渡す, 2: 結果を返す ]
    # 引数: [ job_id: 内部ジョブID, backend_job_id: バックエンドのジョブID ]
    # 戻り値: [ JobRuntime.set_backend_job_idの戻り値 ]
    # }
    def set_backend_job_id(self, job_id, backend_job_id):
        return self._runtime.set_backend_job_id(job_id, backend_job_id)

    # {
    # 責務: [ JobRuntimeの終了処理を委譲する ]
    # 処理: [ 1: JobRuntimeのcloseを呼ぶ, 2: 結果を返す ]
    # 引数: [ なし ]
    # 戻り値: [ JobRuntime.closeの戻り値 ]
    # }
    def close(self):
        return self._runtime.close()
