from __future__ import annotations

from comfyui_support_tools.shared.contracts.application_models import ApplicationStatus


# {
# 責務: [ 起動状態を表示用の1行文字列にする ]
# 処理: [ 1: 準備完了かどうかで状態語を選ぶ, 2: 名前・バージョン・状態語を連結して返す ]
# 引数: [ status: ApplicationStatus（起動状態） ]
# 戻り値: [ str: 表示用の文字列 ]
# }
def format_status_text(status: ApplicationStatus) -> str:
    state = "ready" if status.ready else "not ready"
    return f"{status.name} {status.version}: {state}"
