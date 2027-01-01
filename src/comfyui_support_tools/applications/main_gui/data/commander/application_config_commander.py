from __future__ import annotations

from pathlib import Path

from comfyui_support_tools.applications.main_gui.data.processing.application_config_processing import (
    load_application_config,
)
from comfyui_support_tools.shared.contracts.application_models import ApplicationConfig


# {
# 責務: [ 設定の読込を指示するCommanderです（永続化は行わない） ]
# フィールド: [ なし ]
# 処理: [ 1: 設定読込処理へ依頼する ]
# }
class ApplicationConfigCommander:
    """Directs config loading without performing persistence work itself."""

    # {
    # 責務: [ 設定ファイルを読み込みApplicationConfigを返す ]
    # 処理: [ 1: 設定読込処理へpathを渡す, 2: 読込結果を返す ]
    # 引数: [ path: 設定JSONのパス ]
    # 戻り値: [ ApplicationConfig: 読み込んだ設定 ]
    # }
    def load(self, path: Path) -> ApplicationConfig:
        return load_application_config(path)
