from __future__ import annotations

from pathlib import Path

from comfyui_support_tools.applications.main_gui.data.commander.application_config_commander import (
    ApplicationConfigCommander,
)
from comfyui_support_tools.shared.contracts.application_models import ApplicationConfig


# {
# 責務: [ Process層の設定依頼をData層へ運ぶMessengerです ]
# フィールド: [ _commander: 設定読込のCommander（ApplicationConfigCommander） ]
# 処理: [ 1: 設定読込のCommanderを保持する, 2: 読込依頼を転送する ]
# }
class DataMessenger:
    """Carries Process-layer config requests to the Data layer."""

    # {
    # 責務: [ 設定読込のCommanderを受け取り保持する（省略時は既定値） ]
    # 処理: [ 1: 引数が無ければApplicationConfigCommanderを作る, 2: _commanderへ保存する ]
    # 引数: [ commander: 設定読込のCommander（省略可） ]
    # 戻り値: [ なし ]
    # }
    def __init__(self, commander: ApplicationConfigCommander | None = None):
        self._commander = commander or ApplicationConfigCommander()

    # {
    # 責務: [ 設定ファイルの読込をData層へ依頼する ]
    # 処理: [ 1: pathをCommanderのloadへ渡す, 2: 結果を返す ]
    # 引数: [ path: 設定JSONのパス ]
    # 戻り値: [ ApplicationConfig: 読み込んだ設定 ]
    # }
    def load_config(self, path: Path) -> ApplicationConfig:
        return self._commander.load(path)
