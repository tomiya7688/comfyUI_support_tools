from __future__ import annotations

from pathlib import Path

from comfyui_support_tools.applications.main_gui.process.commander.bootstrap_commander import (
    BootstrapCommander,
)
from comfyui_support_tools.shared.contracts.application_models import ApplicationStatus


# {
# 責務: [ UIからの起動要求をProcess層のBootstrapCommanderへ運ぶMessengerです ]
# フィールド: [ _commander: 起動処理のCommander（BootstrapCommander） ]
# 処理: [ 1: 起動処理のCommanderを保持する, 2: 起動依頼を転送する ]
# }
class ProcessMessenger:
    """Carries UI-layer bootstrap requests to the Process layer."""

    # {
    # 責務: [ 起動処理のCommanderを受け取り保持する（省略時は既定値） ]
    # 処理: [ 1: 引数が無ければBootstrapCommanderを作る, 2: _commanderへ保存する ]
    # 引数: [ commander: 起動処理のCommander（省略可） ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, commander: BootstrapCommander | None = None):
        self._commander = commander or BootstrapCommander()

    # {
    # 責務: [ 設定ファイルによる起動をProcess層へ依頼する ]
    # 処理: [ 1: config_pathをCommanderのbootstrapへ渡す, 2: 結果を返す ]
    # 引数: [ config_path: 設定JSONのパス ]
    # 戻り値: [ ApplicationStatus: 起動状態 ]
    # }
    def bootstrap(self, config_path: Path) -> ApplicationStatus:
        return self._commander.bootstrap(config_path)
