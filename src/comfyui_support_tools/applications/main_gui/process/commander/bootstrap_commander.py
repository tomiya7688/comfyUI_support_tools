from __future__ import annotations

from pathlib import Path

from comfyui_support_tools.applications.main_gui.process.messenger.data_messenger import DataMessenger
from comfyui_support_tools.applications.main_gui.process.processing.bootstrap_processing import (
    build_application_status,
)
from comfyui_support_tools.shared.contracts.application_models import ApplicationStatus


# {
# 責務: [ 起動処理の流れを、Process層とData層の境界をまたいで指示するCommanderです ]
# フィールド: [ _data_messenger: 設定読込を依頼するDataMessenger ]
# 処理: [ 1: 設定読込をDataMessengerへ依頼する, 2: 読んだ設定から起動状態を作る ]
# }
class BootstrapCommander:
    """Directs the bootstrap flow across Process and Data boundaries."""

    # {
    # 責務: [ 設定読込の依頼先を受け取り保持する（省略時は既定のDataMessenger） ]
    # 処理: [ 1: 引数が無ければDataMessengerを作る, 2: _data_messengerへ保存する ]
    # 引数: [ data_messenger: 設定読込の依頼先（省略可） ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, data_messenger: DataMessenger | None = None):
        self._data_messenger = data_messenger or DataMessenger()

    # {
    # 責務: [ 設定ファイルを読み込み、起動状態（ApplicationStatus）を返す ]
    # 処理: [ 1: DataMessengerで設定を読む, 2: build_application_statusで起動状態を作る ]
    # 引数: [ config_path: 設定JSONのパス ]
    # 戻り値: [ ApplicationStatus: 起動状態 ]
    # }
    def bootstrap(self, config_path: Path) -> ApplicationStatus:
        config = self._data_messenger.load_config(config_path)
        return build_application_status(config)
