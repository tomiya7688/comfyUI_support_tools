"""Composition root for the shared Main GUI Job Queue."""
from comfyui_support_tools.applications.main_gui.data.commander.job_commander import JobDataCommander
from comfyui_support_tools.applications.main_gui.data.messenger.job_messenger import JobDataMessenger
from comfyui_support_tools.applications.main_gui.data.processing.job_runtime import JobRuntime
from comfyui_support_tools.applications.main_gui.process.messenger.job_data_messenger import JobDataRequests
from comfyui_support_tools.applications.main_gui.process.commander.job_queue_commander import JobQueueCommander
from comfyui_support_tools.applications.main_gui.process.messenger.job_queue_messenger import JobProcessMessenger
from comfyui_support_tools.applications.main_gui.ui.messenger.job_queue_messenger import JobUiMessenger
from comfyui_support_tools.applications.main_gui.ui.commander.job_queue_commander import JobQueueUiCommander


# {
# 責務: [ create_job_runtime: 共有Job Runtimeを作る ]
# 処理: [ 1: max_concurrentを渡してJobRuntimeを生成する ]
# 引数: [ max_concurrent: 同時実行数（既定2） ]
# 戻り値: [ runtime: JobRuntime ]
# }
def create_job_runtime(max_concurrent: int = 2) -> JobRuntime:
    return JobRuntime(max_concurrent=max_concurrent)


# {
# 責務: [ create_job_queue: 共有Runtimeを使うJob Queue UIを組み立てる ]
# 処理: [ 1: Data層（Commander・Messenger・Requests）を作る, 2: Process層を作る, 3: UI Commanderを返す ]
# 引数: [ runtime: 共有JobRuntime ]
# 戻り値: [ commander: JobQueueUiCommander ]
# }
def create_job_queue(runtime: JobRuntime) -> JobQueueUiCommander:
    data = JobDataRequests(JobDataMessenger(JobDataCommander(runtime)))
    process = JobProcessMessenger(JobQueueCommander(data))
    return JobQueueUiCommander(JobUiMessenger(process))
