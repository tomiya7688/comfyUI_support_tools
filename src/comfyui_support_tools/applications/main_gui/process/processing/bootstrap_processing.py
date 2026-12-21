from __future__ import annotations

from comfyui_support_tools.shared.contracts.application_models import (
    ApplicationConfig,
    ApplicationStatus,
)


# {
# 責務: [ 設定から起動状態（ApplicationStatus）を作る ]
# 処理: [ 1: 名前とバージョンを取り出す, 2: 準備完了の状態を作って返す ]
# 引数: [ config: 読み込んだ設定 ]
# 戻り値: [ ApplicationStatus: 起動状態 ]
# }
def build_application_status(config: ApplicationConfig) -> ApplicationStatus:
    return ApplicationStatus(name=config.name, version=config.version, ready=True)
